<p align="center">
  <img src="assets/showcase/hero-banner.jpg" alt="VibeImage / AniLab — Multi-engine anime studio by CLI" width="100%">
</p>

# VibeImage / AniLab

中文 | [English](README.en.md)

Anima、Krea 2、MOSS、Qwen-Image-2.1 与 LoRA 的无头批量创作与二修工程库。项目代码、配置与 Agent 技能存放在本仓库；完整原图（PNG）、元数据、模型权重、LoRA、排版工具与参考手册（PDF）存放在 Google Drive 的 `AniLab/` 目录中。

## 更多实测产出

<p align="center">
  <img src="assets/showcase/engine-strip.jpg" alt="Stylized Action Miyabi, Krea 2 Pulse Attractor, and ZZZ Cunning Hares MOSS Poster" width="100%">
</p>

## 目录结构

```text
VibeImage/
├── AGENTS.md                           # 协作与发布规范（默认调用 anilab-director）
├── README.md                           # 项目结构、排版展示与常用命令
├── assets/
│   └── showcase/                       # README 排版展示图（完整 PNG 与排版脚本存于 Drive）
├── .agents/
│   └── skills/                         # 项目级 Agent 技能（anilab-director、prompt-craft、anime-video-pipeline、character-reference-sheets、h3-prompt-writing）
├── notebooks/                          # Colab / ComfyUI 主力笔记本（与 Drive AniLab/Notebooks 1:1 对齐）
│   ├── anima.ipynb                     # Anima Base + LoRA
│   ├── moss.ipynb                      # MOSS-Image 无头批处理
│   ├── krea2.ipynb                     # Krea 2 Turbo 6-LoRA 双配方
│   └── h3_video.ipynb                  # MiniMax H3 视频工作流
├── scripts/                            # ModelScope API、抢卡、隧道与无头批跑/二修脚本
│   ├── run_modelscope_api.py           # ModelScope API-Inference 主力入口（文生图/二修/最多 6 公开 LoRA，0 CU）
│   ├── colab_gpu_grabber.sh            # Colab T4 抢卡与 0.00/hr 安全停机
│   ├── colab_ssh_tunnel.sh             # 官方 Colab SSH 端口转发隧道
│   ├── run_krea2_6lora.py              # Krea 2 Turbo 6-LoRA 双配方无头运行器
│   ├── run_moss.py                     # MOSS-Image SFT 无头运行器（T4 自动切 w4a8 + --lowvram，支持私有 Civitai LoRA）
│   ├── run_qwen_edit.py                # Qwen-Image-2.1-Turbo 原生无头二修器（T4 ~3m / 0.07 CU，支持最多 10 图参考）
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
│   └── index.html                      # AniLab Compare：纯前端离线模型对比画廊（Krea 2 / MOSS / Anima / Qwen）
└── tests/
    └── verify.py                       # 仓库结构、脚本、Notebook 与清单校验
```

## 资产位置（Google Drive: `AniLab/`）

- `Finals/` — 最终成图与海报
- `Generations/` — 过程出图、元数据 JSON 与 `workflow_api.json`
- `Notebooks/` — 与 `notebooks/` 1:1 对齐的 Colab 副本
- `Queue/` — 待处理队列
- `Docs/` — 导出的 PDF / HTML 流程手册
- `Tools/` — README 展示图排版工具（`make_readme_banner.py`）

## 常用命令

默认策略：**ModelScope 抽卡 → Colab T4 私有 LoRA `img2img` 洗画风**（阶段 1：`API-Inference` ~30s / 0 CU 抽构图排版与 Qwen 二修；阶段 2：满意底图交由 `run_moss.py` 在 **Colab `T4`** 上以 `denoise 0.4–0.5` 套 Drive 里的私有/Civitai LoRA 收尾，约 5 分钟 / `0.20 CU`）。

