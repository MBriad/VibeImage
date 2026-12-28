<p align="center">
  <img src="assets/showcase/hero-banner.jpg" alt="VibeImage / AniLab — Multi-engine anime studio by CLI" width="100%">
</p>

# VibeImage / AniLab

[中文](README.md) | English

A headless batch-generation and second-pass editing workspace for **Anima**, **Krea 2**, **MOSS-Image**, **Qwen-Image-2.1**, and **LoRA** stacks. Source code, configs, notebooks, and Agent skills live in this repository; full-resolution PNGs, metadata JSONs, model weights, LoRAs, banner layout tools, and PDF field guides live in Google Drive under `AniLab/`.

## More Verified Outputs

<p align="center">
  <img src="assets/showcase/engine-strip.jpg" alt="Stylized Action Miyabi, Krea 2 Pulse Attractor, and ZZZ Cunning Hares MOSS Poster" width="100%">
</p>

## Repository Structure

```text
VibeImage/
├── AGENTS.md                           # Collaboration & release rules (defaults to anilab-director)
├── README.md                           # Chinese README
├── README.en.md                        # English README
├── assets/
│   └── showcase/                       # Composed README showcase banners (full PNGs live in Drive)
├── .agents/
│   └── skills/                         # Workspace skills (anilab-director, prompt-craft, anime-video-pipeline, character-reference-sheets, h3-prompt-writing)
├── notebooks/                          # Core Colab / ComfyUI notebooks (synced 1:1 with Drive AniLab/Notebooks)
│   ├── anima.ipynb                     # Anima Base + LoRA
│   ├── moss.ipynb                      # MOSS-Image headless batch runner
│   ├── krea2.ipynb                     # Krea 2 Turbo 6-LoRA dual-recipe test
│   └── h3_video.ipynb                  # MiniMax H3 video workflow
├── scripts/                            # ModelScope API, GPU grabber, SSH tunnel & headless CLI runners
│   ├── run_modelscope_api.py           # Primary ModelScope API-Inference CLI (T2I, Edit, up to 6 public LoRAs, 0 CU)
│   ├── colab_gpu_grabber.sh            # Colab T4 allocator & 0.00/hr safe stopper
│   ├── colab_ssh_tunnel.sh             # Official Colab SSH port-forward tunnel
│   ├── run_krea2_6lora.py              # Krea 2 Turbo 6-LoRA dual-recipe headless runner
│   ├── run_moss.py                     # MOSS-Image SFT headless runner (auto T4 w4a8 + --lowvram, private Civitai LoRAs)
│   ├── run_qwen_edit.py                # Qwen-Image-2.1-Turbo native headless editor (T4 ~3m / 0.07 CU, up to 10 refs)
│   ├── run_anima.py                    # Anima (base/aesthetic/turbo) headless runner
│   ├── Colab-Tunnel.cmd
│   └── make_krea2_moss_guide.py
├── src/
│   └── anima_core.py                   # Anima Hybrid prompt compiler & ComfyUI graph builder
├── data/                               # Artist presets & LoRA manifests
│   ├── anima_artists.json
│   └── lora/
│       ├── krea2/
│       └── moss/
├── web/
│   └── index.html                      # AniLab Compare: zero-dependency offline comparison gallery
└── tests/
    └── verify.py                       # Repo structure, script, notebook & manifest checks
```

## Asset Layout (Google Drive: `AniLab/`)

- `Finals/` — curated final illustrations and posters
- `Generations/` — run outputs, generation JSONs, and `workflow_api.json`
- `Notebooks/` — Colab notebook copies synced 1:1 with `notebooks/`
- `Queue/` — pending job queue
- `Docs/` — exported PDF / HTML field guides
- `Tools/` — README banner layout tool (`make_readme_banner.py`)

## Quick Start

Default pipeline: **ModelScope Draft → Colab T4 Private LoRA `img2img` Style-Wash** (Stage 1: `API-Inference` ~30s / 0 CU for fast composition/text drafts & Qwen edits; Stage 2: feed the winning draft into `run_moss.py` on **Colab `T4`** with `denoise 0.4–0.5` to apply private/Civitai LoRAs from Drive, ~5 min / `0.20 CU`).

