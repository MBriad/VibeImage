---
name: anilab-director
description: Interactive art-direction and execution workflow for AniLab / VibeImage. Use when the user asks to generate, test, or iterate on an anime illustration, poster, or character visual with Anima, MOSS, or Krea 2. Interviews the user with 3-4 concise questions, selects the right engine and LoRAs from repo manifests, confirms the plan, runs via headless Colab CLI with zero-billing teardown, archives outputs to Google Drive, and guides single-variable iteration.
---

# AniLab Director

Turn a one-line visual idea into a verified, reproducible render while keeping creative direction in the user's hands and technical parameters in the agent's hands.

## Workflow

### Step 1: Ask 3-4 concise questions before compiling
Do not dump a huge questionnaire or start allocating a GPU right away. Ask only what is still unspecified:

1. **Subject, action & mood**: Who is in frame, what are they doing, and what is the lighting/color mood?
2. **Exact text or layout?**
   - Exact typography, poster title, or strict spatial placement -> prefer **MOSS-Image SFT** (`scripts/run_moss.py`).
   - Long-form cinematic lighting, atmosphere, or avant-garde graphic flow without strict boxes -> prefer **Krea 2 Turbo** (`scripts/run_krea2_6lora.py`).
   - Fast, low-cost style/artist exploration or T4-friendly iteration -> prefer **Anima** (`scripts/run_anima.py`).
3. **Aspect ratio & visual finish**: e.g., `3:4` portrait, `16:9` widescreen key visual, `1:1` square; clean cel-shaded, painterly book-plate, avant-garde crystalline, or soft midnight anime.
4. **Reference / continuity** *(optional)*: Specific character anchor, seed to lock, or previous run to refine.

### Step 2: Propose a concrete plan and wait for confirmation
Before touching any GPU, present a short summary containing:
- **Engine & GPU priority**:
  - `Krea 2` / `MOSS` -> `--gpus "A100,L4"` (native BF16 required; never fall back to T4).
  - `Anima` -> `--gpus "T4,L4"` (runs comfortably on T4 standard RAM).
- **Selected LoRAs & weights** chosen from the repo manifests:
  - Krea 2: `data/lora/krea2/krea2_loras_manifest.json` and `data/lora/krea2/krea2_prompt_recipes.json` (include trigger word `w10p` when using `04_krea2_wlop_st4000.safetensors`).
  - MOSS: `data/lora/moss/moss_loras_manifest.json` (include `@softglow_anime` / `@painterly cine` when using slots 03 / 04).
  - Anima: `data/anima_artists.json` (compiled via `src/anima_core.py`).
- **Canvas size, steps, CFG, sampler/scheduler, negative strategy, and seed**.
- **Compiled prompt** (brief preview or key blocks).

Wait for the user to approve or tweak before allocating compute.

### Step 3: Execute headlessly via Colab CLI
Always use `scripts/colab_gpu_grabber.sh` and always stop the runtime on exit—even on failure.

1. Ensure LoRA weights are verified locally (or on the VM) with 8-byte `.safetensors` header + JSON checks before allocating a GPU so compute units are never wasted while waiting on downloads.
2. Allocate GPU:
   - Krea 2: `bash scripts/colab_gpu_grabber.sh --gpus "A100,L4" -s krea2-6lora --retries 10 --interval 45`
   - MOSS: `bash scripts/colab_gpu_grabber.sh --gpus "A100,L4" -s anilab-moss --retries 10 --interval 45`
   - Anima: `bash scripts/colab_gpu_grabber.sh --gpus "T4,L4" -s anilab-anima --retries 10 --interval 45`
3. Run the matching script with `--timeout 600` (so quiet `pip install` steps do not trip the 30s default timeout):
   - `colab exec -s <session> --timeout 600 -f scripts/run_krea2_6lora.py`
   - `colab exec -s <session> --timeout 600 -f scripts/run_moss.py`
   - `colab exec -s <session> --timeout 600 --env ANILAB_PROFILE=base -f scripts/run_anima.py`
4. Download outputs (`01-seed-<seed>.png`, `01-seed-<seed>.json`, `workflow_api.json`, `preview.jpg`, `summary.json`).
5. **Mandatory teardown**:
   ```bash
   bash scripts/colab_gpu_grabber.sh -s <session> --stop
   ```
   Confirm the output reports `Active assignments: 0` and `Usage rate: 0.00/hr`, and note the remaining compute-unit balance.

### Step 4: Archive to Google Drive & visually inspect
1. Upload each completed run folder (`PNG` + `JSON` + `workflow_api.json` + `preview.jpg`) under Google Drive `AniLab/Generations/<YYYYMMDD-HHMMSS-<slug>>/`.
2. Inspect every output PNG directly (framing, anatomy/hands, text legibility, lighting contrast, stray pseudo-text or artifacts).
3. Report results concisely with Drive links, exact resolution, elapsed time, and verified `0.00/hr` billing status.

### Step 5: Single-variable iteration
When the user gives feedback on a render, keep the seed and base prompt intact and change **only one variable** (e.g., lamp color, one LoRA strength, negative guard, or framing line). Recommend opening `web/index.html` (AniLab Compare) for side-by-side or A/B curtain inspection of downloaded `Generations/` folders.

## Guardrails
- Follow `AGENTS.md`: open-source first, keep large weights/PNGs/secrets out of Git commits, and preserve generation JSON alongside every PNG.
- Never print, paste, or commit API keys (`CIVITAI_API_KEY`, `HF_TOKEN`).
- Never leave an idle Colab GPU running.
