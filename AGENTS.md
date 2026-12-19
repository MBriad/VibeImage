# AniLab release checkpoints

- Before a new feature cycle, pin the working release with an annotated Git tag after verifying it. Reuse existing release tags; never move them to new code. Record the commit ID and whether a remote copy was verified.
- Check a clean checkout with `uv run verify.py` from the project root. This exercises the browser and synthetic storage tests, not hosted inference. Keep notebook outputs, keys, personal assets and Learn logs out of product commits.
- The Git tag covers the workbench and notebook, not the external model weights or packages. Preserve the generation JSON with the original PNG for model revision and seed.
