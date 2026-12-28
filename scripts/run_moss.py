"""Standalone headless ComfyUI runner for MOSS-Image SFT (Colab CLI).

Executed on a Colab GPU VM (L4 24GB or A100 recommended; native BF16 required) via:
    colab exec -s anilab-moss --timeout 600 -f scripts/run_moss.py

Optional environment overrides (pass with --env KEY=VAL):
    ANILAB_JOB_FILE   Path to a JSON file containing a list of job dicts on the VM
    ANILAB_PROMPT     Override default positive prompt (natural language or compiled JSON)
    ANILAB_NEGATIVE   Override negative prompt
    ANILAB_WIDTH      Canvas width (multiple of 16, default: 768)
    ANILAB_HEIGHT     Canvas height (multiple of 16, default: 1024)
    ANILAB_STEPS      Inference steps (default: 30)
    ANILAB_CFG        CFG scale (default: 3.0)
    ANILAB_SEED       Seed integer (default: 142857)
    ANILAB_SLG        SkipLayerGuidance single_layers (default: "22", empty to disable)
    ANILAB_VARIANT    sft_int8 | base_int8 | sft_bf16 | base_bf16 (default: sft_int8)
    ANILAB_TE         int8_convrot | w4a8_gptq | bf16 (default: int8_convrot)
    ANILAB_INPUT_IMAGE Optional input image path for img2img LoRA style-wash (e.g. from ModelScope)
    ANILAB_DENOISE    KSampler denoise strength when input_image is set (default: 0.45)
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

import torch
from huggingface_hub import hf_hub_download
from PIL import Image

BASE_REPO = "Comfy-Org/MOSS-Image"
BASE_REV = os.environ.get("ANILAB_MOSS_REV", "2929efe3cdd506c0a430bcfca70a9a8d805cc095")
COMFY = Path("/content/ComfyUI")
OUT_ROOT = Path("/content/moss_out")
HOST = "http://127.0.0.1:8188"

DIT_MAP = {
    "sft_int8": "moss_image_sft_int8_convrot.safetensors",
    "base_int8": "moss_image_base_int8_convrot.safetensors",
    "sft_bf16": "moss_image_sft_bf16.safetensors",
    "base_bf16": "moss_image_base_bf16.safetensors",
}
TE_MAP = {
    "int8_convrot": "qwen3.5_9b_int8_convrot.safetensors",
    "w4a8_gptq": "qwen3.5_9b_w4a8_gptq.safetensors",
    "bf16": "qwen3.5_9b_bf16.safetensors",
}
VAE_NAME = os.environ.get("ANILAB_VAE", "flux2-vae.safetensors")

DEFAULT_PROMPT = (
    "Cinematic anime illustration of an adult swordswoman in profile looking right on a rainy Tokyo street at night. "
    "She has silver hair dampened by rain, cool blue eyes, small silver earrings, and wears a dark tailored black coat "
    "with raindrops catching on the collar. A warm round amber street lamp glows behind her, casting a soft rim light "
    "along her hair and coat shoulder. Cool blue shadows fill the wet alley, while puddles on the asphalt mirror amber "
    "and cyan city lights. Upper-body framing, focused quiet expression, crisp linework and atmospheric depth."
)
DEFAULT_NEGATIVE = "worst quality, bad anatomy, watermark, jpeg artifact"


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


def find_output_images(history: dict, preferred_node: str = "18") -> list[dict]:
    outputs = history.get("outputs", {})
    if preferred_node in outputs and outputs[preferred_node].get("images"):
        return outputs[preferred_node]["images"]
    for node_out in outputs.values():
        if isinstance(node_out, dict) and node_out.get("images"):
            return node_out["images"]
    return []


def load_jobs() -> list[dict]:
    job_file = os.environ.get("ANILAB_JOB_FILE", "").strip()
    if job_file:
        data = json.loads(Path(job_file).read_text(encoding="utf-8"))
        return data if isinstance(data, list) else [data]

    width = int(os.environ.get("ANILAB_WIDTH", "768"))
    height = int(os.environ.get("ANILAB_HEIGHT", "1024"))
    if width % 16 != 0 or height % 16 != 0:
        raise ValueError(f"width/height must be multiples of 16 (got {width}x{height})")

    return [
        {
            "id": os.environ.get("ANILAB_JOB_ID", "moss_rain_default"),
            "prompt": os.environ.get("ANILAB_PROMPT", DEFAULT_PROMPT).strip(),
            "negative_prompt": os.environ.get("ANILAB_NEGATIVE", DEFAULT_NEGATIVE).strip(),
            "width": width,
            "height": height,
            "steps": int(os.environ.get("ANILAB_STEPS", "30")),
            "cfg": float(os.environ.get("ANILAB_CFG", "3.0")),
            "seed": int(os.environ.get("ANILAB_SEED", "142857")),
            "sampler_name": os.environ.get("ANILAB_SAMPLER", "euler"),
            "scheduler": os.environ.get("ANILAB_SCHEDULER", "sgm_uniform"),
            "slg_layers": os.environ.get("ANILAB_SLG", "22").strip(),
            "input_image": os.environ.get("ANILAB_INPUT_IMAGE", "").strip(),
            "denoise": float(os.environ.get("ANILAB_DENOISE", "0.45")),
            "loras": [],
        }
    ]


def build_moss_graph(job: dict, dit_name: str, clip_name: str, vae_name: str) -> dict:
    input_image = str(job.get("input_image") or "").strip()
    denoise = float(job.get("denoise", 0.45 if input_image else 1.0))

    graph = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": dit_name, "weight_dtype": "default"},
        },
        "20": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": clip_name, "type": "moss_image", "device": "default"},
        },
        "21": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": vae_name},
        },
        "4": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": job["prompt"], "clip": ["20", 0]},
        },
        "5": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": job.get("negative_prompt", ""), "clip": ["20", 0]},
        },
    }

    if input_image:
        graph["7"] = {
            "class_type": "LoadImage",
            "inputs": {"image": Path(input_image).name},
        }
        graph["8"] = {
            "class_type": "VAEEncode",
            "inputs": {"pixels": ["7", 0], "vae": ["21", 0]},
        }
        latent_ref = ["8", 0]
    else:
        graph["6"] = {
            "class_type": "EmptyFlux2LatentImage",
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

    slg_layers = str(job.get("slg_layers", "22")).strip()
    if slg_layers:
        graph["13"] = {
            "class_type": "SkipLayerGuidanceDiTSimple",
            "inputs": {
                "model": model_ref,
                "double_layers": "",
                "single_layers": slg_layers,
                "start_percent": 0.0,
                "end_percent": 1.0,
            },
        }
        model_ref = ["13", 0]

    graph["16"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": model_ref,
            "positive": ["4", 0],
            "negative": ["5", 0],
            "latent_image": latent_ref,
            "seed": int(job["seed"]),
            "steps": int(job.get("steps", 30)),
            "cfg": float(job.get("cfg", 3.0)),
            "sampler_name": job.get("sampler_name", "euler"),
            "scheduler": job.get("scheduler", "sgm_uniform"),
            "denoise": denoise,
        },
    }
    graph["17"] = {
        "class_type": "VAEDecode",
        "inputs": {"samples": ["16", 0], "vae": ["21", 0]},
    }
    graph["18"] = {
        "class_type": "SaveImage",
        "inputs": {
            "filename_prefix": f"anilab_moss_{job['id']}_{job['seed']}",
            "images": ["17", 0],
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
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "huggingface_hub", "Pillow"])


def main() -> None:
    variant = os.environ.get("ANILAB_VARIANT", "sft_int8").strip()
    dit_name = DIT_MAP[variant]
    vae_name = VAE_NAME
    jobs = load_jobs()

    print("=== [1/5] GPU Check ===", flush=True)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA not available")
    props = torch.cuda.get_device_properties(0)
    vram_gib = props.total_memory / 1024**3
    native_bf16 = torch.cuda.is_bf16_supported(including_emulation=False)
    print(f"GPU: {props.name} | VRAM: {vram_gib:.1f} GiB | Native BF16: {native_bf16}", flush=True)

    is_low_vram_gpu = (vram_gib < 18.0) or (not native_bf16)
    lowvram_env = os.environ.get("ANILAB_LOWVRAM", "auto").strip().lower()
    use_lowvram = is_low_vram_gpu if lowvram_env == "auto" else lowvram_env in ("1", "true", "yes")

    te_default = "w4a8_gptq" if is_low_vram_gpu else "int8_convrot"
    te_variant = os.environ.get("ANILAB_TE", te_default).strip()
    clip_name = TE_MAP[te_variant]

    if not native_bf16:
        print(
            f"[T4-COMPAT] Non-native BF16 GPU detected; using TE={te_variant} + lowvram={use_lowvram}.",
            flush=True,
        )
    else:
        print(f"Selected TE={te_variant} | lowvram={use_lowvram}", flush=True)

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

    print("=== [4/5] Download Comfy-Org/MOSS-Image Base Weights ===", flush=True)
    base_files = [
        (f"diffusion_models/{dit_name}", COMFY / "models" / "diffusion_models" / dit_name),
        (f"text_encoders/{clip_name}", COMFY / "models" / "text_encoders" / clip_name),
        (f"vae/{vae_name}", COMFY / "models" / "vae" / vae_name),
    ]
    for remote_path, local_path in base_files:
        local_path.parent.mkdir(parents=True, exist_ok=True)
        if local_path.exists() and local_path.stat().st_size > 10_000_000:
            print(f"  [SKIP] {local_path.name} ({local_path.stat().st_size / 1024**3:.2f} GiB)", flush=True)
            continue
        print(f"  [DL] {remote_path} (rev {BASE_REV[:8]}) ...", flush=True)
        cached = hf_hub_download(repo_id=BASE_REPO, revision=BASE_REV, filename=remote_path)
        if local_path.is_symlink() or local_path.exists():
            local_path.unlink()
        local_path.symlink_to(cached)
        ok, msg = verify_safetensors(local_path)
        if not ok:
            raise RuntimeError(f"Invalid base weight {local_path.name}: {msg}")
        print(f"  [OK] {local_path.name} ({msg})", flush=True)

    print("=== [5/5] Start Headless ComfyUI & Run Jobs ===", flush=True)
    if not server_ready():
        log_path = Path("/content/comfyui.log")
        log_f = open(log_path, "ab")
        comfy_cmd = [sys.executable, "main.py", "--listen", "127.0.0.1", "--port", "8188", "--disable-auto-launch"]
        if use_lowvram:
            comfy_cmd.append("--lowvram")
        proc = subprocess.Popen(
            comfy_cmd,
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
    input_dir = COMFY / "input"
    input_dir.mkdir(parents=True, exist_ok=True)
    summary = []
    for idx, job in enumerate(jobs, 1):
        t0 = time.monotonic()
        input_image = str(job.get("input_image") or "").strip()
        if input_image:
            src_input = Path(input_image)
            if not src_input.exists():
                alt = input_dir / src_input.name
                if not alt.exists():
                    raise FileNotFoundError(f"input_image not found: {src_input}")
                src_input = alt
            dest_input = input_dir / src_input.name
            if src_input.resolve() != dest_input.resolve():
                shutil.copy2(src_input, dest_input)
            print(f"\n[{idx}/{len(jobs)}] Running img2img {job['id']} (denoise={job.get('denoise', 0.45)}, src={src_input.name})...", flush=True)
        else:
            print(f"\n[{idx}/{len(jobs)}] Running {job['id']} ({job['width']}x{job['height']})...", flush=True)
        graph = build_moss_graph(job, dit_name, clip_name, vae_name)
        resp = api_post("/prompt", {"prompt": graph, "client_id": str(uuid.uuid4())})
        prompt_id = resp["prompt_id"]
        print(f"  prompt_id={prompt_id}", flush=True)

        history = None
        while True:
            data = api_get(f"/history/{prompt_id}")
            if prompt_id in data:
                history = data[prompt_id]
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
            model="moss",
            job_id=job["id"],
            backend="comfyui-headless-cli",
            repo=BASE_REPO,
            revision=BASE_REV,
            prompt=job["prompt"],
            negative_prompt=job.get("negative_prompt", ""),
            seed=job["seed"],
            width=img.width,
            height=img.height,
            steps=job.get("steps", 30),
            cfg=job.get("cfg", 3.0),
            sampler=job.get("sampler_name", "euler"),
            scheduler=job.get("scheduler", "sgm_uniform"),
            slg_layers=job.get("slg_layers", "22"),
            input_image=Path(input_image).name if input_image else "",
            denoise=float(job.get("denoise", 0.45 if input_image else 1.0)),
            loras=job.get("loras", []),
            weights={"diffusion_models": dit_name, "text_encoders": clip_name, "vae": vae_name},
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