```bash
# 阶段 1) ModelScope API-Inference 免费抽卡与二修（0 CU，需先 export MODELSCOPE_API_TOKEN）
python3 scripts/run_modelscope_api.py --model openmoss/MOSS-Image-SFT --prompt-file prompt.txt --size 1152x1536 --seed 408612 --id ms_moss_demo
# 叠加魔搭社区公开 LoRA（最多 6 个）
python3 scripts/run_modelscope_api.py --model openmoss/MOSS-Image-SFT --prompt-file prompt.txt --size 1152x1536 --loras '{"violetzzzz/MOSS-SFT-void_0": 0.8}' --id ms_moss_lora
# Qwen-Image-2.1-Turbo 局部二修（建议显式传 --size 保持原比例）
python3 scripts/run_modelscope_api.py --model Qwen/Qwen-Image-2.1-Turbo --image-url "https://..." --prompt "Fix title text..." --size 1152x1536 --id ms_qwen_edit

# 阶段 2) Colab T4 — MOSS-Image SFT + 私有/Civitai LoRA（支持 txt2img 或 img2img 洗画风）
#   注：job JSON 中填入 input_image 与 denoise (0.4~0.5) 即可启用洗画风模式
bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-moss --retries 5 --interval 30
colab exec -s anilab-moss --timeout 900 --env ANILAB_JOB_FILE=/content/moss_job.json -f scripts/run_moss.py
bash scripts/colab_gpu_grabber.sh -s anilab-moss --stop

# 2) Colab T4 — Qwen-Image-2.1-Turbo 局部二修（~3 分钟 / 0.07 CU）
bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-qwen --retries 5 --interval 30
colab exec -s anilab-qwen --timeout 900 --env ANILAB_JOB_FILE=/content/qwen_edit_job.json -f scripts/run_qwen_edit.py
bash scripts/colab_gpu_grabber.sh -s anilab-qwen --stop

# 3) Colab T4 — Anima（默认 base）
bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-anima --retries 5 --interval 30
colab exec -s anilab-anima --timeout 600 --env ANILAB_PROFILE=base -f scripts/run_anima.py
bash scripts/colab_gpu_grabber.sh -s anilab-anima --stop

# 4) 本地打开模型对比画廊（拖入或选择 Generations/ 文件夹即可）
python3 -m http.server -d web 8080

# 5) 仓库自检
uv run tests/verify.py
```

## 鸣谢

本项目基于以下开源项目、模型权重与社区创作者的公开教程构建，特此感谢：

### 开源项目与工具
- [ComfyUI](https://github.com/Comfy-Org/ComfyUI) & [workflow_templates](https://github.com/Comfy-Org/workflow_templates) — 底层节点推理框架与原生工作流模板
- [google-colab-cli](https://github.com/googlecolab/google-colab-cli) — 官方 Google Colab 无头命令行工具
- [SuzumiyaAkizuki/ComfyUI-NewBie-LLM-Formatter](https://github.com/SuzumiyaAkizuki/ComfyUI-NewBie-LLM-Formatter) — `moss_prompt.py` 编译器与 MOSS Layout 节点支持
- [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) — `RealESRGAN_x4plus_anime_6B` 二次元超分模型

### B站 UP 主教程与提示词工程
- [Luxvanyu/prompt-craft](https://github.com/Luxvanyu/prompt-craft)（`v11.0` Director-First，已同步至 `.agents/skills/prompt-craft/`）— `lint.py` / `deliver_prompt.py` / `batch_deliver.py` / `frustum_preview.py` 门禁、`P1–P8` 交付自审、`V1–V6` 一票否决审图单、A/B/C/D 根因分诊、`health_check.py` 全量回归体检，以及 B站 MOSS 5-LoRA 配方参考
- **B站 Krea 2 二次元工作流拆解教程** — `01 PULSE ATTRACTOR` 与 `07 CRYSTALLINE UNFOLDING` 双配方及 6-LoRA 叠层思路来源（详见 [`data/lora/krea2/`](data/lora/krea2/)）

### 开源模型与社区 LoRA
- [circlestone-labs/Anima](https://huggingface.co/circlestone-labs/Anima)（`base v1.0` / `aesthetic v1.1` / `turbo v1.2b`）
- [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image)（`OpenMOSS-Team/MOSS-Image-SFT`）
- [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1)（`Qwen/Qwen-Image-2.1-Turbo` 原生二修与多图参考）
- [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2)（`Krea 2 Turbo`）
- [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3)（`notebooks/h3_video.ipynb`）
- Civitai 社区 LoRA 作者（具体模型 ID 与版本见 [`data/lora/moss/moss_loras_manifest.json`](data/lora/moss/moss_loras_manifest.json) 与 [`data/lora/krea2/krea2_loras_manifest.json`](data/lora/krea2/krea2_loras_manifest.json)）

> 模型权重与第三方代码均遵循其各自原始许可证（如 Anima 等存在特定使用限制，详见对应模型卡）。

