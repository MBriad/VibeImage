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

Before touching any GPU or inference API, present a short summary containing:
- **Engine & Compute priority**:
  - **Stage 1 (MOSS-Base / SFT / Qwen-2.1-Turbo)** -> **ModelScope `API-Inference`** first (`0 CU`, ~20s).
  - **Stage 2 (Krea 2 / MOSS / Anima private LoRA)** -> **Colab `--gpus "T4"` ONLY** (never A100/L4).
- **Selected LoRAs & weights** chosen from the repo manifests:
  - Krea 2: `data/lora/krea2/krea2_loras_manifest.json` (include trigger word `w10p` when using `04_krea2_wlop_st4000.safetensors`).
  - MOSS: `data/lora/moss/moss_loras_manifest.json` (include `@softglow_anime` / `@painterly cine` when using slots 03 / 04).
  - Anima: `data/anima_artists.json` (compiled via `src/anima_core.py`).
- **Canvas size, steps, CFG, sampler/scheduler, negative strategy, and seed**.
- **Compiled prompt** (full preview in HTML Gate 1 before calling MOSS).

Wait for the user to approve or tweak before calling MOSS or allocating compute.

### Step 3: Execute headlessly (3-Stage Pipeline: Default 2 Human Stop Gates vs Explicit Auto-Pass Mode)

> **Execution Mode Switch**:
> - **Default (Interactive Mode)**: Strictly pause at **Gate 1** (Layout + Prompt) and **Gate 2** (Stage 1 MOSS drafts) for explicit user confirmation.
> - **Explicit Opt-In Auto-Pass Mode (`放行模式`)**: Activate **ONLY** when the user explicitly requests hands-off execution without manual review (e.g., "放行模式" / "不人工审核" / "跳过人工确认" / "全自动跑完" / "auto-pass"). Converts Gate 1 and Gate 2 into **automated self-audit gates** (skipping human wait pauses, NEVER skipping `prompt-craft v11.0` scripts, `3d.png` inspection, `P1–P8`, 200%–300% all-hands `V1–V6` audit, `--gpus "T4"` / `0.00/hr` teardown, or Drive archival).

1. **Gate 1 — 3D Frustum + MOSS Spatial BBox + Complete Prompt Confirmation (MANDATORY STOP in Default Mode; Self-Audit Gate in Auto-Pass Mode)**:
   - **NEVER stop after only 3D blocking.** Always finish **both** the 3D frustum camera/pose rig (`frustum_preview.py` -> visually verified `3d.png`) AND the complete written MOSS `draft.json` passing `lint.py --mode spatial` and `deliver_prompt.py --mode spatial`, then present the layout & complete prompt confirmation (`web/index.html` unified studio / standalone preview) showing:
     - **Tab 1 (3D Frustum + Layout BBox)**: `3d.png` camera/pose preview, all `text` / `character` / `object` boxes, `18%–30%` overlap, and face safe zone.
     - **Tab 2 (Complete MOSS Prompt Confirmation)**: full written `summary.caption`, `summary.meta`, every box's full `text` & `caption`, exact compiled single-line MOSS JSON, live `4000`-char meter, and `prompt-craft v11.0` lint check.
   - In **Default Mode**, **STOP and wait for the user to review & approve both the 3D/2D layout AND the complete written MOSS prompt** — NEVER feed an unconfirmed prompt directly to MOSS. In **Auto-Pass Mode**, self-verify `P1–P8` + `3d.png` visual check + `<= 4000` chars and proceed directly to Stage 1 (`openmoss/MOSS-Image-Base`).
2. **Gate 2 — Stage 1 Fast Draft on ModelScope `MOSS-Image-Base` (MANDATORY STOP in Default Mode; Self-Audit Selection in Auto-Pass Mode, ~20s, 0 Colab CU)**:
   - Run `scripts/run_modelscope_api.py --model openmoss/MOSS-Image-Base` (reads `MODELSCOPE_API_TOKEN` from env only; 4000-char prompt limit) to generate 1–2 seed candidates.
   - In **Default Mode**, **STOP and present the drafts to the user.** Never allocate a Colab GPU until the user selects a draft and approves Stage 2. In **Auto-Pass Mode**, inspect all candidates at 200%–300% (`V1–V6`), automatically pick the strongest draft (or apply `<= 2` stop-loss prompt/seed retries), and proceed directly to Stage 2/3.
