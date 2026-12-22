---
name: anime-video-pipeline
description: End-to-end verified anime illustration-to-HD-video production pipeline on Colab (T4/L4/A100) combining Anima Base v1.0 + LoRA, AAA character design & two-sheet reference packs, Qwen-Image-2.1 Turbo INT8 outfit/mood editing, and native ComfyUI MiniMax H3 (I2VA, 3-ref Ref2VA, and HD 2-segment 13s seamless continuation). Use when planning, running, debugging, or extending anime character creation, image-to-video, reference-to-video, or multi-segment long video workflows in AniLab.
---

# Anime Illustration-to-HD-Video Production Pipeline

This skill distills the verified end-to-end workflow built and tested in `04-illustration-and-animation/AniLab/`. Follow these exact stages, model stacks, GPU choices, and guardrails to avoid OOMs, ghosting artifacts, identity drift, and orphaned Colab billing.

## 1. End-to-End Stage Map

| Stage | Goal | Engine / Model | Verified GPU | Time & Cost | Output |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Concept & Style** | Anime key art + style LoRAs | **Anima Base v1.0** (`30 steps`, `CFG 4.0`, `euler`/`er_sde`, `simple`) | **T4** (`15 GiB`) | ~52–68s / img (~0.04–0.22 CU) | Clean anime portrait / scene |
| **2. 5-Star Design & Sheets** | AAA silhouette + 360° identity lock | `image-generator` + `character-reference-sheets` skill | Local / API (`0 CU`) | ~30s | `3:4` Costume Breakdown + `4×5` 20-Expression Matrix |
| **3. Outfit / Mood Edit** | Reproducible sheet-wide outfit or expression swap | **Qwen-Image-2.1 Turbo INT8** (`8 steps`, `CFG 1.0`, `16.1 GiB`) | **L4** (`22 GiB`) | **24.4s** (~0.10 CU) | Edited turnaround sheet + synced swatches |
| **4. 6s Audio-Video Clip** | Single-shot motion + native stereo audio | **MiniMax H3** `I2VA` (`8 steps`) or **3-Ref `Ref2VA`** (`4 steps`) | **L4** (`22 GiB`) | **132–168s** (~0.11–0.27 CU) | `158 frames` (`6.58s`), `24 fps`, stereo AAC |
| **5. 13s HD Continuation** | Seamless 2-segment HD long shot | **H3 `Ref2VA INT8`** → `seg1_last.png` → `POST /free` → **H3 `I2VA INT8`** → `ffmpeg` stitch | **L4** (`1056×608`) or **A100** (`1280×736`) | **~11 min** on L4 (~0.75 CU) | `315 frames` (`13.02s`) HD MP4 + crossfaded stereo |

> **GPU Allocation Reality (Colab):** `T4` and `L4` allocate reliably within seconds; `A100` frequently returns `HTTP 503` during peak hours. Default to **L4 (`1056×608` HD)** for fast production; only retry `A100` (`1280×736`) when off-peak or when explicitly requested.

---

## 2. Stage-by-Stage Production Rules

### Stage 1: Anima Base v1.0 + LoRA (T4)
- **Defaults:** `anima-base-v1.0.safetensors`, `30 steps`, `CFG 4.0`, `euler` (faster & moodier, ~52s) or `er_sde` (~68s), scheduler `simple`.
- **Prompt discipline:** Always compose with `Composition/Angle + Style + Lighting + Quality + Subject/Scene`. On Anima, lower lighting tag weights (lighting over-saturates easily), keep `white shirt` / `wide shot` guards when showcasing environments, and avoid negative `multiple views` only when intentionally generating multi-panel comics.
- **LoRA compatibility:** Native ComfyUI `LoraLoader` loads both standard LoRA and LyCORIS LoKr `.safetensors` cleanly. Keep local LoRAs gitignored under `AniLab/lora/`.

