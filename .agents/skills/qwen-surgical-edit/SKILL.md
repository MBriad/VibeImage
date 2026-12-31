---
name: qwen-surgical-edit
description: Surgical local retouching workflow using ModelScope Qwen/Qwen-Image-2.1-Turbo (0 Colab CU) for anime illustrations after Krea 2 / MOSS generation. Enforces full-frame biomechanics and pose preservation, mandatory inventory of ALL hands (including distant small hands and waist/occluded secondary hands), 3x zoomed patch-crop inpainting with feathered composite for small hands (<120px), and brutal 300% post-edit verification.
---

# Qwen Surgical Edit (`Qwen/Qwen-Image-2.1-Turbo`)

Surgical post-render retouching for Krea 2 / MOSS renders via ModelScope `API-Inference` (`0 CU`, ~15–25s per pass).

## Core Principles (NEVER Violate)

### 1. Pose & Biomechanics Coherence First (保姿态与动作逻辑，绝不孤立修手)
Before writing any edit prompt, analyze the **full-body kinetic pose** of the source Krea 2 / MOSS image and lock every hand's biomechanics to that action:
- **Sprinting / rushing forward**: the leading outstretched hand opens naturally for balance/perspective reach; the trailing waist/hip arm bends into a **natural relaxed running fist** (never a stiff flat mannequin palm or tangled with straps/ribbons).
- **Mid-air leaping / vaulting**: the raised counter-balance hand spreads naturally into the air with palm orientation matching the arm twist; any supporting hand gripping a ledge/prop conforms cleanly to the surface edge with zero clipping.
- **Holding props (handlebars, brake levers, weapons, cups)**: fingers wrap around the prop with physically valid thumb opposition and zero pass-through.
- **Preserve Krea 2 lighting & brushwork**: explicitly lock the original lighting beams, lens flare, shadows, color palette, facial expression, hair strands, and clothing folds 100% unchanged.

### 2. Mandatory All-Hands Inventory (全图手部清单：严禁漏查远景小手与腰侧副手)
Distant/midground hands (e.g., 50–100px hands raised against the sky) and secondary hands near the waist, straps, or sleeve cuffs are the **#1 source of missed defects**. Before editing, list **every single visible hand** in the frame:
1. Foreground hero hands (large, close to camera).
2. Foreground secondary / waist / trailing hands (often tucked near sleeves, belts, or straps).
3. Midground & distant characters' hands (often `<120px` and easily ignored at 100% zoom).

Generate **200%–300% zoomed crops** of *every* listed hand before deciding whether it passes or needs surgery. Never waive a distant hand as "too small to matter."

### 3. Size-Based Surgical Routing (分级修图策略，杜绝 6 指死循环)

| Target Defect Size | Required Strategy | Why |
| :--- | :--- | :--- |
| **Large foreground hand / multi-area fix (`>= 150px`)** | **Full-image Qwen-2.1-Turbo pass** (pass exact `--size WxH` matching source + base64 PNG data URI via Python `urllib.request` to avoid CLI `ARG_MAX`) | Full-frame context keeps forearm/wrist lighting continuous; expect mean pixel diff `< 8`. |
| **Small / distant hand or tiny local defect (`< 120px`)** | **3× Zoomed Patch Crop + Feathered Composite (MANDATORY)** | Full-image text edits often copy 60px 6-finger hands verbatim! Crop a square `192×192`–`256×256` region around the hand, upscale `2×–3×` (`512×512`–`640×640`), run `Qwen/Qwen-Image-2.1-Turbo` on ONLY that zoomed patch, downscale back with `LANCZOS`, and composite onto the source with a Gaussian-feathered mask (`radius ~8–12px`). Result: 99%+ of the image stays bit-for-bit lossless! |

### 4. Exact Finger & Anatomy Prompting Rules
- Always specify **exact finger count and anatomical layout**: e.g., `"EXACTLY 5 natural, cleanly separated fingers total (1 thumb on the left/inner side + 4 fingers: index, middle, ring, pinky)"`.
- When removing an extra 6th finger against sky/background, explicitly tell Qwen **which finger to erase and what background replaces it** (e.g., `"cleanly erase the extra bottom-most horizontal finger on the lower-right side, replacing it with smooth matching blue sky"`).
- Always include explicit preservation anchors for the rest of the frame (`"Keep every other pixel, lighting beam, shadow, brushwork, and already-correct hands completely identical"`).

### 5. Mandatory Post-Edit 300% Re-Audit (修后必验尸)
After every Qwen pass:
1. Crop **300% close-ups** of the repaired hand(s) AND any other hands in the frame (verify no regression — never turn a 4-finger hand into 6 fingers and ship it!).
2. Verify exact finger count (5), thumb orientation, wrist-to-sleeve continuity, and zero seam artifacts on feathered patch composites.
3. Compute `mean pixel diff` against the source image to confirm zero unintended global drift.
4. Archive the verified final PNG + JSON to Google Drive `AniLab/Generations/`.

## Model Selection Reference
- **Default (Free / Open-Source)**: `Qwen/Qwen-Image-2.1-Turbo` via ModelScope `API-Inference` (`0 Colab CU`, ~15–28s, pairs with 3× zoomed patch cropping for small hands).
- **Deprecated (Do Not Use)**: legacy `Qwen-Image-Edit` (2511).
- **Paid Commercial Option (Opt-in Only)**: `Qwen-Image-3.5` (Alibaba Model Studio paid API, multi-round `consistent_edit` when user explicitly opts in).
