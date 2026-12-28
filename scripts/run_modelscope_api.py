"""ModelScope API-Inference image generator with optional LoRA stack support.

Calls https://api-inference.modelscope.cn/v1/images/generations asynchronously,
polls until completion, and saves the PNG, preview JPEG, and metadata JSON
in AniLab's standard Generations/ folder format.

Security:
    Reads the API token strictly from the MODELSCOPE_API_TOKEN environment
    variable (never hardcode or commit tokens).

Verified live models (zero Colab CU):
    - openmoss/MOSS-Image-SFT      (MOSS-Image SFT, ~12s)
    - openmoss/MOSS-Image-Base     (MOSS-Image Base)
    - krea/Krea-2-Turbo            (Krea 2 Turbo)
    - Qwen/Qwen-Image-2.1-Turbo    (Qwen-Image 2.1 Turbo T2I & Edit)
    - Qwen/Qwen-Image-2.1          (Qwen-Image 2.1)
    - Tongyi-MAI/Z-Image-Turbo     (Z-Image Turbo)

Examples:
    export MODELSCOPE_API_TOKEN="ms-..."
    python3 scripts/run_modelscope_api.py \
        --model openmoss/MOSS-Image-SFT \
        --prompt-file /tmp/moss_genshin_furina_compiled.txt \
        --size 1152x1536 --seed 408612 --id ms_furina_fontaine \
        --out-dir /tmp/ms_out

    # Image editing (always pass --size to preserve aspect ratio, e.g. 1152x1536):
    python3 scripts/run_modelscope_api.py \
        --model Qwen/Qwen-Image-2.1-Turbo \
        --image-url "https://example.com/input.png" \
        --prompt "Fix the title text to FONTAINE and refine the left hand." \
        --size 1152x1536 --id ms_furina_edit --out-dir /tmp/ms_out

    # With up to 6 public ModelScope-hosted LoRAs:
    python3 scripts/run_modelscope_api.py \
        --model openmoss/MOSS-Image-SFT \
        --prompt "..." --loras '{"violetzzzz/MOSS-SFT-void_0": 0.8}'
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "https://api-inference.modelscope.cn/v1"
MAX_LORAS = 6


def _parse_loras(raw: str | None) -> dict[str, float]:
    if not raw or not raw.strip():
        return {}
    s = raw.strip()
    if Path(s).exists():
        s = Path(s).read_text(encoding="utf-8")
    data = json.loads(s)
    if not isinstance(data, dict):
        raise ValueError("--loras must be a JSON object mapping ModelScope repo IDs to float weights.")
    if len(data) > MAX_LORAS:
        raise ValueError(f"ModelScope API-Inference supports at most {MAX_LORAS} LoRAs (got {len(data)}).")
    return {str(k).strip(): float(v) for k, v in data.items() if str(k).strip()}


def _http_json(url: str, token: str, method: str = "GET", payload: dict | None = None, extra_headers: dict | None = None) -> dict:
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:600]
        raise RuntimeError(f"HTTP {e.code} from {url}: {detail}") from e


def generate(
    *,
    token: str,
    model: str,
    prompt: str,
    negative_prompt: str = "",
    size: str = "",
    seed: int | None = None,
    steps: int | None = None,
    guidance: float | None = None,
    image_urls: list[str] | None = None,
    loras: dict[str, float] | None = None,
    poll_interval: float = 2.0,
    timeout: float = 300.0,
) -> tuple[str, dict, float]:
    if len(prompt) > 4000:
        raise ValueError(
            f"Prompt is {len(prompt)} chars, exceeding ModelScope API-Inference's 4000-char limit. "
            "Trim captions or switch to MOSS-Light / compact Layout JSON."
        )
    payload: dict = {
        "model": model,
        "prompt": prompt,
    }
    if image_urls:
        payload["image_url"] = image_urls
    if negative_prompt:
        payload["negative_prompt"] = negative_prompt
    if size:
        payload["size"] = size
    if seed is not None:
        payload["seed"] = int(seed)
    if steps is not None:
        payload["steps"] = int(steps)
    if guidance is not None:
        payload["guidance"] = float(guidance)

    extra_headers = {"X-ModelScope-Async-Mode": "true"}
    if loras:
        payload["loras"] = loras
        first_id, first_w = next(iter(loras.items()))
        payload["lora"] = first_id
        payload["lora_weight"] = first_w
        extra_headers["X-ModelScope-Request-Params"] = json.dumps({"loras": loras})

    t0 = time.time()
    sub = _http_json(
        f"{BASE_URL}/images/generations",
        token=token,
        method="POST",
        payload=payload,
        extra_headers=extra_headers,
    )
    task_id = sub.get("task_id")
    if not task_id:
        raise RuntimeError(f"No task_id returned: {sub}")
    print(f"[modelscope] submitted model={model} task_id={task_id}", flush=True)

    while time.time() - t0 < timeout:
        res = _http_json(
            f"{BASE_URL}/tasks/{task_id}",
            token=token,
            method="GET",
            extra_headers={"X-ModelScope-Task-Type": "image_generation"},
        )
        status = res.get("task_status")
        if status == "SUCCEED":
            imgs = res.get("output_images") or []
            if not imgs:
                raise RuntimeError(f"Task {task_id} succeeded but returned no output_images.")
            dt = time.time() - t0
            print(f"[modelscope] SUCCEED in {dt:.2f}s | images={len(imgs)}", flush=True)
            return imgs[0], res, dt
        if status == "FAILED":
            raise RuntimeError(f"Task {task_id} FAILED: {json.dumps(res, ensure_ascii=False)[:600]}")
        time.sleep(poll_interval)

    raise TimeoutError(f"Task {task_id} timed out after {timeout:.0f}s.")


def save_outputs(img_url: str, meta: dict, out_dir: Path, seed_tag: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / f"01-seed-{seed_tag}.png"
    json_path = out_dir / f"01-seed-{seed_tag}.json"
    preview_path = out_dir / "preview.jpg"

    req = urllib.request.Request(img_url, headers={"User-Agent": "VibeImage/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        png_bytes = resp.read()
    png_path.write_bytes(png_bytes)

    try:
        from PIL import Image

        with Image.open(png_path) as im:
            meta["width"], meta["height"] = im.size
            prev = im.convert("RGB")
            prev.thumbnail((1280, 1280))
            prev.save(preview_path, quality=88)
    except Exception:
        pass

    json_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[modelscope] saved -> {png_path} ({len(png_bytes) / 1024:.1f} KB)", flush=True)
    return png_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate images via ModelScope API-Inference (supports up to 6 LoRAs).")
    parser.add_argument("--model", default="openmoss/MOSS-Image-SFT", help="ModelScope model ID")
    parser.add_argument("--prompt", default="", help="Inline prompt text")
    parser.add_argument("--prompt-file", type=Path, default=None, help="Path to UTF-8 prompt file")
    parser.add_argument("--negative-prompt", default="", help="Optional negative prompt")
    parser.add_argument("--size", default="", help="Canvas size, e.g. 1152x1536 or 1536x896")
    parser.add_argument("--seed", type=int, default=None, help="Optional integer seed")
    parser.add_argument("--steps", type=int, default=None, help="Optional inference steps")
    parser.add_argument("--guidance", type=float, default=None, help="Optional CFG / guidance scale")
    parser.add_argument("--image-url", action="append", default=[], help="Source/reference image URL for editing (repeatable)")
    parser.add_argument("--loras", default="", help="JSON object or file path of {public_modelscope_lora_id: weight} (max 6)")
    parser.add_argument("--id", dest="job_id", default="modelscope_run", help="Output subfolder name")
    parser.add_argument("--out-dir", type=Path, default=Path("/tmp/modelscope_out"), help="Root output directory")
    parser.add_argument("--timeout", type=float, default=300.0, help="Polling timeout in seconds")
    args = parser.parse_args()

    token = os.environ.get("MODELSCOPE_API_TOKEN", "").strip()
    if not token:
        print("ERROR: MODELSCOPE_API_TOKEN environment variable is not set.", file=sys.stderr)
        return 2

    prompt = args.prompt_file.read_text(encoding="utf-8").strip() if args.prompt_file else args.prompt.strip()
    if not prompt:
        print("ERROR: Provide --prompt or --prompt-file.", file=sys.stderr)
        return 2

    loras = _parse_loras(args.loras)
    img_url, task_res, elapsed = generate(
        token=token,
        model=args.model,
        prompt=prompt,
        negative_prompt=args.negative_prompt,
        size=args.size,
        seed=args.seed,
        steps=args.steps,
        guidance=args.guidance,
        image_urls=args.image_url or None,
        loras=loras,
        timeout=args.timeout,
    )

    seed_tag = str(args.seed) if args.seed is not None else "auto"
    meta = {
        "id": args.job_id,
        "engine": "modelscope-api-inference",
        "model": args.model,
        "prompt": prompt,
        "negative_prompt": args.negative_prompt,
        "size_requested": args.size,
        "seed": args.seed,
        "steps": args.steps,
        "guidance": args.guidance,
        "input_image_urls": args.image_url,
        "loras": loras,
        "seconds": round(elapsed, 2),
        "task_id": task_res.get("task_id"),
        "source_url": img_url,
    }
    save_outputs(img_url, meta, args.out_dir / args.job_id, seed_tag)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