### Stage 2: AAA 5-Star Character Design & Two-Sheet Pack
- **Avoid "generic AI character" syndrome:** Anchor every character with a **60/30/10 palette**, **asymmetrical silhouette** (e.g., translucent left-shoulder capelet + split skirt tail + single thigh-high + hip instrument), **cross-body functional straps/harnesses**, and **distinct 360° back hooks** (low bun + hairpin + crossed back straps).
- **Mandatory deliverables:** Always invoke the `character-reference-sheets` skill to generate both:
  1. `3:4` **Costume & Design Breakdown Sheet** (Front / Side / Back turnaround + exploded flat-lay outfit/props + 2×2 core expressions + 4 material swatches, zero gibberish text).
  2. `4×5` **20-Expression Avatar Matrix** (uniform tight busts, zero text).

### Stage 3: Qwen-Image-2.1 Turbo INT8 Editing (L4)
- **Exact official stack** (`Comfy-Org/Qwen-Image-2.1`, total `16.10 GiB` — fits comfortably inside L4 `22 GiB` VRAM):
  - Diffusion: `qwen_image_2.1_turbo_int8_convrot.safetensors` (`6.76 GiB`)
  - Text Encoder: `qwen3vl_8b_int8_convrot.safetensors` (`8.71 GiB`) via `CLIPLoader(type="qwen_image")`
  - VAE: `qwen_image_2.1_vae_bf16.safetensors` (`0.63 GiB`)
- **Exact Turbo sampling:** `QwenImage21Cache(device="auto", dtype="default")` → `TextEncodeQwenImage21(resolution=0)` → `CFGGuider(cfg=1.0)` → `KSamplerSelect("euler")` → `ManualSigmas("1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0")`.
- **Best use:** Swapping outfits, lighting, or expressions across an entire turnaround sheet while locking face/hair identity in ~24 seconds.

### Stage 4: MiniMax H3 Native ComfyUI (`I2VA` & `Ref2VA`)
- **Environment isolation:** Run latest `Comfy-Org/ComfyUI` (`>= v0.30.0`) in an isolated `/content/anilab-h3*` venv with `--disable-all-custom-nodes --disable-api-nodes`. **Do not** install 170-node community packs on ephemeral Colab runtimes — native H3 nodes cover `T2VA`, `I2VA`, `FL2VA`, `Ref2VA`, and multi-segment continuation with zero dependency breakage.
- **Exact official weights** (`Comfy-Org/MiniMax-H3`):
  - Text Encoder: `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` (`14.61 GiB`) via `CLIPLoader(type="minimax")`
  - Diffusion: `minimax_h3_{ref2va,fl2va}_pruned_int8_convrot.safetensors` (`19.53 GiB`, HD quality) or `_w6a8.safetensors` (`14.89 GiB`, lighter)
  - Video VAE: `minimax_h3_video_vae_int8_convrot.safetensors` (`2.62 GiB`, HD) or `minimax_h3_sol_vae_int8_convrot.safetensors` (`1.85 GiB`)
  - Audio VAE: `minimax_h3_audio_vae_fp32.safetensors` (`0.56 GiB`)
  - Turbo LoRAs: `minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors` (`4 steps`) and `minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors` (`8 steps`)
- **Exact math rules:**
  - **Frames:** `raw = max(5, round(sec * 24)); length = raw + (5 - (raw % 17)) % 17` (`6s → 158 frames`).
  - **Resolution:** `mp * 1024 * 1024` (binary MiB pixels), rounded to multiples of `32` (`L4 HD: 1056×608`, `A100 HD: 1280×736`).
  - **Required `Ref2VA` input:** Always pass `"ref_image_size": "match"` to `MiniMaxH3ReferenceToVideo` (omitting it throws HTTP 400).
- **Prompting:** Always follow the `h3-prompt-writing` skill (`integrated_multimodal_description`, `overall_soundscape`, `non_diegetic_music`, and explicit `<Picture 1..3>` reference mapping).

