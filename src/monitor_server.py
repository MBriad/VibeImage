"""AniLab Local Monitor & Colab Control Plane Server (pure Python stdlib).

Binds strictly to 127.0.0.1:18761 (configurable) and provides:
- Static hosting for monitor.html + existing AniLab workbench pages.
- Colab lifecycle & billing monitor via WSL `colab` CLI (`usage`, `sessions`,
  background `colab_ssh_tunnel.sh` launcher with `--with-newbie`, safe 3x-retry stop).
- Local proxy to forwarded ComfyUI (`http://127.0.0.1:8188`) for VRAM, queue,
  NewBie plugin detection, `/free` VRAM eviction, `/interrupt`, history & image view.
- Quick Anima Hybrid compiler endpoint backed by `anima_core.py`.
- Zero-CU local image luminance/saturation probe & reference diff (via `uv` + Pillow/NumPy).
"""

from __future__ import annotations

import argparse
import base64
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

SRC_DIR = Path(__file__).resolve().parent
ROOT = SRC_DIR.parent
WEB_DIR = ROOT / "web"
DATA_DIR = ROOT / "data"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import anima_core

PUBLIC_FILES = {
    "monitor.html",
    "index.html",
    "gallery.html",
    "lab.html",
    "light.html",
    "blind.html",
    "assets/rain.svg",
    "vocabulary.js",
}

SESSION_RE = re.compile(r"^[a-zA-Z0-9_-]{1,40}$")
ALLOWED_GPUS = {"T4", "L4", "A100"}
ALLOWED_MODES = {"anima", "moss", "comfy", "tunnel_only"}
ALLOWED_PROFILES = {"base", "aesthetic", "turbo"}
WSL_SCRIPT_PATH = "/mnt/d/Users/MBri/Documents/Learn/04-illustration-and-animation/AniLab/colab_ssh_tunnel.sh"

PROBE_SCRIPT = r"""
import json, sys
import numpy as np
from PIL import Image

def analyze(path):
    im = Image.open(path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32) / 255.0
    lum = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
    mx = arr.max(axis=2)
    mn = arr.min(axis=2)
    sat = np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    h, w = lum.shape
    grid = []
    for r in range(6):
        row = []
        y0, y1 = int(r * h / 6), max(int((r + 1) * h / 6), int(r * h / 6) + 1)
        for c in range(6):
            x0, x1 = int(c * w / 6), max(int((c + 1) * w / 6), int(c * w / 6) + 1)
            row.append(round(float(lum[y0:y1, x0:x1].mean()), 3))
        grid.append(row)
    return {
        "width": int(w),
        "height": int(h),
        "mean": round(float(lum.mean()), 4),
        "med": round(float(np.median(lum)), 4),
        "dark": round(float((lum < 0.25).mean()), 4),
        "mid": round(float(((lum >= 0.25) & (lum <= 0.75)).mean()), 4),
        "bright": round(float((lum > 0.75).mean()), 4),
        "nw": round(float((lum > 0.92).mean()), 4),
        "p1": round(float(np.percentile(lum, 1)), 4),
        "p99": round(float(np.percentile(lum, 99)), 4),
        "sat": round(float(sat.mean()), 4),
        "rgb": [round(float(arr[:, :, i].mean()), 4) for i in range(3)],
        "grid6x6": grid,
    }

out = {"image": analyze(sys.argv[1])}
if len(sys.argv) > 2 and sys.argv[2]:
    ref = analyze(sys.argv[2])
    out["reference"] = ref
    img = out["image"]
    diff_grid = [
        [round(img["grid6x6"][r][c] - ref["grid6x6"][r][c], 3) for c in range(6)]
        for r in range(6)
    ]
    hints = []
    d_mean = round(img["mean"] - ref["mean"], 4)
    d_dark = round(img["dark"] - ref["dark"], 4)
    d_sat = round(img["sat"] - ref["sat"], 4)
    d_nw = round(img["nw"] - ref["nw"], 4)
    if abs(d_mean) > 0.08:
        hints.append("整体亮度偏高：增加暗部面积或降低背景照度" if d_mean > 0 else "整体亮度偏暗：强化主光或补面部曝光")
    if abs(d_dark) > 0.12:
        hints.append("暗部占比偏少（容易发灰）：加深背景与阴影" if d_dark < 0 else "暗部占比偏多：给主体和背景留出中灰过渡")
    if abs(d_sat) > 0.08:
        hints.append("整体饱和度偏高：降低大面积背景色饱和，仅留点缀色" if d_sat > 0 else "整体饱和度偏低：增强主光源色温或点缀色")
    if d_nw > 0.05:
        hints.append("近白过曝面积偏多：压低高光标签权重，避免灯具直照")
    if not hints:
        hints.append("整体明度结构与参考图接近（可在 6×6 网格检查局部落点差异）。")
    out["diff"] = {
        "mean": d_mean,
        "dark": d_dark,
        "bright": round(img["bright"] - ref["bright"], 4),
        "nw": d_nw,
        "sat": d_sat,
        "grid6x6": diff_grid,
        "hints": hints,
    }
print(json.dumps(out, ensure_ascii=False))
"""


