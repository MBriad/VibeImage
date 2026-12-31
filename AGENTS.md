# AniLab release checkpoints

- Before a new feature cycle, pin the working release with an annotated Git tag after verifying it. Reuse existing release tags; never move them to new code. Record the commit ID and whether a remote copy was verified.
- Check a clean checkout with `uv run tests/verify.py` from the project root. This exercises the browser and synthetic storage tests, not hosted inference. Keep notebook outputs, keys, personal assets and Learn logs out of product commits.
- The Git tag covers the workbench and notebook, not the external model weights or packages. Preserve the generation JSON with the original PNG for model revision and seed.

## Open-source first

- Prefer portable open-source software for generation, editing and automation. Check the model license separately; distinguish permissively licensed models from downloadable weights with use restrictions, such as Anima. Preserve the current personal Anima workflow.
- Keep core generation and editing usable without a paid image API or provider key. For a constrained change such as lamp reflections, try a mask-based edit before adding a large model. Keep the source image and record the edit settings.
- Proprietary image services such as Nano Banana are opt-in. Never switch to one automatically when a local or Colab job fails. Keep hosted compute and storage replaceable.

## Generation workflow & strict `prompt-craft` (`v11.0`) compliance

- For any request to generate, test, retouch, or iterate on an anime illustration, poster, or character visual (Anima, MOSS, Krea 2, or Qwen-Image-2.1), **you MUST read and strictly follow `.agents/skills/anilab-director/SKILL.md`, `.agents/skills/prompt-craft/SKILL.md` (`v11.0`, Director-First), and (for any Qwen retouch) `.agents/skills/qwen-surgical-edit/SKILL.md`** plus the relevant `references/*.md` (such as `director-core.md`, `moss-layout.md`, `reverse-engineer.md`, `micro-anatomy.md`, `anime-ip-pack.md`, `multi-engine-guide.md`, and `critique-and-rules.md`).
- **Mandatory `prompt-craft v11.0` script & test pipeline (never skip)**:
  - **MOSS-Light** (single no-text scene): `lint.py --mode light` → `deliver_prompt.py --mode light` (both exit `0`, `[GATE PASS · LIGHT]`).
  - **MOSS-Spatial / Posters / Multi-character / `--swap`**: `frustum_preview.py` (when Tier A 3D) → `lint.py --mode spatial` → `deliver_prompt.py --mode spatial` (or `batch_deliver.py` for batches; exit `0`, `[GATE PASS]`).
  - **Non-MOSS engines (`anima`, `novelai`, `gemini`, `flux`, `mj`)**: follow `references/multi-engine-guide.md` and run `non_moss_check.py --engine <name>` (zero MOSS leakage).
  - **Post-update sanity check**: run `uv run --with numpy --with pillow python3 -B .agents/skills/prompt-craft/scripts/health_check.py` (expect `FAIL=0`).
- **Mandatory skill restatement during image review (审图复述纪律 · `references/critique-and-rules.md`)**:
  - Whenever auditing a generated or edited image, **explicitly restate and check off `prompt-craft v11.0`'s criteria**:
    1. **交付前自审门禁 `P1–P8`**：实测完备、画幅与拆框、象限与遮挡、IP 词库、去画风与截止线、文本与唯一性、零反噬、门禁退出码 `0`；
    2. **六项一票否决审图单 `V1–V6`**（任一命中直接 FAIL，总分封顶 ≤ 6.5）：
       - **V1 解剖与手部**（200%–300% 裁切放大查**全图所有可见手部，含远景小手与腰侧副手**的手指数量、拇指方向、左右手归属、动作受力逻辑与持物/织带穿模）
       - **V2 姿态与朝向**（正侧背、头颈俯仰、表情与遮挡动作）
       - **V3 几何与比例**（机位俯仰、头身比、景别占比、脚底落点与道具方向）
       - **V4 主体身份与标志特征**（发色发型、光环规则、多主体不串色、顶饰不切顶）
       - **V5 影调与画风/媒介**（暗部层次、明暗截止线、冲光透洗、色盘与原生媒介）
       - **V6 文字与干净度**（拼写、乱码、多余异物/数量溢出、边缘裁切）
    3. **根因分诊与止损**：命中问题时按 `critique-and-rules.md` 分诊为 **A（3D/BBox）/ B（Caption 冲突）/ C（采样/Seed）/ D（否定反噬）**，优先 1 轮减法微创（`--lock-against`），必要时按 `.agents/skills/qwen-surgical-edit/SKILL.md` 走 `Qwen/Qwen-Image-2.1-Turbo` 外科手术二修（小手 `<120px` 必须 3× 局部放大裁切修补 + 羽化贴回）。
- `anilab-director` handles the interview, engine/LoRA selection from `data/`, **3-stage execution with 2 mandatory human-approval stop gates**:
  - **Gate 1 (Layout BBox + Prompt Confirmation Stop)**: After drafting `draft.json` and passing `prompt-craft v11.0` gates, present **both** the interactive BBox layout AND the full compiled prompt (summary, per-box captions/text, and 4000-char limit check) in `web/index.html` (unified studio) / standalone HTML artifact, and **STOP for explicit user confirmation** — NEVER feed an unconfirmed prompt or layout directly to MOSS.
  - **Gate 2 (MOSS-Base Draft Stop)**: Only after Gate 1 approval, run **ModelScope `openmoss/MOSS-Image-Base`** (`scripts/run_modelscope_api.py`, ~20s, 0 CU), present the candidate drafts, and **STOP for user selection** — never allocate Colab T4 automatically without approval.
  - **Gate 3 (Krea 2 / Anima Second-Pass + Qwen Surgical Edit)**: On approval, run **Colab T4** (`--gpus "T4"` only, `scripts/run_krea2_6lora.py` `img2img` `denoise 0.25` hand-safe default to preserve 5-finger hands while keeping 6-LoRA lighting/brushwork, or `scripts/run_anima.py` `img2img`), run 200%–300% all-hands `V1–V6` audit, follow `.agents/skills/qwen-surgical-edit/SKILL.md` for ModelScope `Qwen/Qwen-Image-2.1-Turbo` surgical fix (keeping pose biomechanics & using 3× patch-crop for distant small hands), archive to Drive, and verify `0.00/hr` teardown.