### Stage 5: HD 2-Segment Seamless Continuation (~13s)
1. **Crop 3 clean borderless references** from the Costume Breakdown Sheet before uploading:
   - `ref_0_front.png` (front full body, zero text/borders)
   - `ref_1_back.png` (back full body, locking back hair + harness + capelet)
   - `ref_2_face.png` (clean face/expression close-up)
2. **Segment 1 (`Ref2VA`, 4 steps, 158 frames):** Generate the establishing / 360° showcase shot using all 3 references (`ref_images.ref_image_0..2`).
3. **Seam Extraction:** Extract the exact last frame via `ffmpeg -sseof -0.1 -i seg1.mp4 -update 1 -frames:v 1 seg1_last.png` and copy into `ComfyUI/input/`.
4. **Mandatory Memory Eviction (`POST /free`):** Before submitting Segment 2, call `POST http://127.0.0.1:8188/free` with `{"unload_models": true, "free_memory": true}` so `ref2va_int8` (`19.53 GiB`) is evicted from VRAM & RAM before `fl2va_int8` (`19.53 GiB`) loads. This prevents OOM on 22 GiB L4 / 53 GiB RAM!
5. **Segment 2 (`I2VA`, 8 steps, 158 frames):** Feed `seg1_last.png` into `MiniMaxH3ImageToVideo` (`first_frame`) for pixel-locked seam continuity.
6. **Clean `ffmpeg` Stitch:** Drop the duplicate frame 0 of Segment 2 and crossfade audio by `0.15s`:
   ```bash
   ffmpeg -y -i seg1.mp4 -i seg2.mp4 \
     -filter_complex "[1:v]trim=start_frame=1,setpts=PTS-STARTPTS[v1];[0:v][v1]concat=n=2:v=1:a=0[v];[0:a][1:a]acrossfade=d=0.15:c1=tri:c2=tri[a]" \
     -map "[v]" -map "[a]" -c:v libx264 -crf 16 -pix_fmt yuv420p -c:a aac -b:a 192k out_13s.mp4
   ```

---

## 3. Hard-Won Pitfalls & Guardrails

| Pitfall | Root Cause | Verified Fix |
| :--- | :--- | :--- |
| **Faint black edge ghosts in `Ref2VA`** | Feeding a single packed 5-panel turnaround sheet into `ref_image_0` at `4 steps` leaks adjacent panel outlines into frame edges. | Always crop **3 clean single-subject borderless images** into `ref_image_0..2` (`front`, `back`, `face`). Verified **zero ghosts**. |
| **Back-hair drift in Segment 2 `I2VA`** | `seg1_last.png` is front-facing and hides the back low bun; wind + head turn in Seg 2 lets `I2VA` invent loose hair or a ponytail. | Explicitly lock hidden back-of-head geometry in `seg2_i2v.txt` (e.g., *"keep silver hair tightly tied in a neat low bun with amber hairpin at the nape, no loose long hair"*) and avoid large 180° turns in Seg 2. |
| **Silent Colab OAuth hang after 1 hr** | `google-colab-cli` prompts interactively once the keyring access token expires. | Proactively refresh `keyring` OAuth token via `creds.refresh(Request())` at step 0 of every runner script. |
| **Orphan GPU billing on network/proxy blip** | Single `colab stop` can fail if proxy momentarily drops (`SSLEOFError` / `RemoteDisconnected`). | Always use `trap cleanup EXIT` with **3 retries × 5s backoff** on `colab stop`, followed by `colab usage` check confirming `Usage rate: 0.00/hr` and `Active assignments: 0`. |
| **Script crash before inference** | Escaped quotes inside Python f-strings or Windows `\r\n` CRLF inside WSL bash heredocs. | Normalize LF (`\n`), run `bash -n`, and run Python `compile()` on embedded remote scripts locally **before** allocating any GPU. |
| **Storage bloat** | Model weights are 16–60 GiB per run. | Keep all weights ephemeral in Colab `/content/`; archive only finished finals (`.png`/`.mp4`/`.json`) to `G:\我的云端硬盘\AniLab\Finals\`. |
