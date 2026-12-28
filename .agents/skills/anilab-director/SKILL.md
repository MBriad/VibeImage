---
name: anilab-director
description: Interactive art-direction and execution workflow for AniLab / VibeImage. Use when the user asks to generate, test, or iterate on an anime illustration, poster, or character visual with Anima, MOSS, or Krea 2. Interviews the user with 3-4 concise questions, selects the right engine and LoRAs from repo manifests, confirms the plan, runs via headless Colab CLI with zero-billing teardown, archives outputs to Google Drive, and guides single-variable iteration.
---

# AniLab Director

Turn a one-line visual idea into a verified, reproducible render while keeping creative direction in the user's hands and technical parameters in the agent's hands.

## Division of Responsibility with `prompt-craft` (`v11.0`)

- **`prompt-craft`** (`.agents/skills/prompt-craft/SKILL.md`, `v11.0` Director-First): *writes, lints, compiles, and audits* prompts (`lint.py`, `frustum_preview.py`, `deliver_prompt.py`, `batch_deliver.py`, `non_moss_check.py`, `health_check.py`, P1–P8 pre-delivery gates, and V1–V6 image review). It explicitly does **not** render images.
- **`anilab-director`** (this skill): *interviews, picks engine/LoRAs, confirms, executes on Colab CLI, archives to Drive, and guarantees `0.00/hr` teardown*.

Always invoke `prompt-craft` (`v11.0`) for prompt drafting, MOSS-Light/Spatial delivery, non-MOSS formatting, and post-render V1–V6 audits instead of improvising prompts from scratch.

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

### Step 2: Draft via `prompt-craft` and confirm the plan
Use `.agents/skills/prompt-craft/` to produce and check the prompt:
- Follow its 7-dimension decision order, anti-default checklist, and Halo rule (never write defensive `no halo` on round 1).
- For **MOSS**: run `lint.py` and `compile_prompt.py` (Caption plain text or Layout `abs_centralized` + `yxyx`).
- For **Krea 2**: translate/structure long-form blocks via `translate.py` or `data/lora/krea2/krea2_prompt_recipes.json`.
- For **Anima**: pair with `data/anima_artists.json` via `src/anima_core.py`.

Before touching any GPU, present a short summary containing:
- **Engine & GPU priority**:
  - `Krea 2` -> `--gpus "A100,L4"` (native BF16 required; never fall back to T4).
  - `MOSS` -> `--gpus "L4,A100,T4"` (L4/A100 fastest; T4 14.6 GiB verified with auto `w4a8_gptq` + `--lowvram`, ~6 min / 0.31 CU for 1152×1536 + 5-LoRA).
  - `Anima` -> `--gpus "T4,L4"` (runs comfortably on T4 standard RAM).
- **Selected LoRAs & weights** chosen from the repo manifests:
  - Krea 2: `data/lora/krea2/krea2_loras_manifest.json` (include trigger word `w10p` when using `04_krea2_wlop_st4000.safetensors`).
  - MOSS: `data/lora/moss/moss_loras_manifest.json` (include `@softglow_anime` / `@painterly cine` when using slots 03 / 04).
  - Anima: `data/anima_artists.json` (compiled via `src/anima_core.py`).
- **Canvas size, steps, CFG, sampler/scheduler, negative strategy, and seed**.
- **Compiled prompt** (brief preview or key blocks).

Wait for the user to approve or tweak before allocating compute.

### Step 3: Execute headlessly (Default: ModelScope Draft → Colab T4 Private LoRA `img2img`)
1. **Stage 1 — Fast Draft & Edit on ModelScope `API-Inference` (~12–35s, 0 Colab CU)**:
   - Use `scripts/run_modelscope_api.py` (reads `MODELSCOPE_API_TOKEN` from env only; supports `openmoss/MOSS-Image-SFT`, `krea/Krea-2-Turbo`, `Qwen/Qwen-Image-2.1-Turbo` T2I/Edit via `--image-url`, and up to 6 **public** ModelScope LoRAs).
   - Iterate cheaply until composition, pose, and typography pass `V1–V6` (remember: ModelScope API rejects `PRIVATE` LoRA repos and has a 4000-char prompt limit; always pass `--size` on edits to preserve aspect ratio).
