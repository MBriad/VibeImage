# AniLab release checkpoints

- Before a new feature cycle, pin the working release with an annotated Git tag after verifying it. Reuse existing release tags; never move them to new code. Record the commit ID and whether a remote copy was verified.
- Check a clean checkout with `uv run tests/verify.py` from the project root. This exercises the browser and synthetic storage tests, not hosted inference. Keep notebook outputs, keys, personal assets and Learn logs out of product commits.
- The Git tag covers the workbench and notebook, not the external model weights or packages. Preserve the generation JSON with the original PNG for model revision and seed.

## Open-source first

- Prefer portable open-source software for generation, editing and automation. Check the model license separately; distinguish permissively licensed models from downloadable weights with use restrictions, such as Anima. Preserve the current personal Anima workflow.
- Keep core generation and editing usable without a paid image API or provider key. For a constrained change such as lamp reflections, try a mask-based edit before adding a large model. Keep the source image and record the edit settings.
- Proprietary image services such as Nano Banana are opt-in. Never switch to one automatically when a local or Colab job fails. Keep hosted compute and storage replaceable.

## Generation workflow

- For any request to generate, test, or iterate on an anime illustration, poster, or character visual (Anima, MOSS, or Krea 2), load and follow `.agents/skills/anilab-director/SKILL.md`.
- `anilab-director` handles the 3–4 question interview, engine/LoRA selection from `data/`, Colab CLI execution (`scripts/colab_gpu_grabber.sh` + `scripts/run_*.py`), Drive archival, and mandatory `0.00/hr` teardown, while delegating prompt drafting, compilation, linting, and quantitative diagnostics to `.agents/skills/prompt-craft/SKILL.md`.

