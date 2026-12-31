"""Standalone headless ComfyUI runner for Anima (Base / Aesthetic / Turbo) on Colab CLI.

Runs on T4 (15 GiB, standard RAM), L4, or A100 via:
    colab exec -s anilab-anima --timeout 600 -f scripts/run_anima.py

Optional environment overrides (pass with --env KEY=VAL):
    ANILAB_PROFILE    base | aesthetic | turbo (default: base)
    ANILAB_JOB_FILE   Path to a JSON file containing a list of job dicts on the VM
    ANILAB_PROMPT     Override default positive prompt
    ANILAB_NEGATIVE   Override default negative prompt
    ANILAB_WIDTH      Canvas width (multiple of 8, default: 832)
    ANILAB_HEIGHT     Canvas height (multiple of 8, default: 1216)
    ANILAB_STEPS      Override profile steps
    ANILAB_CFG        Override profile CFG
    ANILAB_SEED       Seed integer (default: 142857)
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

import requests
import torch
from huggingface_hub import hf_hub_download
from PIL import Image

BASE_REPO = "circlestone-labs/Anima"
COMFY = Path("/content/ComfyUI")
OUT_ROOT = Path("/content/anima_out")
HOST = "http://127.0.0.1:8188"

PROFILES = {
    "turbo": {
        "unet_name": "anima-turbo-v1.2b.safetensors",
        "clip_name": "qwen_3_06b_base.safetensors",
        "vae_name": "qwen_image_vae.safetensors",
        "steps": 10,
        "cfg": 1.0,
        "sampler_name": "euler",
        "scheduler": "simple",
    },
    "base": {
        "unet_name": "anima-base-v1.0.safetensors",
        "clip_name": "qwen_3_06b_base.safetensors",
        "vae_name": "qwen_image_vae.safetensors",
        "steps": 30,
        "cfg": 4.0,
        "sampler_name": "er_sde",
        "scheduler": "simple",
    },
    "aesthetic": {
        "unet_name": "anima-aesthetic-v1.1.safetensors",
        "clip_name": "qwen_3_06b_base.safetensors",
        "vae_name": "qwen_image_vae.safetensors",
        "steps": 30,
        "cfg": 4.0,
        "sampler_name": "er_sde",
        "scheduler": "simple",
    },
}

DEFAULT_PROMPT = (
    "masterpiece, best quality, safe, solo, silver hair, blue eyes, diamond silver earrings, "
    "black long coat, rain, city lights, night, tokyo.\n"
    "An adult swordswoman in three-quarter profile looks to the right on a rain-slicked Tokyo street at night. "
    "Cool blue shadows wrap her hair and coat, while a subdued distant street lamp softly glows behind her "
    "without overpowering her face. Clean anime linework, wet pavement reflections, atmospheric depth."
)
DEFAULT_NEGATIVE = (
    "worst quality, low quality, score_1, score_2, score_3, blurry, jpeg artifacts, "
    "watermark, signature, logo, bad anatomy, extra fingers, missing fingers, "
    "harsh diagonal shadow band across face, spotlight slash across head, "
    "missing earrings, duplicated character."
)


def verify_safetensors(path: Path) -> tuple[bool, str]:
    if not path.exists():
        return False, "missing"
    size = path.stat().st_size
    if size < 1_000_000:
        return False, f"too small ({size} B)"
    try:
        with path.open("rb") as f:
            raw_len = f.read(8)
            if len(raw_len) < 8:
                return False, "short header length"
            hdr_len = struct.unpack("<Q", raw_len)[0]
            if not (2 <= hdr_len <= 50_000_000):
                return False, f"invalid header length ({hdr_len})"
            hdr_bytes = f.read(hdr_len)
            if len(hdr_bytes) != hdr_len:
                return False, "truncated header"
            json.loads(hdr_bytes.decode("utf-8"))
        return True, f"{size / 1024**2:.1f} MB | hdr {hdr_len} B"
    except Exception as err:
        return False, f"error: {err}"


def api_get(path: str):
    with urllib.request.urlopen(f"{HOST}{path}", timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def api_post(path: str, payload: dict):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{HOST}{path}", data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read().decode("utf-8").strip()
        return json.loads(raw) if raw else {}


def server_ready() -> bool:
    try:
        api_get("/system_stats")
        return True
    except Exception:
        return False


def find_output_images(history: dict, preferred_node: str = "9") -> list[dict]:
    outputs = history.get("outputs", {})
    if preferred_node in outputs and outputs[preferred_node].get("images"):
        return outputs[preferred_node]["images"]
    for node_out in outputs.values():
        if isinstance(node_out, dict) and node_out.get("images"):
            return node_out["images"]
    return []


def load_jobs(profile: dict) -> list[dict]:
    job_file = os.environ.get("ANILAB_JOB_FILE", "").strip()
    if job_file:
        data = json.loads(Path(job_file).read_text(encoding="utf-8"))
        return data if isinstance(data, list) else [data]

    width = int(os.environ.get("ANILAB_WIDTH", "832"))
    height = int(os.environ.get("ANILAB_HEIGHT", "1216"))
    if width % 8 != 0 or height % 8 != 0:
        raise ValueError(f"width/height must be multiples of 8 (got {width}x{height})")

    return [
        {
            "id": os.environ.get("ANILAB_JOB_ID", "anima_rain_default"),
            "prompt": os.environ.get("ANILAB_PROMPT", DEFAULT_PROMPT).strip(),
            "negative_prompt": os.environ.get("ANILAB_NEGATIVE", DEFAULT_NEGATIVE).strip(),
            "width": width,
            "height": height,
            "steps": int(os.environ.get("ANILAB_STEPS", str(profile["steps"]))),
            "cfg": float(os.environ.get("ANILAB_CFG", str(profile["cfg"]))),
            "seed": int(os.environ.get("ANILAB_SEED", "142857")),
            "sampler_name": os.environ.get("ANILAB_SAMPLER", profile["sampler_name"]),
            "scheduler": os.environ.get("ANILAB_SCHEDULER", profile["scheduler"]),
            "loras": [],
        }
    ]


def build_anima_graph(job: dict, profile: dict) -> dict:
    input_image = str(job.get("input_image") or "").strip()
    denoise = float(job.get("denoise", 0.42 if input_image else 1.0))

    graph = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": profile["unet_name"], "weight_dtype": "default"},
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": profile["clip_name"], "type": "stable_diffusion", "device": "default"},
        },
        "3": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": profile["vae_name"]},
        },
        "4": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": job["prompt"], "clip": ["2", 0]},
        },
        "5": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": job.get("negative_prompt", ""), "clip": ["2", 0]},
        },
    }

    if input_image:
        graph["6"] = {
            "class_type": "LoadImage",
            "inputs": {"image": Path(input_image).name},
        }
        graph["10"] = {
            "class_type": "VAEEncode",
            "inputs": {"pixels": ["6", 0], "vae": ["3", 0]},
        }
        latent_ref = ["10", 0]
    else:
        graph["6"] = {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": int(job["width"]), "height": int(job["height"]), "batch_size": 1},
        }
        latent_ref = ["6", 0]

    model_ref = ["1", 0]
    for idx, lora in enumerate(job.get("loras", []), 1):
        strength = float(lora["strength"])
        if strength == 0.0:
            continue
        node_id = str(100 + idx)
        graph[node_id] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": model_ref,
                "lora_name": lora["file"],
                "strength_model": strength,
            },
        }
        model_ref = [node_id, 0]

    graph["7"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": model_ref,
            "positive": ["4", 0],
            "negative": ["5", 0],
            "latent_image": latent_ref,
            "seed": int(job["seed"]),
            "steps": int(job.get("steps", profile["steps"])),
            "cfg": float(job.get("cfg", profile["cfg"])),
            "sampler_name": job.get("sampler_name", profile["sampler_name"]),
            "scheduler": job.get("scheduler", profile["scheduler"]),
            "denoise": denoise,
        },
    }
    graph["8"] = {
        "class_type": "VAEDecode",
        "inputs": {"samples": ["7", 0], "vae": ["3", 0]},
    }
    graph["9"] = {
        "class_type": "SaveImage",
        "inputs": {
            "filename_prefix": f"anilab_anima_{job['id']}_{job['seed']}",
            "images": ["8", 0],
        },
    }
    return graph


def ensure_comfyui() -> None:
    if not (COMFY / "main.py").exists():
        tmp_comfy = Path("/content/ComfyUI_clone")
        if tmp_comfy.exists():
            shutil.rmtree(tmp_comfy)
        subprocess.check_call(
            ["git", "clone", "--depth", "1", "https://github.com/comfyanonymous/ComfyUI.git", str(tmp_comfy)]
        )
        existing_loras = COMFY / "models" / "loras"
        if existing_loras.exists():
            dest_loras = tmp_comfy / "models" / "loras"
            dest_loras.mkdir(parents=True, exist_ok=True)
            for item in existing_loras.iterdir():
                target = dest_loras / item.name
                if target.exists():
                    target.unlink()
                shutil.move(str(item), str(target))
        if COMFY.exists():
            shutil.rmtree(COMFY)
        tmp_comfy.rename(COMFY)
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "-r", str(COMFY / "requirements.txt")])
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "huggingface_hub", "Pillow", "requests"])


def main() -> None:
    profile_name = os.environ.get("ANILAB_PROFILE", "base").strip().lower()
    if profile_name not in PROFILES:
        raise ValueError(f"Unsupported ANILAB_PROFILE={profile_name} (expected: {', '.join(PROFILES)})")
    profile = PROFILES[profile_name]
    jobs = load_jobs(profile)

    print("=== [1/5] GPU Check ===", flush=True)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA not available")
    props = torch.cuda.get_device_properties(0)
    print(f"GPU: {props.name} | VRAM: {props.total_memory / 1024**3:.1f} GiB | Profile: {profile_name}", flush=True)

    print("=== [2/5] Install / Check ComfyUI ===", flush=True)
    ensure_comfyui()

    print("=== [3/5] Verify Any Referenced LoRAs ===", flush=True)
    lora_dir = COMFY / "models" / "loras"
    lora_dir.mkdir(parents=True, exist_ok=True)
    for job in jobs:
        for lora in job.get("loras", []):
            p = lora_dir / lora["file"]
            ok, msg = verify_safetensors(p)
            print(f"  LoRA {lora['file']}: ok={ok} ({msg})", flush=True)
            if not ok:
                raise RuntimeError(f"Missing or invalid LoRA: {p} ({msg})")

    print("=== [4/5] Download circlestone-labs/Anima Weights ===", flush=True)
    info = requests.get(f"https://huggingface.co/api/models/{BASE_REPO}", timeout=45)
    info.raise_for_status()
    data = info.json()
    rev = data["sha"]
    names = {f["rfilename"] for f in data["siblings"]}
    targets = {
        "diffusion_models": profile["unet_name"],
        "text_encoders": profile["clip_name"],
        "vae": profile["vae_name"],
    }
    for folder, fname in targets.items():
        rel = f"split_files/{folder}/{fname}"
        if rel not in names:
            raise ValueError(f"Expected weight missing from repo manifest: {rel}")
        local_path = COMFY / "models" / folder / fname
        local_path.parent.mkdir(parents=True, exist_ok=True)
        if local_path.exists() and local_path.stat().st_size > 10_000_000:
            print(f"  [SKIP] {folder}/{fname} ({local_path.stat().st_size / 1024**3:.2f} GiB)", flush=True)
            continue
        print(f"  [DL] {rel} (rev {rev[:8]}) ...", flush=True)
        cached = hf_hub_download(repo_id=BASE_REPO, revision=rev, filename=rel)
        if local_path.is_symlink() or local_path.exists():
            local_path.unlink()
        local_path.symlink_to(cached)
        ok, msg = verify_safetensors(local_path)
        if not ok:
            raise RuntimeError(f"Invalid weight {local_path.name}: {msg}")
        print(f"  [OK] {folder}/{fname} ({msg})", flush=True)

    print("=== [5/5] Start Headless ComfyUI & Run Jobs ===", flush=True)
    if not server_ready():
        log_path = Path("/content/comfyui.log")
        log_f = open(log_path, "ab")
        proc = subprocess.Popen(
            [sys.executable, "main.py", "--listen", "127.0.0.1", "--port", "8188", "--disable-auto-launch"],
            cwd=str(COMFY),
            stdout=log_f,
            stderr=subprocess.STDOUT,
        )
        for _ in range(90):
            if server_ready():
                break
            if proc.poll() is not None:
                print(log_path.read_text(errors="replace")[-3000:], flush=True)
                raise RuntimeError("ComfyUI exited unexpectedly")
            time.sleep(2)
        else:
            print(log_path.read_text(errors="replace")[-3000:], flush=True)
            raise TimeoutError("Timed out waiting for ComfyUI")
    print("ComfyUI ready at", HOST, flush=True)

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    summary = []
    for idx, job in enumerate(jobs, 1):
        t0 = time.monotonic()
        input_image = str(job.get("input_image") or "").strip()
        denoise = float(job.get("denoise", 0.42 if input_image else 1.0))
        if input_image:
            src_path = Path(input_image)
            if not src_path.is_file():
                raise FileNotFoundError(f"Missing input_image for img2img job {job['id']}: {src_path}")
            in_dir = COMFY / "input"
            in_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, in_dir / src_path.name)
            print(f"\n[{idx}/{len(jobs)}] Running img2img {job['id']} (denoise={denoise}, src={src_path.name})...", flush=True)
        else:
            print(f"\n[{idx}/{len(jobs)}] Running {job['id']} ({job['width']}x{job['height']})...", flush=True)
        graph = build_anima_graph(job, profile)
        resp = api_post("/prompt", {"prompt": graph, "client_id": str(uuid.uuid4())})
        prompt_id = resp["prompt_id"]
        print(f"  prompt_id={prompt_id}", flush=True)

        history = None
        while True:
            hdata = api_get(f"/history/{prompt_id}")
            if prompt_id in hdata:
                history = hdata[prompt_id]
                break
            time.sleep(2)

        status = history.get("status", {})
        if status.get("status_str") == "error":
            raise RuntimeError(f"Generation failed for {job['id']}: {json.dumps(status, ensure_ascii=False)}")

        images = find_output_images(history)
        if not images:
            raise RuntimeError(f"No output images for {job['id']}")

        info = images[0]
        src_img = COMFY / "output" / info.get("subfolder", "") / info["filename"]
        elapsed = round(time.monotonic() - t0, 2)

        out_dir = OUT_ROOT / job["id"]
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        target = out_dir / f"01-seed-{job['seed']}.png"
        shutil.copy2(src_img, target)
        img = Image.open(target)

        preview = img.convert("RGB")
        preview.thumbnail((768, 1024))
        preview.save(out_dir / "preview.jpg")

        (out_dir / "workflow_api.json").write_text(
            json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        meta = dict(
            model="anima",
            profile=profile_name,
            job_id=job["id"],
            backend="comfyui-headless-cli",
            repo=BASE_REPO,
            revision=rev,
            prompt=job["prompt"],
            negative_prompt=job.get("negative_prompt", ""),
            seed=job["seed"],
            width=img.width,
            height=img.height,
            steps=job.get("steps", profile["steps"]),
            cfg=job.get("cfg", profile["cfg"]),
            sampler=job.get("sampler_name", profile["sampler_name"]),
            scheduler=job.get("scheduler", profile["scheduler"]),
            denoise=denoise,
            input_image=Path(input_image).name if input_image else None,
            loras=job.get("loras", []),
            weights=targets,
            image=target.name,
            gpu=torch.cuda.get_device_name(0),
            seconds=elapsed,
        )
        target.with_suffix(".json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"  [OK] {job['id']} | {img.width}x{img.height} | {elapsed}s -> {out_dir}", flush=True)
        summary.append({"id": job["id"], "size": f"{img.width}x{img.height}", "seconds": elapsed, "dir": str(out_dir)})

        if idx < len(jobs):
            try:
                api_post("/free", {"unload_models": False, "free_memory": True})
            except Exception as err:
                print("  POST /free failed (ignored):", err, flush=True)

    (OUT_ROOT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n=== DONE ===", flush=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