3. **Gate 3 — Stage 2 Private LoRA Second-Pass on Colab T4 (`Krea 2` or `MOSS` `img2img`, ~2.8m / ~0.20 CU)**:
   - **Always use `--gpus "T4"` only** (never A100/L4) and always stop the runtime on exit.
   - Verify LoRA weights with 8-byte `.safetensors` header + JSON checks before allocating a GPU. For `colab upload` on files >50 MB, split into 20 MB chunks with retries and concatenate on the VM.
   - Allocate T4 GPU:
     - Krea 2 (preferred second-pass): `bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-krea2 --retries 5 --interval 30`
     - MOSS: `bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-moss --retries 5 --interval 30`
     - Anima: `bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-anima --retries 5 --interval 30`
   - Run the matching script with `--timeout 900` (never attach `trap EXIT` teardown to the render command itself):
     - `colab exec -s anilab-krea2 --timeout 900 --env ANILAB_JOB_FILE=/content/krea2_job.json -f scripts/run_krea2_6lora.py` (`img2img` `denoise 0.25` verified hand-safe sweet spot; 5-LoRA without `05_light_slider` for softer watercolor dawn, or full 6-LoRA for crisp directional bloom)
     - `colab exec -s anilab-moss --timeout 900 --env ANILAB_JOB_FILE=/content/moss_job.json -f scripts/run_moss.py` (`img2img` `denoise 0.4–0.5` for private MOSS LoRAs)
     - `colab exec -s anilab-anima --timeout 600 --env ANILAB_PROFILE=aesthetic --env ANILAB_JOB_FILE=/content/anima_job.json -f scripts/run_anima.py` (`txt2img` or `img2img` `denoise ~0.40`)
    - **Stage 3 Surgical Polish (0 CU, ~15–25s, follow `.agents/skills/qwen-surgical-edit/SKILL.md`)**: Always audit **every visible hand** (foreground, waist/trailing, AND distant small hands `<120px`) at 200%–300%. Preserve full-body Krea 2 pose biomechanics and use **3× zoomed patch-crop + feathered composite** for distant small hands (`<120px`) via ModelScope `Qwen/Qwen-Image-2.1-Turbo`.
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
   - **Mandatory 200%–300% all-hands crop audit** (via Pillow): Explicitly inspect **every hand in the entire frame** (foreground hero hand, waist/trailing secondary hand, AND distant midground hands), **pose biomechanics**, **hand-to-prop/strap contact**, **face/head occlusion**, and **text edges** before calling a render "clean". If any defect exists, report it honestly and triage it as **A / B / C / D**.
3. Report results concisely with Drive links, exact resolution, elapsed time, `V1–V6` checklist, honest defect notes (if any), and verified `0.00/hr` billing status.

### Step 5: Single-variable iteration & Qwen-Image-2.1 surgical retouch
- **Prompt iteration**: Never rewrite the whole prompt. Follow `prompt-craft/references/critique-and-rules.md` **A/B/C/D** root-cause triage and change only 1–2 sentences with `--lock-against <orig.json>`.
- **Surgical local retouch (follow `.agents/skills/qwen-surgical-edit/SKILL.md`)**: When composition, lighting, and brushwork are strong (e.g., after Krea 2 6-LoRA) but hands/eyes/props have local defects, run ModelScope `Qwen/Qwen-Image-2.1-Turbo` (`0 CU`) keeping full-body kinetic pose logic intact, using **3× zoomed patch-crop + feathered paste-back** for small/distant hands (`<120px`), then re-run 300% `V1–V6` audit.
- Open `web/index.html` (AniLab Unified Studio) for 3D/2D layout, prompt confirmation, Stage 2 LoRA/denoise tuning, Stage 3 Qwen patch directives, and A/B curtain inspection.

## Guardrails
- Follow `AGENTS.md`: open-source first, keep large weights/PNGs/secrets out of Git commits, and preserve generation JSON alongside every PNG.
- Never print, paste, or commit API keys (`CIVITAI_API_KEY`, `HF_TOKEN`, `MODELSCOPE_API_TOKEN`).
- Never leave an idle Colab GPU running.
