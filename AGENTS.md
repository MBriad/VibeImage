# AniLab release checkpoints

- Before a new feature cycle, pin the working release with an annotated Git tag after verifying it. Reuse existing release tags; never move them to new code. Record the commit ID and whether a remote copy was verified.
- Check a clean checkout with `uv run tests/verify.py` from the project root. This exercises the browser and synthetic storage tests, not hosted inference. Keep notebook outputs, keys, personal assets and Learn logs out of product commits.
- The Git tag covers the workbench and notebook, not the external model weights or packages. Preserve the generation JSON with the original PNG for model revision and seed.

## Open-source first

- Prefer portable open-source software for generation, editing and automation. Check the model license separately; distinguish permissively licensed models from downloadable weights with use restrictions, such as Anima. Preserve the current personal Anima workflow.
- Keep core generation and editing usable without a paid image API or provider key. For a constrained change such as lamp reflections, try a mask-based edit before adding a large model. Keep the source image and record the edit settings.
- Proprietary image services such as Nano Banana are opt-in. Never switch to one automatically when a local or Colab job fails. Keep hosted compute and storage replaceable.

## Generation workflow & strict `prompt-craft` compliance

- For any request to generate, test, retouch, or iterate on an anime illustration, poster, or character visual (Anima, MOSS, Krea 2, or Qwen-Image-2.1), **you MUST read and strictly follow both `.agents/skills/anilab-director/SKILL.md` and `.agents/skills/prompt-craft/SKILL.md`** (plus the relevant `references/*.md` such as `eye.md`, `graphic-design.md`, `reverse-engineer.md`, `reverse-patterns.md`, `symptoms.md`, and `moss-rules.md`).
- **Mandatory `prompt-craft` script & test pipeline (never skip)**:
  - **Reference-based / reverse-engineering**: run `design_scan.py` → `align_bboxes.py grid/verify` → `lint.py` (14 gates, 0 FAIL) → `compile_prompt.py`.
  - **Original MOSS Layout / Caption**: run `lint.py` (14 gates, 0 FAIL) → `preview.py` → `compile_prompt.py`.
  - **Post-render tests**: run `verify.py REF OUT` (when a reference image exists) or `probe.py OUT` (for originals), AND inspect 100% close-up crops (via `crop.py` or Pillow) of **every hand/finger, hand-to-prop contact, face/head occlusion, and text edge**.
- **Mandatory skill restatement during image review (审图复述纪律)**:
  - Whenever auditing a generated or edited image, **explicitly restate and check off `prompt-craft`'s core review criteria** in the audit:
    1. **第一原则（「一图一主张」）** & **终极一问（「有没有不该在那里、或该在却不在的东西」）**；
    2. **`prompt-craft` 手过八条**：(1) 唯一主张、(2) 眯眼明度结构、(3) 暗部最亮仍暗于亮部最暗、(4) 光的方向与衰减、(5) 三分之一/非居中构图、(6) 色彩四角色与点缀色 ≤10%、(7) 材质可见行为与细节分层、(8) 零形容词空转；
    3. **100% 局部放大核验**：逐只手点数手指、检查手与道具（车把/刹把/瓶身/武器）穿模、面部遮挡与文字拼写；
    4. **缺陷定位**：发现任何瑕疵必须如实指出，并按 `prompt-craft/references/symptoms.md` 映射到单句单变量修改或 `scripts/run_qwen_edit.py`（`Qwen-Image-2.1-Turbo`）外科手术二修。
- `anilab-director` handles the 3–4 question interview, engine/LoRA selection from `data/`, Colab CLI execution (`scripts/colab_gpu_grabber.sh` + `scripts/run_*.py`), Drive archival, and mandatory `0.00/hr` teardown.

