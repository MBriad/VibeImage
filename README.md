# VibeImage / AniLab

Anima、Krea 2、MOSS 与 LoRA 创作工作台。项目代码、配置与 Agent 技能存放在本仓库；生成结果、模型权重、LoRA 与参考手册（PDF）存放在 Google Drive 的 `AniLab/` 目录中。

## 目录结构

```text
VibeImage/
├── AGENTS.md                           # 协作与发布规范
├── README.md                           # 项目结构与常用命令
├── .agents/
│   └── skills/                         # 项目级 Agent 技能（anime-video-pipeline、character-reference-sheets、h3-prompt-writing、prompt-craft）
├── notebooks/                          # Colab / ComfyUI 笔记本
│   ├── AniLab-Anima.ipynb
│   ├── AniLab-Finish.ipynb
│   ├── AniLab-H3-ComfyUI.ipynb
│   ├── AniLab-Krea2-6LoRA-ComfyUI.ipynb
│   ├── AniLab-LoRA.ipynb
│   ├── AniLab-MOSS-ComfyUI.ipynb
│   ├── AniLab-Models.ipynb
│   └── AniLab-Studio.ipynb
├── web/                                # 前端工作台页面与静态资源
│   ├── index.html
│   ├── gallery.html
│   ├── lab.html
│   ├── light.html
│   ├── blind.html
│   ├── monitor.html
│   ├── vocabulary.js
│   └── assets/
│       └── rain.svg
├── src/                                # 核心 Python 模块与本地监控服务
│   ├── anima_core.py
│   └── monitor_server.py
├── data/                               # 画师预设与 LoRA 清单
│   ├── anima_artists.json
│   └── lora/
│       ├── krea2/
│       └── moss/
├── scripts/                            # 抢卡/隧道/启动与无头批量运行脚本
│   ├── colab_gpu_grabber.sh            # 多卡优先级抢卡（A100/L4/T4）与 0.00/hr 安全停机
│   ├── colab_ssh_tunnel.sh             # 官方 Colab SSH 端口转发隧道
│   ├── run_krea2_6lora.py              # Krea 2 Turbo 6-LoRA 双配方无头运行器
│   ├── run_moss.py                     # MOSS-Image SFT 无头运行器
│   ├── run_anima.py                    # Anima (base/aesthetic/turbo) 无头运行器
│   ├── Colab-Tunnel.cmd
│   ├── Monitor.cmd
│   ├── make_guide.py
│   ├── make_krea2_moss_guide.py
│   └── make_vocab.py
└── tests/                              # 自动化校验脚本
    ├── verify.py
    └── verify_monitor.py
```

## 资产位置（Google Drive: `AniLab/`）

- `Finals/` — 最终成图与海报
- `Generations/` — 过程出图、元数据 JSON 与 `workflow_api.json`
- `Notebooks/` — 同步到云端的 Colab Notebook 副本
- `Queue/` — 待处理队列
- `Docs/` — 导出的 PDF / HTML 流程手册

## 常用命令

```bash
# 运行本地监控与工作台服务
python src/monitor_server.py

# 或在 Windows 下双击
scripts\Monitor.cmd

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

# 校验工作台与存储逻辑
uv run tests/verify.py
```
