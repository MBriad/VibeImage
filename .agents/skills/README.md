# Workspace Skills (Remote Mode Ready)

Vendored snapshots of the AniLab agent skills so remote checkouts of `MBriad/VibeImage` discover them automatically under `.agents/skills/` without requiring nested submodules or local paths.

| Skill | Source | Notes |
| --- | --- | --- |
| `anilab-director` | Local project skill | Interactive 3-4 question art-direction loop -> engine/LoRA selection -> Colab CLI run -> Drive archival & `0.00/hr` teardown |
| `anime-video-pipeline` | Local project skill | End-to-end Anima -> Qwen-Image-2.1 -> MiniMax H3 HD pipeline on Colab |
| `character-reference-sheets` | Local project skill | Standard two-sheet character reference pack (3:4 costume sheet + 4x5 expression matrix) |
| `h3-prompt-writing` | Local installed skill | MiniMax H3 multimodal prompt specification (T2VA, I2VA, FL2VA, L2VA, Ref2VA) |
| `prompt-craft` | `https://github.com/Luxvanyu/prompt-craft.git` @ `721aaed8308441570219b455d2af6d9c258ad1e8` | Vendored without nested `.git` (`v10.3`) so remote agents work cleanly out of the box |

To update `prompt-craft` later, pull the upstream repo locally, copy updated files here (excluding `.git` and `__pycache__`), and bump the pinned SHA above.
