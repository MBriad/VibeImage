# VibeImage / AniLab

Anima、Krea 2、MOSS 与 LoRA 的无头批量创作工程库。项目代码、配置与 Agent 技能存放在本仓库；生成结果、模型权重、LoRA 与参考手册（PDF）存放在 Google Drive 的 `AniLab/` 目录中。

## 目录结构

```text
VibeImage/
├── AGENTS.md                           # 协作与发布规范
├── README.md                           # 项目结构与常用命令
├── .agents/
│   └── skills/                         # 项目级 Agent 技能（anime-video-pipeline、character-reference-sheets、h3-prompt-writing、prompt-craft）
├── notebooks/                          # Colab / ComfyUI 主力笔记本
│   ├── anima.ipynb                     # Anima Base + LoRA
│   ├── moss.ipynb                      # MOSS-Image 无头批处理
│   ├── krea2.ipynb                     # Krea 2 Turbo 6-LoRA 双配方
│   └── h3_video.ipynb                  # MiniMax H3 视频工作流
├── scripts/                            # 抢卡、隧道与三引擎无头批跑脚本
│   ├── colab_gpu_grabber.sh            # 多卡优先级抢卡（A100/L4/T4）与 0.00/hr 安全停机
│   ├── colab_ssh_tunnel.sh             # 官方 Colab SSH 端口转发隧道
│   ├── run_krea2_6lora.py              # Krea 2 Turbo 6-LoRA 双配方无头运行器
│   ├── run_moss.py                     # MOSS-Image SFT 无头运行器
│   ├── run_anima.py                    # Anima (base/aesthetic/turbo) 无头运行器
│   ├── Colab-Tunnel.cmd
│   └── make_krea2_moss_guide.py
├── src/
│   └── anima_core.py                   # Anima Hybrid 提示词编译器与节点图构造器
├── data/                               # 画师预设与 LoRA 清单
│   ├── anima_artists.json
│   └── lora/
│       ├── krea2/
│       └── moss/
├── web/
│   └── index.html                      # AniLab Compare：纯前端离线模型对比画廊（Krea 2 / MOSS / Anima）
└── tests/
    └── verify.py                       # 仓库结构、脚本、Notebook 与清单校验
```

## 资产位置（Google Drive: `AniLab/`）

- `Finals/` — 最终成图与海报
- `Generations/` — 过程出图、元数据 JSON 与 `workflow_api.json`
- `Notebooks/` — 同步到云端的 Colab Notebook 副本
- `Queue/` — 待处理队列
- `Docs/` — 导出的 PDF / HTML 流程手册

## 常用命令

```bash
# 1) Krea 2 双配方（A100 -> L4）
bash scripts/colab_gpu_grabber.sh --gpus "A100,L4" -s krea2-6lora --retries 10 --interval 45
colab exec -s krea2-6lora --timeout 600 -f scripts/run_krea2_6lora.py
bash scripts/colab_gpu_grabber.sh -s krea2-6lora --stop

# 2) MOSS-Image SFT（A100 -> L4）
bash scripts/colab_gpu_grabber.sh --gpus "A100,L4" -s anilab-moss --retries 10 --interval 45
colab exec -s anilab-moss --timeout 600 -f scripts/run_moss.py
bash scripts/colab_gpu_grabber.sh -s anilab-moss --stop

# 3) Anima（T4 即可，默认 base）
bash scripts/colab_gpu_grabber.sh --gpus "T4,L4" -s anilab-anima --retries 10 --interval 45
colab exec -s anilab-anima --timeout 600 --env ANILAB_PROFILE=base -f scripts/run_anima.py
bash scripts/colab_gpu_grabber.sh -s anilab-anima --stop

# 4) 本地打开模型对比画廊（拖入或选择 Generations/ 文件夹即可）
python3 -m http.server -d web 8080

# 5) 仓库自检
uv run tests/verify.py
```