def _clean_text(raw: bytes | str) -> str:
    if isinstance(raw, bytes):
        text = raw.decode("utf-8", errors="replace")
    else:
        text = raw
    return text.replace("\x00", "").strip()


def parse_colab_usage(text: str) -> dict[str, Any]:
    bal = re.search(r"Current balance:\s*([0-9]+(?:\.[0-9]+)?)", text)
    rate = re.search(r"Usage rate:\s*([0-9]+(?:\.[0-9]+)?)", text)
    active = re.search(r"Active assignments:\s*([0-9]+)", text)
    balance_cu = float(bal.group(1)) if bal else None
    usage_rate = float(rate.group(1)) if rate else None
    active_assignments = int(active.group(1)) if active else None
    return {
        "balance_cu": balance_cu,
        "usage_rate": usage_rate,
        "active_assignments": active_assignments,
        "verified_zero": (usage_rate == 0.0 and active_assignments == 0)
        if (usage_rate is not None and active_assignments is not None)
        else False,
    }


def parse_colab_sessions(text: str) -> list[dict[str, str]]:
    sessions: list[dict[str, str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("[colab]") or line.startswith("---") or line.startswith("==="):
            continue
        low = line.lower()
        if low.startswith("session") or low.startswith("name ") or "no active sessions" in low:
            continue
        if "wsl:" in low:
            continue
        parts = re.split(r"\s{2,}|\t", line)
        name = parts[0].strip()
        if SESSION_RE.match(name):
            sessions.append({
                "name": name,
                "detail": " | ".join(p.strip() for p in parts[1:] if p.strip()) or line,
            })
    return sessions


def default_wsl_bash(script: str, timeout: int = 20) -> tuple[int, str, str]:
    normalized = script.replace("\r\n", "\n")
    proc = subprocess.run(
        ["wsl.exe", "-e", "bash", "-s"],
        input=normalized.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    return proc.returncode, _clean_text(proc.stdout), _clean_text(proc.stderr)


def default_comfy_request(
    base_url: str,
    path: str,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    timeout: float = 3.0,
) -> tuple[int, bytes, str]:
    url = f"{base_url.rstrip('/')}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "application/octet-stream")
            return resp.status, resp.read(), ctype
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers.get("Content-Type", "text/plain")


class MonitorState:
    def __init__(
        self,
        *,
        comfy_port: int = 8188,
        proxy_port: int = 7897,
        wsl_runner: Callable[[str, int], tuple[int, str, str]] = default_wsl_bash,
        comfy_requester: Callable[..., tuple[int, bytes, str]] = default_comfy_request,
        popen_factory: Callable[..., Any] = subprocess.Popen,
    ) -> None:
        self.comfy_port = comfy_port
        self.proxy_port = proxy_port
        self.wsl_runner = wsl_runner
        self.comfy_requester = comfy_requester
        self.popen_factory = popen_factory

        self._lock = threading.Lock()
        self._proc: Any = None
        self._tunnel_args: list[str] = []
        self._tunnel_session: str | None = None
        self._tunnel_started_at: float | None = None
        self._tunnel_exit_code: int | None = None
        self._logs: deque[tuple[int, str]] = deque(maxlen=500)
        self._log_seq = 0

        self._colab_cache: dict[str, Any] | None = None
        self._colab_cache_at: float = 0.0
        self._newbie_probe_cache: tuple[float, bool, bool] = (0.0, False, False)

    @property
    def comfy_base_url(self) -> str:
        return f"http://127.0.0.1:{self.comfy_port}"

    def _append_log(self, line: str) -> None:
        clean = line.replace("\x00", "").rstrip("\r\n")
        if not clean:
            return
        with self._lock:
            self._log_seq += 1
            ts = time.strftime("%H:%M:%S")
            self._logs.append((self._log_seq, f"[{ts}] {clean}"))

    def _wsl_colab_preamble(self) -> str:
        return (
            'export PATH="$HOME/.local/bin:$PATH"\n'
            f'GATEWAY=$(ip route show default 2>/dev/null | awk \'{{print $3; exit}}\')\n'
            f'if [ -n "$GATEWAY" ]; then export HTTPS_PROXY="http://${{GATEWAY}}:{self.proxy_port}" '
            f'HTTP_PROXY="http://${{GATEWAY}}:{self.proxy_port}"; fi\n'
            'export NO_PROXY="localhost,127.0.0.1"\n'
        )

    def get_colab_status(self, fresh: bool = False) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            running = self._proc is not None and self._proc.poll() is None
            if self._proc is not None and not running:
                self._tunnel_exit_code = self._proc.poll()
            tunnel_meta = {
                "running": running,
                "pid": self._proc.pid if running else None,
                "session": self._tunnel_session,
                "args": list(self._tunnel_args),
                "started_at": self._tunnel_started_at,
                "exit_code": self._tunnel_exit_code,
            }
            cached = self._colab_cache
            cache_age = now - self._colab_cache_at

        lpf_path = ROOT / "LPF_config.json"
        if not fresh and cached is not None and cache_age < 10.0:
            out = dict(cached)
            out["tunnel"] = tunnel_meta
            out["lpf_config_present"] = lpf_path.exists()
            out["cached"] = True
            return out

        script = (
            self._wsl_colab_preamble()
            + 'echo "===SESSIONS==="\n'
            + "colab sessions 2>&1 || true\n"
            + 'echo "===USAGE==="\n'
            + "colab usage 2>&1 || true\n"
        )
        try:
            rc, stdout, stderr = self.wsl_runner(script, 20)
            s_part, _, u_part = stdout.partition("===USAGE===")
            s_part = s_part.replace("===SESSIONS===", "").strip()
            u_part = u_part.strip()
            usage = parse_colab_usage(u_part)
            sessions = parse_colab_sessions(s_part)
            result = {
                "ok": rc == 0 and (usage["balance_cu"] is not None or "No active sessions" in s_part or bool(sessions)),
                "checked_at": now,
                "balance_cu": usage["balance_cu"],
                "usage_rate": usage["usage_rate"],
                "active_assignments": usage["active_assignments"],
                "verified_zero": usage["verified_zero"],
                "sessions": sessions,
                "raw_sessions": s_part,
                "raw_usage": u_part,
                "error": "" if u_part else (stderr or "Failed to query Colab CLI"),
                "tunnel": tunnel_meta,
                "lpf_config_present": lpf_path.exists(),
                "cached": False,
            }
        except Exception as exc:
            result = {
                "ok": False,
                "checked_at": now,
                "balance_cu": None,
                "usage_rate": None,
                "active_assignments": None,
                "verified_zero": False,
                "sessions": [],
                "raw_sessions": "",
                "raw_usage": "",
                "error": str(exc),
                "tunnel": tunnel_meta,
                "lpf_config_present": lpf_path.exists(),
                "cached": False,
            }
        with self._lock:
            self._colab_cache = dict(result)
            self._colab_cache_at = now
        return result

    def build_tunnel_args(self, payload: dict[str, Any]) -> tuple[str, int, list[str]]:
        session = str(payload.get("session", "anilab-anima")).strip()
        if not SESSION_RE.match(session):
            raise ValueError("Invalid session name (use 1-40 alphanumeric, '_' or '-' chars).")
        gpu = str(payload.get("gpu", "T4")).strip().upper()
        if gpu not in ALLOWED_GPUS:
            raise ValueError(f"Unsupported GPU: {gpu}")
        setup_mode = str(payload.get("setup_mode", "anima")).strip().lower()
        if setup_mode not in ALLOWED_MODES:
            raise ValueError(f"Unsupported setup_mode: {setup_mode}")
        profile = str(payload.get("anima_profile", "base")).strip().lower()
        if profile not in ALLOWED_PROFILES:
            raise ValueError(f"Unsupported anima_profile: {profile}")
        port = int(payload.get("port", self.comfy_port))
        if not (1024 <= port <= 65535):
            raise ValueError("Port must be between 1024 and 65535.")
        with_newbie = bool(payload.get("with_newbie", True))
        with_moss_loras = bool(payload.get("with_moss_loras", False))
        high_mem = bool(payload.get("high_mem", gpu != "T4"))
        auto_rm = bool(payload.get("auto_rm", True))

        args = [
            "wsl.exe",
            "-e",
            "bash",
            WSL_SCRIPT_PATH,
            "-s",
            session,
            "-p",
            str(port),
            "--gpu",
            gpu,
        ]
        if setup_mode == "anima":
            args.extend(["--setup-anima", "--anima-profile", profile])
        elif setup_mode == "moss":
            args.append("--setup-moss")
        elif setup_mode == "comfy":
            args.append("--setup-comfy")
        if with_newbie:
            args.append("--with-newbie")
        if with_moss_loras:
            args.append("--with-moss-loras")
        if not high_mem:
            args.append("--no-high-mem")
        if auto_rm:
            args.append("--rm")
        return session, port, args

    def start_tunnel(self, payload: dict[str, Any]) -> dict[str, Any]:
        session, port, cmd = self.build_tunnel_args(payload)
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return {
                    "ok": False,
                    "error": f"Tunnel already running (PID {self._proc.pid}, session {self._tunnel_session}).",
                }
            self.comfy_port = port
            self._logs.clear()
            self._log_seq = 0
            self._tunnel_session = session
            self._tunnel_args = cmd[4:]
            self._tunnel_started_at = time.time()
            self._tunnel_exit_code = None

        self._append_log("Launching: " + " ".join(cmd))
        proc = self.popen_factory(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
        )
        with self._lock:
            self._proc = proc

        def _pump() -> None:
            try:
                if proc.stdout is not None:
                    for raw_line in iter(proc.stdout.readline, b""):
                        self._append_log(_clean_text(raw_line))
            finally:
                code = proc.wait()
                with self._lock:
                    self._tunnel_exit_code = code
                self._append_log(f"Tunnel process exited with code {code}.")

        threading.Thread(target=_pump, daemon=True).start()
        return {"ok": True, "pid": proc.pid, "session": session, "port": port, "args": cmd[4:]}

    def get_logs(self, since: int = 0) -> dict[str, Any]:
        with self._lock:
            running = self._proc is not None and self._proc.poll() is None
            if self._proc is not None and not running:
                self._tunnel_exit_code = self._proc.poll()
            lines = [{"seq": seq, "text": text} for seq, text in self._logs if seq > since]
            return {
                "running": running,
                "exit_code": self._tunnel_exit_code,
                "session": self._tunnel_session,
                "next_seq": self._log_seq,
                "lines": lines,
            }

    def stop_colab(self, payload: dict[str, Any]) -> dict[str, Any]:
        target_session = str(payload.get("session", "")).strip()
        if target_session and not SESSION_RE.match(target_session):
            raise ValueError("Invalid session name.")

        # 1. Stop local SSH tunnel subprocess first if running
        with self._lock:
            proc = self._proc
            if not target_session and self._tunnel_session:
                target_session = self._tunnel_session
        if proc is not None and proc.poll() is None:
            self._append_log("Terminating local SSH tunnel process...")
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()

        # 2. Discover sessions to stop if none specified
        sessions_to_stop = [target_session] if target_session else []
        if not sessions_to_stop:
            cur = self.get_colab_status(fresh=True)
            sessions_to_stop = [s["name"] for s in cur.get("sessions", [])]

        # 3. Run 3x retry stop guardrail for each target session, then verify usage == 0.00/hr
        stop_lines = [self._wsl_colab_preamble()]
        for sess in sessions_to_stop:
            stop_lines.append(
                f'for i in 1 2 3; do colab stop -s "{sess}" && break; echo "Retry $i stopping {sess}"; sleep 5; done'
            )
        stop_lines.append('echo "===USAGE==="')
        stop_lines.append("colab usage 2>&1 || true")
        rc, stdout, stderr = self.wsl_runner("\n".join(stop_lines) + "\n", 45)
        self._append_log(f"Safe stop completed for {sessions_to_stop or ['<none>']} (rc={rc}).")

        _, _, u_part = stdout.partition("===USAGE===")
        usage = parse_colab_usage(u_part)
        # Invalidate status cache so next poll reflects stopped state
        with self._lock:
            self._colab_cache = None
        return {
            "ok": rc == 0,
            "stopped_sessions": sessions_to_stop,
            "balance_cu": usage["balance_cu"],
            "usage_rate": usage["usage_rate"],
            "active_assignments": usage["active_assignments"],
            "verified_zero": usage["verified_zero"],
            "raw": stdout,
            "stderr": stderr,
        }

    def get_comfy_status(self) -> dict[str, Any]:
        try:
            st_code, st_body, _ = self.comfy_requester(self.comfy_base_url, "/system_stats", "GET", None, 2.5)
            if st_code != 200:
                return {"online": False, "url": self.comfy_base_url, "error": f"HTTP {st_code}"}
            stats = json.loads(st_body.decode("utf-8"))
        except Exception as exc:
            return {"online": False, "url": self.comfy_base_url, "error": str(exc)}

        queue_running = 0
        queue_pending = 0
        try:
            q_code, q_body, _ = self.comfy_requester(self.comfy_base_url, "/queue", "GET", None, 2.0)
            if q_code == 200:
                q = json.loads(q_body.decode("utf-8"))
                queue_running = len(q.get("queue_running", []))
                queue_pending = len(q.get("queue_pending", []))
        except Exception:
            pass

        # Cache NewBie plugin detection for 30s once ComfyUI is reachable
        now = time.time()
        cached_at, newbie_ok, moss_layout_ok = self._newbie_probe_cache
        if now - cached_at > 30.0:
            newbie_ok = False
            moss_layout_ok = False
            try:
                c1, b1, _ = self.comfy_requester(
                    self.comfy_base_url, "/object_info/LLM_Prompt_Formatter", "GET", None, 2.0
                )
                if c1 == 200 and b"LLM_Prompt_Formatter" in b1:
                    newbie_ok = True
                c2, b2, _ = self.comfy_requester(
                    self.comfy_base_url, "/object_info/MOSS_Layout_Editor", "GET", None, 2.0
                )
                if c2 == 200 and b"MOSS_Layout_Editor" in b2:
                    moss_layout_ok = True
            except Exception:
                pass
            self._newbie_probe_cache = (now, newbie_ok, moss_layout_ok)

        sys_info = stats.get("system", {})
        devices = stats.get("devices", [])
        gpu = devices[0] if devices else {}
        gb = 1024 ** 3
        vram_total = round(gpu.get("vram_total", 0) / gb, 2) if gpu else 0.0
        vram_free = round(gpu.get("vram_free", 0) / gb, 2) if gpu else 0.0
        vram_used = round(max(vram_total - vram_free, 0.0), 2)
        vram_pct = round((vram_used / vram_total) * 100, 1) if vram_total > 0 else 0.0
        ram_total = round(sys_info.get("ram_total", 0) / gb, 2)
        ram_free = round(sys_info.get("ram_free", 0) / gb, 2)
        return {
            "online": True,
            "url": self.comfy_base_url,
            "comfyui_version": sys_info.get("comfyui_version", "unknown"),
            "gpu_name": gpu.get("name", "unknown"),
            "vram_total_gb": vram_total,
            "vram_free_gb": vram_free,
            "vram_used_gb": vram_used,
            "vram_pct": vram_pct,
            "ram_total_gb": ram_total,
            "ram_free_gb": ram_free,
            "queue_running": queue_running,
            "queue_pending": queue_pending,
            "newbie_loaded": newbie_ok,
            "moss_layout_loaded": moss_layout_ok,
        }

    def comfy_free(self) -> dict[str, Any]:
        code, body, _ = self.comfy_requester(
            self.comfy_base_url,
            "/free",
            "POST",
            {"unload_models": True, "free_memory": True},
            5.0,
        )
        return {"ok": code == 200, "status": code, "body": _clean_text(body)}

    def comfy_interrupt(self) -> dict[str, Any]:
        code, body, _ = self.comfy_requester(self.comfy_base_url, "/interrupt", "POST", {}, 5.0)
        return {"ok": code == 200, "status": code, "body": _clean_text(body)}

    def comfy_history(self, limit: int = 12) -> dict[str, Any]:
        try:
            code, body, _ = self.comfy_requester(
                self.comfy_base_url, f"/history?max_items={max(1, min(limit, 30))}", "GET", None, 3.0
            )
            if code != 200:
                return {"ok": False, "items": [], "error": f"HTTP {code}"}
            data = json.loads(body.decode("utf-8"))
        except Exception as exc:
            return {"ok": False, "items": [], "error": str(exc)}

        items = []
        for prompt_id, entry in data.items():
            outputs = entry.get("outputs", {})
            for node_id, node_out in outputs.items():
                for img in node_out.get("images", []):
                    fname = img.get("filename", "")
                    sub = img.get("subfolder", "")
                    ftype = img.get("type", "output")
                    q = urllib.parse.urlencode({"filename": fname, "subfolder": sub, "type": ftype})
                    items.append({
                        "prompt_id": prompt_id,
                        "node_id": node_id,
                        "filename": fname,
                        "subfolder": sub,
                        "type": ftype,
                        "view_url": f"/api/comfy/view?{q}",
                    })
        items.reverse()
        return {"ok": True, "items": items[:limit]}

    def comfy_view(self, query: str) -> tuple[int, bytes, str]:
        params = urllib.parse.parse_qs(query, keep_blank_values=True)
        fname = params.get("filename", [""])[0]
        sub = params.get("subfolder", [""])[0]
        ftype = params.get("type", ["output"])[0]
        if not fname or "/" in fname or "\\" in fname or ".." in fname:
            return 400, b"Invalid filename", "text/plain"
        safe_q = urllib.parse.urlencode({"filename": fname, "subfolder": sub, "type": ftype})
        return self.comfy_requester(self.comfy_base_url, f"/view?{safe_q}", "GET", None, 10.0)

    def diagnose_images(self, payload: dict[str, Any]) -> dict[str, Any]:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            img_path = self._materialize_image(payload, "image", tmp / "target.png")
            ref_path: Path | None = None
            if payload.get("reference_b64") or payload.get("reference_comfy"):
                ref_path = self._materialize_image(payload, "reference", tmp / "ref.png")
            cmd = [
                "uv",
                "run",
                "--quiet",
                "--with",
                "pillow",
                "--with",
                "numpy",
                "python",
                "-c",
                PROBE_SCRIPT,
                str(img_path),
            ]
            if ref_path is not None:
                cmd.append(str(ref_path))
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45, check=False)
            if proc.returncode != 0:
                return {"ok": False, "error": _clean_text(proc.stderr) or "Diagnostic probe failed"}
            data = json.loads(_clean_text(proc.stdout))
            data["ok"] = True
            return data

    def _materialize_image(self, payload: dict[str, Any], prefix: str, dest: Path) -> Path:
        b64_key = f"{prefix}_b64"
        comfy_key = f"{prefix}_comfy"
        if payload.get(b64_key):
            raw = str(payload[b64_key])
            if "," in raw and raw.startswith("data:"):
                raw = raw.split(",", 1)[1]
            dest.write_bytes(base64.b64decode(raw))
            return dest
        if payload.get(comfy_key):
            info = payload[comfy_key]
            q = urllib.parse.urlencode({
                "filename": str(info.get("filename", "")),
                "subfolder": str(info.get("subfolder", "")),
                "type": str(info.get("type", "output")),
            })
            code, body, _ = self.comfy_view(q)
            if code != 200:
                raise ValueError(f"Could not fetch ComfyUI image ({code})")
            dest.write_bytes(body)
            return dest
        raise ValueError(f"Missing {b64_key} or {comfy_key}")


def make_handler(state: MonitorState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep terminal output quiet and readable
            return

        def _send_json(self, data: Any, status: int = 200) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length > 25 * 1024 * 1024:
                raise ValueError("Request body exceeds 25 MB limit")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8") or "{}")

        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path == "/api/colab/status":
                fresh = qs.get("fresh", ["0"])[0] == "1"
                return self._send_json(state.get_colab_status(fresh=fresh))
            if path == "/api/colab/logs":
                since = int(qs.get("since", ["0"])[0] or "0")
                return self._send_json(state.get_logs(since=since))
            if path == "/api/comfy/status":
                return self._send_json(state.get_comfy_status())
            if path == "/api/comfy/history":
                limit = int(qs.get("limit", ["12"])[0] or "12")
                return self._send_json(state.comfy_history(limit=limit))
            if path == "/api/comfy/view":
                try:
                    code, body, ctype = state.comfy_view(parsed.query)
                except Exception as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 502)
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/anima/artists":
                artists_file = DATA_DIR / "anima_artists.json"
                data = json.loads(artists_file.read_text("utf-8")) if artists_file.exists() else {}
                loras = sorted(p.name for p in (DATA_DIR / "lora").glob("*.safetensors")) if (DATA_DIR / "lora").exists() else []
                return self._send_json({"ok": True, "artists": data, "loras": loras})

            name = path.lstrip("/") or "monitor.html"
            if name not in PUBLIC_FILES:
                return self.send_error(404)
            target = WEB_DIR / name
            if not target.exists():
                return self.send_error(404)
            data = target.read_bytes()
            ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
                ctype += "; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            try:
                payload = self._read_json()
                if path == "/api/colab/start":
                    res = state.start_tunnel(payload)
                    return self._send_json(res, 200 if res.get("ok") else 409)
                if path == "/api/colab/stop":
                    return self._send_json(state.stop_colab(payload))
                if path == "/api/comfy/free":
                    return self._send_json(state.comfy_free())
                if path == "/api/comfy/interrupt":
                    return self._send_json(state.comfy_interrupt())
                if path == "/api/anima/compile":
                    compiled = anima_core.compile_anima_hybrid(payload)
                    return self._send_json({"ok": True, "compiled": compiled})
                if path == "/api/diagnose":
                    return self._send_json(state.diagnose_images(payload))
                return self._send_json({"ok": False, "error": "Not found"}, 404)
            except ValueError as exc:
                return self._send_json({"ok": False, "error": str(exc)}, 400)
            except Exception as exc:
                return self._send_json({"ok": False, "error": str(exc)}, 500)

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="AniLab Local Monitor & Colab Control Plane")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18761)
    parser.add_argument("--comfy-port", type=int, default=8188)
    args = parser.parse_args()

    state = MonitorState(comfy_port=args.comfy_port)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(state))
    print(f"AniLab Monitor running at http://{args.host}:{args.port}/monitor.html")
    print(f"Watching forwarded ComfyUI at http://127.0.0.1:{args.comfy_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down AniLab Monitor...")
        server.server_close()


if __name__ == "__main__":
    main()
