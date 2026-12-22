---
name: character-reference-sheets
description: Standard two-sheet character reference pack (3:4 Costume Breakdown Sheet + 4x5 20-Expression Matrix) for consistent anime/illustration generation, Qwen-Image-2.1 outfit edits, and MiniMax H3 Ref2VA video production. Always use when the user asks to create, edit, or standardize a character reference sheet, turnaround sheet, costume breakdown, or expression sheet (设定图, 参考图, 三视图, 服装拆解, 表情表).
---

# Character Reference Sheets Standard

Whenever a user asks for a character reference sheet (`设定图` / `参考图`), produce the **two-sheet standard pack** below by default (unless the user explicitly asks for only one of the two).

## Deliverable 1: Costume & Design Breakdown Sheet (`3:4` vertical)

Generate on a clean, flat off-white studio background (`#F4F3EF`) with generous margins, **no long text paragraphs, no gibberish notes, no watermarks, and no UI chrome**:

1. **Orthographic Turnaround (left & center-top)**
   - Full-body **Front**, **Right Side Profile**, and **Back** views, strictly aligned in height and proportions.
   - Preserve exact hairstyle (including back hair / bun / ribbons), eye color, ear accessories, outfit silhouette, and footwear across all three views.
2. **Exploded Flat-Lay Outfit & Prop Breakdown (right-top to middle)**
   - Isolate every key wearable item and prop neatly beside the turnaround: outerwear/jacket, inner shirt/tie/dress, skirt/trousers, socks, shoes/boots, and signature props (e.g., camera, weapon, hair accessory).
3. **2×2 Core Expression Grid (bottom-center)**
   - Four clean head-and-shoulders busts with short, crisp English labels underneath:
     - `Happy Smile` · `Serious / Focused`
     - `Surprised / Blushing` · `Relaxed / Gentle`
4. **4 Material / Texture Swatches (bottom-right)**
   - Four clean stacked square swatches showing realistic subtle fabric, knit, metal, or leather texture, each with a concise 2-word label (e.g. `Knit Cardigan`, `Cotton Shirt`, `Pleated Skirt`, `Leather Loafers`).

## Deliverable 2: 20-Expression Avatar Matrix (`4×5` grid, `3:4` vertical)

Generate a uniform **4 columns × 5 rows (20 cells)** tight head-and-shoulders expression sheet with thin white gutters, **no text labels, no watermarks, and no UI icons**:

- Lock identical character identity, head scale, lighting, hairstyle, ear accessories, and visible collar/outfit top across all 20 cells.
- Cover 20 distinct, clearly readable emotions in row order:
  - **Row 1**: gentle smile | small pout | puzzled "eh?" | flustered blushing angry (tiny comic vein)
  - **Row 2**: curious dot mouth | nervous wavy mouth | puffed cheeks | joyful open-mouth laugh
  - **Row 3**: beaming closed-eye smile | serene closed-eye grin | crying-laughing blushing squeeze | playful wink with small smile
  - **Row 4**: awkward/embarrassed grimace | sleepy yawning "o" mouth | calm haughty closed eyes | tiny sad downturn mouth
  - **Row 5**: sparkling starry-eyed excited | amazed open "o" mouth | shouting/determined open mouth | teary-eyed worried

## Tool Routing & Editing

- **Generate both sheets from a single portrait**: Use `image-generator` (fast, zero Colab GPU cost) with the source portrait path passed explicitly as reference.
- **Swap outfit or mood on an existing sheet while locking identity**:
  - Prefer **Qwen-Image-2.1 Turbo INT8** on Colab L4 (`~16.1 GiB`, 8 steps, ~24s) for open-weight reproducible edits across all turnaround views and swatches at once, or `image-generator` for instant iteration.

## Video `Ref2VA` Handoff Rules

1. Always instruct the video model to treat reference sheets as **identity, outfit, prop, expression, and palette references only — NEVER as the opening camera shot** (forbid rendering sheet borders, studio paper, multi-panel layouts, text labels, or color swatches).
2. **Avoid 4-step edge ghosts**: When using `MiniMax H3 Ref2VA` with `turbo_4step`, feeding a single dense multi-panel sheet into `ref_image_0` can leak faint outline ghosts of side panels near the frame edges. Prefer cropping clean individual views into separate slots (`ref_image_0` front, `ref_image_1` side/back, `ref_image_2` face/expression close-up) or switching from `4 steps` to `20 steps`.

## Visual QC Checklist (Required Before Delivery)

Inspect every generated sheet with `read_file` and verify:
- [ ] Same face, hairstyle (front & back), eye color, and ear/collar details across all panels.
- [ ] Clean hands (5 fingers) and consistent outfit closures/buttons/shoes across front, side, and back.
- [ ] Zero garbled text paragraphs, zero clipped labels, zero watermarks.
- [ ] All 20 expression cells are visibly distinct and properly aligned in a clean `4×5` grid.