```bash
# Stage 1) ModelScope API-Inference free draft & edit (0 CU, requires MODELSCOPE_API_TOKEN)
python3 scripts/run_modelscope_api.py --model openmoss/MOSS-Image-SFT --prompt-file prompt.txt --size 1152x1536 --seed 408612 --id ms_moss_demo
# With public ModelScope-hosted LoRAs (up to 6)
python3 scripts/run_modelscope_api.py --model openmoss/MOSS-Image-SFT --prompt-file prompt.txt --size 1152x1536 --loras '{"violetzzzz/MOSS-SFT-void_0": 0.8}' --id ms_moss_lora
# Qwen-Image-2.1-Turbo surgical edit (always pass --size to keep original aspect ratio)
python3 scripts/run_modelscope_api.py --model Qwen/Qwen-Image-2.1-Turbo --image-url "https://..." --prompt "Fix title text..." --size 1152x1536 --id ms_qwen_edit

# Stage 2) Colab T4 — MOSS-Image SFT + private/Civitai LoRAs (txt2img or img2img style-wash)
#   Tip: set input_image and denoise (0.4–0.5) in the job JSON to run style-wash mode
bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-moss --retries 5 --interval 30
colab exec -s anilab-moss --timeout 900 --env ANILAB_JOB_FILE=/content/moss_job.json -f scripts/run_moss.py
bash scripts/colab_gpu_grabber.sh -s anilab-moss --stop

# 2) Colab T4 — Qwen-Image-2.1-Turbo surgical second-pass edit (~3 min / 0.07 CU)
bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-qwen --retries 5 --interval 30
colab exec -s anilab-qwen --timeout 900 --env ANILAB_JOB_FILE=/content/qwen_edit_job.json -f scripts/run_qwen_edit.py
bash scripts/colab_gpu_grabber.sh -s anilab-qwen --stop

# 3) Colab T4 — Anima (defaults to base profile)
bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-anima --retries 5 --interval 30
colab exec -s anilab-anima --timeout 600 --env ANILAB_PROFILE=base -f scripts/run_anima.py
bash scripts/colab_gpu_grabber.sh -s anilab-anima --stop

# 4) Open the offline comparison gallery (drop or pick your Generations/ folder)
python3 -m http.server -d web 8080

# 5) Run repository integrity checks
uv run tests/verify.py
```

## Acknowledgements

This project is built on the following open-source tools, models, and community tutorials:

### Open-Source Projects & Tooling
- [ComfyUI](https://github.com/Comfy-Org/ComfyUI) & [workflow_templates](https://github.com/Comfy-Org/workflow_templates) — node-based inference runtime and native workflow templates
- [google-colab-cli](https://github.com/googlecolab/google-colab-cli) — official headless Google Colab CLI
- [SuzumiyaAkizuki/ComfyUI-NewBie-LLM-Formatter](https://github.com/SuzumiyaAkizuki/ComfyUI-NewBie-LLM-Formatter) — `moss_prompt.py` compiler and MOSS Layout node support
- [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) — `RealESRGAN_x4plus_anime_6B` anime upscaler

### Bilibili Creator Tutorials & Prompt Engineering
- [Luxvanyu/prompt-craft](https://github.com/Luxvanyu/prompt-craft) (`v11.0` Director-First, synced under `.agents/skills/prompt-craft/`) — `lint.py` / `deliver_prompt.py` / `batch_deliver.py` / `frustum_preview.py` gates, `P1–P8` pre-delivery checks, `V1–V6` one-vote-veto image review sheet, A/B/C/D root-cause triage, `health_check.py` regression suite, and the Bilibili MOSS 5-LoRA stack reference
- **Bilibili Krea 2 Anime Workflow Breakdown** — source of the `01 PULSE ATTRACTOR` & `07 CRYSTALLINE UNFOLDING` dual-recipe structure and 6-LoRA stacking weights (see [`data/lora/krea2/`](data/lora/krea2/))

### Open-Weight Models & Community LoRAs
- [circlestone-labs/Anima](https://huggingface.co/circlestone-labs/Anima) (`base v1.0` / `aesthetic v1.1` / `turbo v1.2b`)
- [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image) (`OpenMOSS-Team/MOSS-Image-SFT`)
- [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) (`Qwen/Qwen-Image-2.1-Turbo` native editing & multi-ref)
- [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2) (`Krea 2 Turbo`)
- [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3) (`notebooks/h3_video.ipynb`)
- Community LoRA authors on Civitai (exact model & version IDs listed in [`data/lora/moss/moss_loras_manifest.json`](data/lora/moss/moss_loras_manifest.json) and [`data/lora/krea2/krea2_loras_manifest.json`](data/lora/krea2/krea2_loras_manifest.json))

> Model weights and upstream code remain under their respective licenses (for example, Anima has specific use restrictions; always check the model card).
