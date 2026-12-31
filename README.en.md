<p align="center">
  <img src="assets/showcase/hero-banner.jpg" alt="VibeImage / AniLab — Multi-engine anime studio by CLI" width="100%">
</p>

# VibeImage / AniLab

[中文](README.md) | English

## Introduction

**VibeImage / AniLab** is a headless anime illustration and poster workbench built around **3D frustum pre-viz → MOSS-Image Stage 1 draft → Krea 2 / Anima Stage 2 style-wash → Qwen-Image-2.1 surgical retouching**.

It ships a unified zero-build frontend at [`web/index.html`](web/index.html) (combining 3D frustum posing, 2D BBox layout, prompt confirmation lock, and A/B gallery review), cross-cloud CLI runners (ModelScope + Colab T4), and workspace Agent skills (`anilab-director`, `prompt-craft`, `qwen-surgical-edit`).

<p align="center">
  <img src="assets/showcase/engine-strip.jpg" alt="Anima Miyabi key visual, Krea 2 Pulse Attractor, and MOSS Cunning Hares bilingual poster" width="100%">
</p>

> Representative outputs across the three core engines (left to right): **Anima** high-contrast character key visual (Miyabi), **Krea 2 Turbo 6-LoRA** avant-garde lighting (`01 PULSE ATTRACTOR`), and **MOSS-Image SFT 5-LoRA** multi-character bilingual poster (New Eridu · Cunning Hares).

## Workflow

```text
3D Frustum Pre-Viz (frustum_3d_moss.html / frustum_preview.py)
        │
        ▼
[Gate 1 · Mandatory Stop] 2D BBox Layout + Full Prompt Review (web/index.html, dual-check lock)
        │
        ▼
Stage 1 · ModelScope MOSS-Image-Base Draft (0 Colab CU, ~20s–2m)
        │
        ▼
[Gate 2 · Mandatory Stop] 200%–300% All-Hands Audit, Pick Draft & Stage 2 Recipe
        │
        ▼
Stage 2 · Colab T4 img2img Style-Wash
   ├── Krea 2 6-LoRA img2img (hand-safe sweet spot: denoise=0.25)
   └── Anima Aesthetic img2img (no large LoRA upload, ~2m)
        │
        ▼
Stage 3 · ModelScope Qwen-Image-2.1-Turbo Surgical Fix (0 CU)
   └── Small/distant hands (<120px): 3× zoomed patch crop + Gaussian-feathered composite
```

## Usage

### 1. Open the Unified Web Studio (Zero-Build)

Double-click [`web/index.html`](web/index.html) directly, or serve it locally:

```bash
python3 -m http.server -d web 8080
```

- **`000 / 3D Frustum`**: Pose the 3D mannequin, tune lens focal length/pitch/sunlight, export PNG + JSON.
- **`001 / 2D Layout`**: Overlay the 3D preview and snap `text` / `character` / `object` boxes to the 16px grid.
- **`002 / Prompt Review`**: Inspect global & per-box prompts, 4000-char limit, and `prompt-craft v11.0` checks; unlock export after checking both boxes.
- **`003 / Review & Gallery`**: A/B curtain compare, 200% loupe, `V1–V6` checklist, Stage 2 LoRA/denoise selector (default `0.25` hand-safe), and Stage 3 Qwen patch-fix templates.

### 2. CLI Generation & Editing

```bash
# Stage 1: ModelScope free draft (requires MODELSCOPE_API_TOKEN)
python3 scripts/run_modelscope_api.py \
  --model openmoss/MOSS-Image-Base \
  --prompt-file prompt.txt \
  --size 1024x1536 \
  --seed 884921 \
  --id moss_stage1

# Stage 2A: Colab T4 — Krea 2 6-LoRA img2img (hand-safe default denoise=0.25)
bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-krea2 --retries 5 --interval 30
colab exec -s anilab-krea2 --timeout 900 --env ANILAB_JOB_FILE=/content/krea2_job.json -f scripts/run_krea2_6lora.py
bash scripts/colab_gpu_grabber.sh -s anilab-krea2 --stop

# Stage 2B: Colab T4 — Anima Aesthetic img2img
bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-anima --retries 5 --interval 30
colab exec -s anilab-anima --timeout 600 --env ANILAB_PROFILE=aesthetic --env ANILAB_JOB_FILE=/content/anima_job.json -f scripts/run_anima.py
bash scripts/colab_gpu_grabber.sh -s anilab-anima --stop

# Stage 3: ModelScope Qwen-Image-2.1-Turbo surgical edit (0 CU)
python3 scripts/run_modelscope_api.py \
  --model Qwen/Qwen-Image-2.1-Turbo \
  --image-url "https://..." \
  --prompt "Fix hand to exactly 5 clean fingers..." \
  --size 1024x1536 \
  --id qwen_fix

# Repository integrity check
uv run tests/verify.py
```

## Acknowledgements

- [ComfyUI](https://github.com/Comfy-Org/ComfyUI) & [workflow_templates](https://github.com/Comfy-Org/workflow_templates) — node-based inference runtime
- [google-colab-cli](https://github.com/googlecolab/google-colab-cli) — headless Google Colab CLI
- [Luxvanyu/prompt-craft](https://github.com/Luxvanyu/prompt-craft) — `v11.0` prompt gates, 3D Frustum pre-viz, and `V1–V6` audit framework
- [SuzumiyaAkizuki/ComfyUI-NewBie-LLM-Formatter](https://github.com/SuzumiyaAkizuki/ComfyUI-NewBie-LLM-Formatter) — MOSS prompt & layout compilation support
- [circlestone-labs/Anima](https://huggingface.co/circlestone-labs/Anima), [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image), [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2), [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1), [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3)
- Community LoRA authors on Civitai (exact IDs and versions listed in [`data/lora/`](data/lora/))
- Bilibili Krea 2 / MOSS anime workflow tutorial creators
