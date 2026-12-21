# /// script
# dependencies = ["pillow", "playwright"]
# ///
"""Offline + read-only WSL verification suite for AniLab Monitor & NewBie tunnel."""

from __future__ import annotations

import base64
import io
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from PIL import Image
from playwright.sync_api import sync_playwright

from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import monitor_server as ms


def main() -> None:
    # 1. Colab usage & session parser checks
    u = ms.parse_colab_usage(
        "Current balance: 168.05 compute units\nUsage rate: 0.00/hr\nActive assignments: 0"
    )
    assert u["balance_cu"] == 168.05 and u["usage_rate"] == 0.0 and u["verified_zero"] is True
    assert ms.parse_colab_sessions("[colab] No active sessions found on server.") == []
    s2 = ms.parse_colab_sessions("SESSION   GPU\nanilab-anima   T4 running\n")
    assert len(s2) == 1 and s2[0]["name"] == "anilab-anima"

    # 2. Mocked WSL + Mocked ComfyUI/NewBie end-to-end checks
    def fake_wsl(script: str, timeout: int = 20) -> tuple[int, str, str]:
        if "colab stop" in script:
            return (
                0,
                "Stopped.\n===USAGE===\nCurrent balance: 168.05 compute units\nUsage rate: 0.00/hr\nActive assignments: 0",
                "",
            )
        return (
            0,
            "===SESSIONS===\nanilab-anima  T4\n===USAGE===\nCurrent balance: 168.05 compute units\nUsage rate: 1.96/hr\nActive assignments: 1",
            "",
        )

    buf_dark = io.BytesIO()
    Image.new("RGB", (96, 128), (30, 50, 90)).save(buf_dark, format="PNG")
    dark_png = buf_dark.getvalue()
    buf_bright = io.BytesIO()
    Image.new("RGB", (96, 128), (220, 215, 200)).save(buf_bright, format="PNG")
    bright_png = buf_bright.getvalue()

    def fake_comfy(base: str, path: str, method: str = "GET", body=None, timeout: float = 3.0):
        if path == "/system_stats":
            return (
                200,
                json.dumps({
                    "system": {"comfyui_version": "0.18.0", "ram_total": 53 * 1024**3, "ram_free": 40 * 1024**3},
                    "devices": [{"name": "cuda:0 Tesla T4", "vram_total": 15 * 1024**3, "vram_free": 9 * 1024**3}],
                }).encode(),
                "application/json",
            )
        if path == "/queue":
            return 200, json.dumps({"queue_running": [["x"]], "queue_pending": []}).encode(), "application/json"
        if path == "/object_info/LLM_Prompt_Formatter":
            return 200, b'{"LLM_Prompt_Formatter":{}}', "application/json"
        if path == "/object_info/MOSS_Layout_Editor":
            return 200, b'{"MOSS_Layout_Editor":{}}', "application/json"
        if path.startswith("/history"):
            return (
                200,
                json.dumps({
                    "p1": {"outputs": {"9": {"images": [{"filename": "demo_00001.png", "subfolder": "", "type": "output"}]}}}
                }).encode(),
                "application/json",
            )
        if path.startswith("/view"):
            return 200, dark_png, "image/png"
        if path in ("/free", "/interrupt") and method == "POST":
            return 200, b"ok", "text/plain"
        return 404, b"not found", "text/plain"

    class DummyProc:
        pid = 42424

        def __init__(self, cmd, **kw):
            self.cmd = cmd
            self.stdout = io.BytesIO(b"Tools OK\nREADY: ComfyUI listening on 127.0.0.1:8188 (NewBie=1)\n")
            self._done = False

        def poll(self):
            return 0 if self._done else None

        def wait(self, timeout=None):
            self._done = True
            return 0

        def terminate(self):
            self._done = True

    state = ms.MonitorState(wsl_runner=fake_wsl, comfy_requester=fake_comfy, popen_factory=DummyProc)
    try:
        state.build_tunnel_args({"session": "bad;rm -rf /"})
        raise AssertionError("Injection was not rejected!")
    except ValueError:
        pass
    _, _, args = state.build_tunnel_args(
        {"session": "anilab-anima", "gpu": "T4", "setup_mode": "anima", "with_newbie": True}
    )
    assert "--with-newbie" in args and "--setup-anima" in args and "--rm" in args

    srv = ThreadingHTTPServer(("127.0.0.1", 0), ms.make_handler(state))
    port_srv = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{port_srv}"

    try:
        # Test /api/diagnose
        req = urllib.request.Request(
            f"{base_url}/api/diagnose",
            data=json.dumps({
                "image_comfy": {"filename": "demo_00001.png", "subfolder": "", "type": "output"},
                "reference_b64": "data:image/png;base64," + base64.b64encode(bright_png).decode(),
            }).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            diag = json.loads(resp.read().decode())
        assert diag["ok"] is True
        assert diag["image"]["dark"] == 1.0 and diag["reference"]["bright"] == 1.0
        assert diag["diff"]["mean"] < -0.5 and len(diag["diff"]["grid6x6"]) == 6

        # Test /api/colab/stop safe 3x retry + verified_zero
        stop_req = urllib.request.Request(
            f"{base_url}/api/colab/stop",
            data=json.dumps({"session": "anilab-anima"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(stop_req, timeout=15) as resp:
            stopped = json.loads(resp.read().decode())
        assert stopped["ok"] is True and stopped["verified_zero"] is True

        # Test monitor.html in headless Edge (desktop + mobile)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", headless=True
            )
            page = browser.new_page(viewport={"width": 1280, "height": 860})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{base_url}/monitor.html")
            page.wait_for_function("document.querySelector('#newbieText').textContent.includes('MOSS Layout')")
            assert "168.05" in page.inner_text("#balanceCu")
            assert "Tesla T4" in page.inner_text("#gpuName")
            assert page.locator(".thumb").count() == 1

            page.locator(".thumb").first.click()
            page.click("#runDiagBtn")
            page.wait_for_selector("#diagResult:not(.hidden)", timeout=45000)
            assert page.locator(".lum-cell").count() == 36

            page.click("#tabAnima")
            page.click("#compileAnimaBtn")
            page.wait_for_function("document.querySelector('#anOut').value.includes('masterpiece')")

            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.body.scrollWidth <= innerWidth")
            assert not errors, f"Page errors: {errors}"
            browser.close()
        print("PASS verify_monitor: parser, injection guard, stop-zero, diagnose, desktop/mobile UI")
    finally:
        srv.shutdown()

    # 3. Live read-only WSL colab status smoke test (0 GPU allocated)
    live = ms.MonitorState().get_colab_status(fresh=True)
    assert live["ok"] is True and live["balance_cu"] is not None
    print(f"PASS live WSL colab usage: balance={live['balance_cu']} CU, rate={live['usage_rate']}/hr")


if __name__ == "__main__":
    main()
