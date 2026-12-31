"""Standalone headless ComfyUI runner for Krea 2 Turbo (txt2img or img2img).

Executed on a Colab GPU VM via:
    colab exec -s anilab-krea2 --timeout 900 --env ANILAB_JOB_FILE=/content/krea2_job.json -f scripts/run_krea2_6lora.py

Optional environment overrides:
    ANILAB_JOB_FILE   JSON file containing a job dict or list of job dicts
    ANILAB_LOWVRAM    auto | true | false (default: auto; enables --lowvram on T4)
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

DIT_NAME = "krea2_turbo_int8_convrot.safetensors"
CLIP_NAME = "qwen3vl_4b_int8_convrot.safetensors"
VAE_NAME = "qwen_image_vae.safetensors"
BASE_REPO = "Comfy-Org/Krea-2"
COMFY = Path("/content/ComfyUI")
OUT_ROOT = Path("/content/krea2_out")
HOST = "http://127.0.0.1:8188"

EXPECTED_LORAS = [   '01_krea2_si_wooupp_2500.safetensors',
    '02_krea2_z3zz4_k2_4_st5000.safetensors',
    '03_krea2_KREA_MIDJ_1.safetensors',
    '04_krea2_wlop_st4000.safetensors',
    '05_krea2_light_slider_loraholic.safetensors',
    '06_krea2_Rella_st8000.safetensors']

TASKS = [   {   'id': '01_pulse_attractor',
        'title_cn': '星轨流形',
        'title_en': 'PULSE ATTRACTOR',
        'width': 1920,
        'height': 1080,
        'seed': 834391140638803,
        'trigger': 'w10p',
        'stage1': {'sampler': 'er_sde', 'scheduler': 'simple', 'steps': 12, 'cfg': 1.0},
        'negative_mode': 'zero_out',
        'negative_prompt': '',
        'stage2': None,
        'loras': [   {   'slot': '01',
                         'file': '01_krea2_si_wooupp_2500.safetensors',
                         'video_name': 'si_(wooupp)',
                         'strength': 0.6},
                     {   'slot': '02',
                         'file': '02_krea2_z3zz4_k2_4_st5000.safetensors',
                         'video_name': 'z3zz4-k2-4 5000',
                         'strength': 0.55},
                     {   'slot': '03',
                         'file': '03_krea2_KREA_MIDJ_1.safetensors',
                         'video_name': 'KREA_MIDJ_1',
                         'strength': 0.5},
                     {   'slot': '04',
                         'file': '04_krea2_wlop_st4000.safetensors',
                         'video_name': 'wlop 4000',
                         'strength': 0.4},
                     {   'slot': '05',
                         'file': '05_krea2_light_slider_loraholic.safetensors',
                         'video_name': 'light 2000 (Civitai drop-in: Light Slider - Krea2)',
                         'strength': 0.4},
                     {   'slot': '06',
                         'file': '06_krea2_Rella_st8000.safetensors',
                         'video_name': 'Krea2Rella 8000',
                         'strength': 0.4}],
        'prompt': 'w10p, Create a wide 16:9 cinematic data-art poster featuring Hatsune Miku as the only '
                  'humanoid character. Position her slightly right of center in a waist-up three-quarter '
                  'pose, occupying roughly one third of the image. Keep a broad area of quiet midnight-black '
                  'negative space across the upper-left and far-left regions. Her face is fully visible '
                  'inside a narrow clean halo, while her long twin tails curve outward and merge visually '
                  'with the surrounding flow field. Build the main composition as a radial energy network '
                  'inspired by an artistic Sankey diagram, orbital mechanics, particle-flow visualization, '
                  "and audiovisual motion graphics. Establish an invisible attractor near the character's "
                  'upper torso. Let several broad translucent streams enter from the left and lower-left '
                  'edges, curve around the head without touching the face, converge near the shoulders and '
                  'hands, then divide into finer branches that expand toward the right edge. Use deep black '
                  'and midnight navy as the dominant field. Render the principal streams in electric cyan, '
                  'luminous azure, ultraviolet violet, and white-hot highlights, with restrained magenta and '
                  'tiny lime-yellow node accents. Each stream has a soft transparent interior, a sharper '
                  'particle-lined edge, and visible changes in width as it divides or merges. Particles '
                  'follow smooth arcs and spiral trajectories rather than random explosions. Surround the '
                  'character with incomplete concentric rings, dotted orbital paths, circular nodes, fine '
                  'vector lines, transparent halos, and sparse calibration marks. Use large nodes only at '
                  'major visual junctions and keep smaller technical details subordinate. Allow selected '
                  'particles and contour lines to pass through the lower costume and outer hair as a '
                  'transparent data mask, while the face, eyes, hands, neck, and central silhouette remain '
                  'solid, sharp, and unobstructed. Use controlled additive glow, directional particle '
                  'trails, subtle atmospheric blue haze, and precise rim light. The brightest convergence '
                  'occurs near the character; the outer edges gradually become darker, thinner, and quieter. '
                  'Maintain a clear hierarchy: face first, major flow bands second, circular nodes third, '
                  'micro-details last. Keep the design completely free of readable text. Use abstract lines, '
                  'blank bars, dots, rings, and geometric panels instead of letters or interface labels. '
                  'Present one anatomically coherent character with a clean face, naturally connected limbs, '
                  'and five distinct fingers on each visible hand. Keep energy channels separated from '
                  'facial features and prevent particles from turning into extra eyes, hands, limbs, or '
                  'figures. Retain deep clean blacks, controlled neon saturation, sharp principal contours, '
                  'and smooth transparency. Exclude random smoke, uncontrolled lens flare, chaotic '
                  'explosions, muddy gradients, duplicate characters, pseudo-text, logos, signatures, '
                  'watermarks, and indiscriminate detail covering the entire frame. Premium futuristic game '
                  'key visual, poetic computational flow, dark electronic atmosphere, elegant scientific '
                  'abstraction, immersive audiovisual energy.'},
    {   'id': '07_crystalline_unfolding',
        'title_cn': '晶羽解构舞台',
        'title_en': 'CRYSTALLINE UNFOLDING',
        'width': 1920,
        'height': 1088,
        'seed': 979658581156559,
        'trigger': 'w10p',
        'stage1': {'sampler': 'er_sde', 'scheduler': 'simple', 'steps': 12, 'cfg': 1.0},
        'negative_mode': 'explicit',
        'negative_prompt': '3d render, cgi, blender, unreal engine, photorealistic, plastic skin, doll, '
                           'cosplay, watermark, text, logo, signature, blurry, worst quality, bad anatomy',
        'stage2': {   'scale': 1.2,
                      'target_width': 2304,
                      'target_height': 1304,
                      'upscale_method': 'bislerp',
                      'crop': 'disabled',
                      'sampler': 'euler',
                      'scheduler': 'simple',
                      'steps': 8,
                      'cfg': 1.0,
                      'denoise': 0.4},
        'loras': [   {   'slot': '01',
                         'file': '01_krea2_si_wooupp_2500.safetensors',
                         'video_name': 'si_(wooupp)',
                         'strength': 0.6},
                     {   'slot': '02',
                         'file': '02_krea2_z3zz4_k2_4_st5000.safetensors',
                         'video_name': 'z3zz4-k2-4 5000',
                         'strength': 0.8},
                     {   'slot': '03',
                         'file': '03_krea2_KREA_MIDJ_1.safetensors',
                         'video_name': 'KREA_MIDJ_1',
                         'strength': 0.5},
                     {   'slot': '04',
                         'file': '04_krea2_wlop_st4000.safetensors',
                         'video_name': 'wlop 4000',
                         'strength': 0.4},
                     {   'slot': '05',
                         'file': '05_krea2_light_slider_loraholic.safetensors',
                         'video_name': 'light 2000 (Civitai drop-in: Light Slider - Krea2)',
                         'strength': 0.4},
                     {   'slot': '06',
                         'file': '06_krea2_Rella_st8000.safetensors',
                         'video_name': 'Krea2Rella 8000',
                         'strength': 0.4}],
        'prompt': 'w10p, Create a wide 16:9 avant-garde anime fashion key visual featuring one young adult '
                  'woman as the only character. Present her as an elegant futuristic muse moving through an '
                  'abstract architectural stage filled with detached crystalline feather structures, '
                  'fractured glass planes and directional graphic energy. She has waist-length, perfectly '
                  'straight silky white hair falling in long clean sections, luminous golden eyes, a slender '
                  'graceful body, a flat chest and a light, airy but completely opaque white spaghetti-strap '
                  'dress with a modest neckline. Place exactly one small black double-bar hair clip, made '
                  'from two short parallel horizontal bars resembling an equals sign, on her left temple. '
                  'Preserve this character design without converting her into another established character '
                  'or changing her clothing. Position her slightly right of center in a full-body '
                  'side-profile walking pose. Her body faces toward the right while her head turns subtly '
                  'back toward the viewer, keeping one golden eye and the black double-bar hair clip clearly '
                  'visible. Let one arm rest naturally near the waist and the other extend slightly behind '
                  'her to reinforce the direction of movement. Her posture should be poised, weightless and '
                  'fashion-editorial rather than combative. Keep the simple white dress visible as the '
                  'central clothing layer. Around it, construct a separate system of translucent crystalline '
                  'feather panels, sharp blue-black facets, narrow metallic fins and fragmented glass '
                  'ribbons. These structures may radiate from behind the waist, shoulders and lower body, '
                  'but they must remain detached accessories and environmental forms rather than literal '
                  'biological wings. Create the impression that the surrounding structure is unfolding as '
                  'she walks. Large angular feather panels should fan diagonally from the lower center '
                  'toward the right edge. Smaller fragments break into thin strips, transparent pixels and '
                  'pointed glass slivers. Several long cobalt and black motion trails extend behind her '
                  'toward the left, establishing a strong directional flow. Her white hair should stream '
                  'backward in several long, straight ribbon-like sections. Every section must remain sleek '
                  'and predominantly straight, with no curls, waves, twin tails or ponytails. Use graphite '
                  'shadows, cobalt edge light and small cyan reflections to separate the white hair from the '
                  'pale background. Build a bright abstract architectural environment from pearl-white '
                  'planes, cool gray spatial frames, distant vertical structures and fractured translucent '
                  'screens. Avoid a recognizable city or interior. Let the center remain relatively clear '
                  'while the greatest visual density gathers around the lower dress, the trailing '
                  'crystalline structure and the far-right edge. Use a restrained palette of pearl white, '
                  'silver gray, deep cobalt, electric blue, graphite black and tiny cyan highlights. Add '
                  'only a few muted crimson accents near the distant fragments for visual tension. Do not '
                  'use a full rainbow palette. Illuminate the woman with strong diffused white light from '
                  'the upper left, a cool cobalt rim along the rear silhouette and controlled glass '
                  'reflections from below. Keep the face softly illuminated and anatomically clean. Add '
                  'small sparkling highlights only to selected crystal edges rather than filling the image '
                  'with glitter. Combine refined anime illustration, futuristic haute couture, crystalline '
                  'sculpture, mechanical origami, fragmented graphic design and premium game-promotion '
                  'artwork. The final image should feel fast, elegant, expensive and architecturally '
                  'precise, with the woman remaining the unmistakable emotional center. Do not add another '
                  'character. Do not include readable text, logos, signatures or watermarks. Do not turn the '
                  'detached structures into actual animal wings attached to her body. Do not change the '
                  'golden eyes, straight white hair, left-side black double-bar clip, flat chest or white '
                  'spaghetti-strap dress. Avoid colored hair, blue eyes, twin tails, curls, excessive armor, '
                  'transparent clothing, cleavage and oversized breasts.'}]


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
    return TASKS


def build_krea2_graph(job: dict, dit_name: str, clip_name: str, vae_name: str) -> dict:
    input_image = str(job.get("input_image") or "").strip()
    s1 = job["stage1"]
    denoise = float(job.get("denoise", s1.get("denoise", 0.45 if input_image else 1.0)))

    graph = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": dit_name, "weight_dtype": "default"},
        },
        "20": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": clip_name, "type": "krea2", "device": "default"},
        },
        "21": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": vae_name},
        },
        "4": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": job["prompt"], "clip": ["20", 0]},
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

    if job.get("negative_mode", "zero_out") == "zero_out":
        graph["5"] = {
            "class_type": "ConditioningZeroOut",
            "inputs": {"conditioning": ["4", 0]},
        }
    else:
        graph["5"] = {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": job.get("negative_prompt", ""), "clip": ["20", 0]},
        }

    graph["16"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": model_ref,
            "positive": ["4", 0],
            "negative": ["5", 0],
            "latent_image": latent_ref,
            "seed": int(job["seed"]),
            "steps": int(s1["steps"]),
            "cfg": float(s1["cfg"]),
            "sampler_name": s1["sampler"],
            "scheduler": s1["scheduler"],
            "denoise": denoise,
        },
    }

    decode_src = ["16", 0]
    if job.get("stage2"):
        s2 = job["stage2"]
        graph["26"] = {
            "class_type": "LatentUpscale",
            "inputs": {
                "samples": ["16", 0],
                "upscale_method": s2.get("upscale_method", "bislerp"),
                "width": int(s2["target_width"]),
                "height": int(s2["target_height"]),
                "crop": s2.get("crop", "disabled"),
            },
        }
        graph["27"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": model_ref,
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["26", 0],
                "seed": int(job["seed"]),
                "steps": int(s2["steps"]),
                "cfg": float(s2["cfg"]),
                "sampler_name": s2["sampler"],
                "scheduler": s2["scheduler"],
                "denoise": float(s2["denoise"]),
            },
        }
        decode_src = ["27", 0]

    graph["17"] = {
        "class_type": "VAEDecode",
        "inputs": {"samples": decode_src, "vae": ["21", 0]},
    }
    graph["18"] = {
        "class_type": "SaveImage",
        "inputs": {
            "filename_prefix": f"anilab_krea2_{job['id']}_{job['seed']}",
            "images": ["17", 0],
        },
    }
    return graph


def main() -> None:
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
    if not native_bf16:
        print(f"[T4-COMPAT] Non-native BF16 GPU detected; running with --lowvram={use_lowvram}.", flush=True)

    print("=== [2/5] Install / Check ComfyUI ===", flush=True)
    if not (COMFY / "main.py").exists():
        tmp_comfy = Path("/content/ComfyUI_clone")
        if tmp_comfy.exists():
            shutil.rmtree(tmp_comfy)
        subprocess.check_call([
            "git", "clone", "--depth", "1",
            "https://github.com/comfyanonymous/ComfyUI.git",
            str(tmp_comfy),
        ])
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

    print("=== [3/5] Verify Referenced LoRAs ===", flush=True)
    lora_dir = COMFY / "models" / "loras"
    lora_dir.mkdir(parents=True, exist_ok=True)
    seen_loras = set()
    for job in jobs:
        for lora in job.get("loras", []):
            fname = lora["file"]
            if fname in seen_loras:
                continue
            seen_loras.add(fname)
            p = lora_dir / fname
            ok, msg = verify_safetensors(p)
            print(f"  LoRA {fname}: ok={ok} ({msg})", flush=True)
            if not ok:
                raise RuntimeError(f"Missing or invalid LoRA: {p} ({msg})")
    if not seen_loras:
        print("  (no LoRAs requested)", flush=True)

    print("=== [4/5] Download Comfy-Org/Krea-2 Base Weights ===", flush=True)
    base_files = [
        (f"diffusion_models/{DIT_NAME}", COMFY / "models" / "diffusion_models" / DIT_NAME),
        (f"text_encoders/{CLIP_NAME}", COMFY / "models" / "text_encoders" / CLIP_NAME),
        (f"vae/{VAE_NAME}", COMFY / "models" / "vae" / VAE_NAME),
    ]
    for remote_path, local_path in base_files:
        local_path.parent.mkdir(parents=True, exist_ok=True)
        if local_path.exists() and local_path.stat().st_size > 10_000_000:
            print(f"  [SKIP] {local_path.name} ({local_path.stat().st_size / 1024**3:.2f} GiB)", flush=True)
            continue
        print(f"  [DL] {remote_path} ...", flush=True)
        cached = hf_hub_download(repo_id=BASE_REPO, filename=remote_path)
        if local_path.is_symlink() or local_path.exists():
            local_path.unlink()
        local_path.symlink_to(cached)
        ok, msg = verify_safetensors(local_path)
        if not ok:
            raise RuntimeError(f"Invalid base weight {local_path.name}: {msg}")
        print(f"  [OK] {local_path.name} ({msg})", flush=True)

    print("=== [5/5] Start Headless ComfyUI & Run Jobs ===", flush=True)
    proc = None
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
            print(f"\n[{idx}/{len(jobs)}] Running {job['id']} ({job.get('title_cn', job['id'])})...", flush=True)
        graph = build_krea2_graph(job, DIT_NAME, CLIP_NAME, VAE_NAME)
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
            raise RuntimeError(f"No output images for {job['id']}: {json.dumps(history, ensure_ascii=False)[:1500]}")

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
            model="krea2",
            recipe_id=job["id"],
            title_cn=job.get("title_cn", job["id"]),
            title_en=job.get("title_en", job["id"]),
            backend="comfyui-headless-cli",
            repo=BASE_REPO,
            prompt=job["prompt"],
            negative_mode=job.get("negative_mode", "zero_out"),
            negative_prompt=job.get("negative_prompt", ""),
            seed=job["seed"],
            width=img.width,
            height=img.height,
            stage1_width=job["width"],
            stage1_height=job["height"],
            stage1=job["stage1"],
            stage2=job.get("stage2"),
            input_image=Path(input_image).name if input_image else "",
            denoise=float(job.get("denoise", job["stage1"].get("denoise", 0.45 if input_image else 1.0))),
            loras=job.get("loras", []),
            weights={
                "diffusion_models": DIT_NAME,
                "text_encoders": CLIP_NAME,
                "vae": VAE_NAME,
            },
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
                print("  Called POST /free between jobs", flush=True)
            except Exception as err:
                print("  POST /free failed (ignored):", err, flush=True)

    (OUT_ROOT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n=== DONE ===", flush=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