2. **Stage 2 — Private / Civitai LoRA Style-Wash on Colab T4 (`img2img`, `denoise 0.4–0.5`, ~5m / ~0.20 CU)**:
   - **Always use `--gpus "T4"` only** (never A100/L4) and always stop the runtime on exit.
   - Verify LoRA weights with 8-byte `.safetensors` header + JSON checks before allocating a GPU. For `colab upload` on files >50 MB, split into 20 MB chunks with retries and concatenate on the VM.
   - Allocate T4 GPU:
     - MOSS: `bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-moss --retries 5 --interval 30`
     - Qwen-Image-2.1-Turbo: `bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-qwen --retries 5 --interval 30`
     - Anima: `bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-anima --retries 5 --interval 30`
   - Run the matching script with `--timeout 600` (or `900` for T4 MOSS/Qwen; never attach `trap EXIT` teardown to the render command itself so a 10m command timeout never kills the VM before download):
     - `colab exec -s <session> --timeout 900 --env ANILAB_JOB_FILE=/content/moss_job.json -f scripts/run_moss.py` (supports `input_image` + `denoise` for `img2img` style-wash)
     - `colab exec -s <session> --timeout 600 --env ANILAB_PROFILE=base -f scripts/run_anima.py`
     - `colab exec -s <session> --timeout 900 --env ANILAB_JOB_FILE=/content/qwen_edit_job.json -f scripts/run_qwen_edit.py` (Qwen-Image-2.1-Turbo second-pass surgical edit, T4 ~3 min / 0.07 CU, native ComfyUI `TextEncodeQwenImage21`, up to 10 reference images `<image1>`..`<image10>`)
4. Download outputs (`01-seed-<seed>.png`, `01-seed-<seed>.json`, `workflow_api.json`, `preview.jpg`, `summary.json`).
5. **Mandatory teardown**:
   ```bash
   bash scripts/colab_gpu_grabber.sh -s <session> --stop
   ```
   Confirm the output reports `Active assignments: 0` and `Usage rate: 0.00/hr`, and note the remaining compute-unit balance.

### Step 4: Archive to Google Drive, strict inspect & measure
1. Upload each completed run folder (`PNG` + `JSON` + `workflow_api.json` + `preview.jpg`) under Google Drive `AniLab/Generations/<YYYYMMDD-HHMMSS-<slug>>/`.
2. **Strict visual audit (NEVER skip detail checks or `prompt-craft v11.0` criteria)**:
   - **Restate & check off `references/critique-and-rules.md` explicitly**: `P1–P8` pre-delivery gates + `V1–V6` one-vote-veto review sheet (V1 解剖与手部 / V2 姿态与朝向 / V3 几何与比例 / V4 主体身份与标志特征 / V5 影调与画风/媒介 / V6 文字与干净度).
   - **Mandatory 200% close-up crop audit** (via Pillow): Explicitly inspect **every hand/finger count**, **hand-to-prop contact** (handlebars, brake levers, bottles, weapons — check for clipping or levers passing through fingers), **face/head occlusion**, and **text edges** before calling a render "clean" or promoting it to `Finals/` / `README` banners. If any defect exists, report it honestly and triage it as **A / B / C / D**.
3. Report results concisely with Drive links, exact resolution, elapsed time, `V1–V6` checklist, honest defect notes (if any), and verified `0.00/hr` billing status.

### Step 5: Single-variable iteration & Qwen-Image-2.1 second-pass retouch
- **Prompt iteration**: Never rewrite the whole prompt. Follow `prompt-craft/references/critique-and-rules.md` **A/B/C/D** root-cause triage and change only 1–2 sentences with `--lock-against <orig.json>`.
- **Surgical local retouch (Golden Pipeline: MOSS → Qwen-Image-2.1-Turbo)**: When composition, lighting, and typography are already strong but a local region has a structural/hand/prop defect, run `scripts/run_qwen_edit.py` (`Qwen-Image-2.1-Turbo`, 8 steps, CFG 1.0, `resolution=0`) with an explicit preservation + local-fix instruction referencing `<image1>`, then re-run the Step 4 `V1–V6` + 200% close-up audit.
- Recommend opening `web/index.html` (AniLab Compare) for side-by-side or A/B curtain inspection of downloaded `Generations/` folders.

## Guardrails
- Follow `AGENTS.md`: open-source first, keep large weights/PNGs/secrets out of Git commits, and preserve generation JSON alongside every PNG.
- Never print, paste, or commit API keys (`CIVITAI_API_KEY`, `HF_TOKEN`).
- Never leave an idle Colab GPU running.
