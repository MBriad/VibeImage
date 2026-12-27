"""Standalone headless ComfyUI runner for Qwen-Image-2.1 / 2.1-Turbo (Colab CLI).

Supports single-image local retouching ("Qwen 2.1 二修") and multi-image
reference editing (up to 10 input images via native TextEncodeQwenImage21).
Zero custom nodes required — uses ComfyUI's native Qwen-Image-2.1 pipeline:
  UNETLoader -> QwenImage21Cache -> TextEncodeQwenImage21 -> KSampler -> VAEDecode

Weights (all from Comfy-Org/Qwen-Image-2.1):
  - Diffusion: qwen_image_2.1_turbo_int8_convrot.safetensors (7.26 GB, 8 steps, CFG 1.0)
               or qwen_image_2.1_int8_convrot.safetensors (7.26 GB, 25 steps, CFG 1.0)
  - Text Enc:  qwen3vl_8b_w4a8.safetensors (6.31 GB, T4-friendly)
               or qwen3vl_8b_int8_convrot.safetensors (9.35 GB, L4/A100)
  - VAE:       qwen_image_2.1_vae_bf16.safetensors (0.68 GB)

Executed on a Colab GPU VM via:
    colab exec -s anilab-qwen --timeout 900 --env ANILAB_JOB_FILE=/content/qwen_edit_job.json -f scripts/run_qwen_edit.py

Optional environment overrides (pass with --env KEY=VAL):
    ANILAB_JOB_FILE       Path to a JSON file containing a list of job dicts on the VM
    ANILAB_IMAGE1         Primary target image on VM (default: /content/input_1.png)
    ANILAB_PROMPT         Edit instruction (refer to images as <image1>, <image2>, ...)
    ANILAB_NEGATIVE       Negative prompt (default: ""; only used when cfg > 1)
    ANILAB_QWEN_VARIANT   turbo | base (default: turbo — 8 steps CFG 1.0)
    ANILAB_STEPS          Override steps (default: 8 for turbo, 25 for base)
    ANILAB_CFG            Override CFG (default: 1.0)
    ANILAB_SEED           Seed integer (default: 773916)
    ANILAB_RESOLUTION     Total pixel budget (0 = preserve input size rounded to 32; default: 0)
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

import torch
from huggingface_hub import hf_hub_download
from PIL import Image

COMFY = Path("/content/ComfyUI")
OUT_ROOT = Path("/content/qwen_edit_out")
HOST = "http://127.0.0.1:8188"

REPO = "Comfy-Org/Qwen-Image-2.1"
DIT_FILES = {
    "turbo": "diffusion_models/qwen_image_2.1_turbo_int8_convrot.safetensors",
    "base": "diffusion_models/qwen_image_2.1_int8_convrot.safetensors",
}
TE_T4 = "text_encoders/qwen3vl_8b_w4a8.safetensors"
TE_HIGH = "text_encoders/qwen3vl_8b_int8_convrot.safetensors"
VAE_FILE = "vae/qwen_image_2.1_vae_bf16.safetensors"


def run_cmd(cmd: list[str], cwd: Path | None = None) -> None:
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, check=True)


def check_gpu() -> tuple[str, float, bool]:
    assert torch.cuda.is_available(), "No CUDA GPU detected."
    name = torch.cuda.get_device_name(0)
    vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    bf16_ok = torch.cuda.is_bf16_supported()
    print(f"GPU: {name} | VRAM: {vram_gb:.1f} GiB | Native BF16: {bf16_ok}", flush=True)
    return name, vram_gb, bf16_ok


def ensure_comfyui() -> None:
    if not (COMFY / "main.py").exists():
        clone_tmp = Path("/content/ComfyUI_clone")
        if clone_tmp.exists():
            shutil.rmtree(clone_tmp)
        run_cmd(["git", "clone", "--depth", "1", "https://github.com/comfyanonymous/ComfyUI.git", str(clone_tmp)])
        if COMFY.exists():
            for p in COMFY.rglob("*"):
                if p.is_file():
                    rel = p.relative_to(COMFY)
                    dst = clone_tmp / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(p, dst)
            shutil.rmtree(COMFY)
        clone_tmp.rename(COMFY)
        run_cmd([sys.executable, "-m", "pip", "install", "-q", "-r", str(COMFY / "requirements.txt")])


def dl_to(repo: str, repo_file: str, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.stat().st_size > 10_000_000:
        print(f"  [SKIP] {dst.name} ({dst.stat().st_size / (1024**3):.2f} GiB)", flush=True)
        return dst
    print(f"  [DL] {repo}/{repo_file} ...", flush=True)
    cached = hf_hub_download(repo_id=repo, filename=repo_file)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    os.symlink(cached, dst)
    print(f"  [OK] {dst.name} ({Path(cached).stat().st_size / (1024**3):.2f} GiB)", flush=True)
    return dst


def start_comfyui(lowvram: bool = True) -> subprocess.Popen | None:
    try:
        urllib.request.urlopen(f"{HOST}/system_stats", timeout=2)
        print(f"ComfyUI already running at {HOST}", flush=True)
        return None
    except Exception:
        pass

    cmd = [
        sys.executable,
        str(COMFY / "main.py"),
        "--listen",
        "127.0.0.1",
        "--port",
        "8188",
        "--disable-auto-launch",
    ]
    if lowvram:
        cmd.append("--lowvram")
    log_f = open("/content/comfyui_qwen21.log", "w")
    proc = subprocess.Popen(cmd, cwd=str(COMFY), stdout=log_f, stderr=subprocess.STDOUT)
    for _ in range(120):
        try:
            urllib.request.urlopen(f"{HOST}/system_stats", timeout=2)
            print(f"ComfyUI ready at {HOST}", flush=True)
            return proc
        except Exception:
            time.sleep(1)
    raise RuntimeError("ComfyUI failed to start within 120s. Check /content/comfyui_qwen21.log")


def stage_input_image(src_path: str) -> tuple[str, int, int]:
    src = Path(src_path)
    assert src.exists(), f"Input image not found: {src}"
    inp_dir = COMFY / "input"
    inp_dir.mkdir(parents=True, exist_ok=True)
    dst = inp_dir / src.name
    if src.resolve() != dst.resolve():
        shutil.copy2(src, dst)
    with Image.open(dst) as im:
        w, h = im.size
    return dst.name, w, h


def build_workflow(
    job: dict,
    dit_name: str,
    te_name: str,
    vae_name: str,
    variant: str,
) -> tuple[dict, int, int]:
    wf: dict = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": dit_name, "weight_dtype": "default"},
        },
        "2": {
            "class_type": "QwenImage21Cache",
            "inputs": {"model": ["1", 0], "device": "auto", "dtype": "default"},
        },
        "3": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": te_name, "type": "qwen_image", "device": "default"},
        },
        "4": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": vae_name},
        },
    }

    enc_inputs: dict = {
        "clip": ["3", 0],
        "vae": ["4", 0],
        "prompt": job["prompt"],
        "negative_prompt": job.get("negative_prompt", ""),
        "resolution": int(job.get("resolution", os.environ.get("ANILAB_RESOLUTION", "0"))),
    }

    # Support up to 10 reference images: image1..image10 (or images list)
    img_paths: list[str] = []
    if job.get("images"):
        img_paths = list(job["images"])
    else:
        for i in range(1, 11):
            p = job.get(f"image{i}")
            if p:
                img_paths.append(p)
    assert img_paths, "At least one input image (image1) is required."

    w_out, h_out = 1024, 1024
    for idx, p in enumerate(img_paths[:10], 1):
        fname, w, h = stage_input_image(p)
        if idx == 1:
            w_out, h_out = w, h
        node_id = str(10 + idx)
        wf[node_id] = {"class_type": "LoadImage", "inputs": {"image": fname}}
        enc_inputs[f"images.image_{idx}"] = [node_id, 0]

    wf["30"] = {"class_type": "TextEncodeQwenImage21", "inputs": enc_inputs}

    default_steps = 8 if variant == "turbo" else 25
    wf["31"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": ["2", 0],
            "positive": ["30", 0],
            "negative": ["30", 1],
            "latent_image": ["30", 2],
            "seed": int(job.get("seed", 773916)),
            "steps": int(job.get("steps", default_steps)),
            "cfg": float(job.get("cfg", 1.0)),
            "sampler_name": job.get("sampler_name", "euler"),
            "scheduler": job.get("scheduler", "simple"),
            "denoise": float(job.get("denoise", 1.0)),
        },
    }
    wf["32"] = {
        "class_type": "VAEDecode",
        "inputs": {"samples": ["31", 0], "vae": ["4", 0]},
    }
    wf["33"] = {
        "class_type": "SaveImage",
        "inputs": {"images": ["32", 0], "filename_prefix": job["id"]},
    }
    return wf, w_out, h_out


def queue_and_wait(wf: dict) -> Path:
    client_id = str(uuid.uuid4())
    payload = json.dumps({"prompt": wf, "client_id": client_id}).encode("utf-8")
    req = urllib.request.Request(
        f"{HOST}/prompt",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.loads(r.read())
    pid = resp["prompt_id"]
    print(f"  prompt_id={pid}", flush=True)

    while True:
        with urllib.request.urlopen(f"{HOST}/history/{pid}", timeout=30) as r:
            hist = json.loads(r.read())
        if pid in hist:
            rec = hist[pid]
            status = rec.get("status", {})
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI execution error: {json.dumps(status, ensure_ascii=False)[:1000]}")
            outs = rec.get("outputs", {})
            for node_out in outs.values():
                for img in node_out.get("images", []):
                    sub = img.get("subfolder", "")
                    fn = img["filename"]
                    p = COMFY / "output" / sub / fn
                    if p.exists():
                        return p
            raise RuntimeError("Job finished with no output images.")
        time.sleep(2)


def load_jobs() -> list[dict]:
    job_file = os.environ.get("ANILAB_JOB_FILE")
    if job_file and Path(job_file).exists():
        data = json.loads(Path(job_file).read_text(encoding="utf-8"))
        return data if isinstance(data, list) else [data]
    return [
        {
            "id": "qwen21_edit_default",
            "image1": os.environ.get("ANILAB_IMAGE1", "/content/input_1.png"),
            "prompt": os.environ.get("ANILAB_PROMPT", "Fix structural alignment in <image1>."),
            "negative_prompt": os.environ.get("ANILAB_NEGATIVE", ""),
            "seed": int(os.environ.get("ANILAB_SEED", "773916")),
        }
    ]


def main() -> None:
    print("=== [1/5] GPU Check ===", flush=True)
    _, vram_gb, _ = check_gpu()

    variant = os.environ.get("ANILAB_QWEN_VARIANT", "turbo").lower()
    if variant not in DIT_FILES:
        variant = "turbo"
    dit_repo_file = DIT_FILES[variant]
    te_repo_file = TE_T4 if vram_gb < 20.0 else TE_HIGH
    print(f"Mode: Qwen-Image-2.1 ({variant}) | DiT={Path(dit_repo_file).name} | TE={Path(te_repo_file).name}", flush=True)

    print("=== [2/5] Install / Check ComfyUI ===", flush=True)
    ensure_comfyui()

    print("=== [3/5] Download Qwen-Image-2.1 Weights ===", flush=True)
    dit_dst = dl_to(REPO, dit_repo_file, COMFY / "models" / "diffusion_models" / Path(dit_repo_file).name)
    te_dst = dl_to(REPO, te_repo_file, COMFY / "models" / "text_encoders" / Path(te_repo_file).name)
    vae_dst = dl_to(REPO, VAE_FILE, COMFY / "models" / "vae" / Path(VAE_FILE).name)

    print("=== [4/5] Start Headless ComfyUI ===", flush=True)
    start_comfyui(lowvram=True)

    print("=== [5/5] Run Qwen-Image-2.1 Jobs ===", flush=True)
    jobs = load_jobs()
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    summary = []
    for idx, job in enumerate(jobs, 1):
        wf, w, h = build_workflow(job, dit_dst.name, te_dst.name, vae_dst.name, variant)
        print(f"\n[{idx}/{len(jobs)}] Editing {job['id']} ({w}x{h})...", flush=True)
        t0 = time.time()
        out_png = queue_and_wait(wf)
        dt = time.time() - t0

        job_dir = OUT_ROOT / job["id"]
        job_dir.mkdir(parents=True, exist_ok=True)
        seed = int(job.get("seed", 773916))
        dst_png = job_dir / f"01-seed-{seed}.png"
        shutil.copy2(out_png, dst_png)

        with Image.open(dst_png) as im_out:
            ow, oh = im_out.size
            prev = im_out.convert("RGB")
            prev.thumbnail((1280, 1280))
            prev.save(job_dir / "preview.jpg", quality=88)

        (job_dir / "workflow_api.json").write_text(json.dumps(wf, indent=2, ensure_ascii=False), encoding="utf-8")
        meta = dict(job)
        meta.update(
            {
                "engine": f"qwen-image-2.1-{variant}",
                "dit": dit_dst.name,
                "te": te_dst.name,
                "vae": vae_dst.name,
                "width": ow,
                "height": oh,
                "seconds": round(dt, 2),
            }
        )
        (job_dir / f"01-seed-{seed}.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  [OK] {job['id']} | {ow}x{oh} | {dt:.2f}s -> {job_dir}", flush=True)
        summary.append({"id": job["id"], "size": f"{ow}x{oh}", "seconds": round(dt, 2), "dir": str(job_dir)})

    (OUT_ROOT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== DONE ===", flush=True)
    print(json.dumps(summary, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
