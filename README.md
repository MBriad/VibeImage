<p align="center">
  <img src="assets/showcase/hero-banner.jpg" alt="VibeImage / AniLab — 多引擎二次元无头生成与精修工坊" width="100%">
</p>

# VibeImage / AniLab

中文 | [English](README.en.md)

## 项目介绍

**VibeImage / AniLab** 是一个面向二次元插画与视觉海报的无头生成、洗图与局部精修工作台，围绕 **3D 视锥预演 → MOSS-Image 一采 → Krea 2 / Anima 二采洗画风 → Qwen-Image-2.1 局部精修** 构建。

仓库提供统一零依赖前端入口 [`web/index.html`](web/index.html)（集 `3D 视锥摆姿`、`2D 布局画框`、`提示词终审锁`、`审图对比与画廊` 于一体）、跨平台 CLI 运行脚本（ModelScope + Colab T4），以及配套 Agent 技能（`anilab-director`、`prompt-craft`、`qwen-surgical-edit`）。

<p align="center">
  <img src="assets/showcase/engine-strip.jpg" alt="Anima 雅角色主视觉、Krea 2 Pulse Attractor、MOSS 狡兔屋双语海报" width="100%">
</p>

> 上图展示三套主力引擎代表作（左 → 右）：**Anima** 高对比角色主视觉（雅）、**Krea 2 Turbo 6-LoRA** 先锋光影构图（`01 PULSE ATTRACTOR`）、**MOSS-Image SFT 5-LoRA** 多角色双语排版海报（新艾利都 · 狡兔屋）。

## 工作流

```text
3D 视锥摆姿 (frustum_3d_moss.html / frustum_preview.py)
        │
        ▼
[Gate 1 · 强制人工停顿] 2D BBox 画框 + 完整提示词终审（web/index.html，双勾选解锁）
        │
        ▼
Stage 1 · ModelScope MOSS-Image-Base 一采出底图（0 Colab CU，~20s–2m）
        │
        ▼
[Gate 2 · 强制人工停顿] 200%–300% 全员手部审图，选定底图并配置 Stage 2 配方
        │
        ▼
Stage 2 · Colab T4 二采洗画风
   ├── Krea 2 6-LoRA img2img（推荐保手甜点：denoise=0.25）
   └── Anima Aesthetic img2img（免传大 LoRA，~2m）
        │
        ▼
Stage 3 · ModelScope Qwen-Image-2.1-Turbo 局部精修（0 CU）
   └── 小手（<120px）走 3× 局部放大裁切 + 高斯羽化无缝贴回
```

## 使用方式

### 1. 打开统一前端工坊（本地免打包）

直接双击打开 [`web/index.html`](web/index.html)，或启本地静态服务：

```bash
python3 -m http.server -d web 8080
```

- **`000 / 3D 视锥摆姿`**：拖拽 3D 人偶、调整焦距/俯仰与主光，导出 PNG 与 JSON。
- **`001 / 2D 布局画框`**：叠加 3D 透视底图，16px 网格吸附微调 `text` / `character` / `object` 框。
- **`002 / 提示词终审`**：核对全局与逐框提示词、4000 字上限及 `prompt-craft v11.0` 合规体检，双勾选后导出。
- **`003 / 审图与画廊`**：A/B 卷帘、200% 放大镜、`V1–V6` 清单、Stage 2 LoRA/重绘幅度（默认 `0.25 保手`）及 Stage 3 Qwen 精修指令模板。

### 2. CLI 生成与精修

```bash
# Stage 1：ModelScope 免费一采（需先 export MODELSCOPE_API_TOKEN）
python3 scripts/run_modelscope_api.py \
  --model openmoss/MOSS-Image-Base \
  --prompt-file prompt.txt \
  --size 1024x1536 \
  --seed 884921 \
  --id moss_stage1

# Stage 2A：Colab T4 跑 Krea 2 6-LoRA img2img（默认保手 denoise=0.25）
bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-krea2 --retries 5 --interval 30
colab exec -s anilab-krea2 --timeout 900 --env ANILAB_JOB_FILE=/content/krea2_job.json -f scripts/run_krea2_6lora.py
bash scripts/colab_gpu_grabber.sh -s anilab-krea2 --stop

# Stage 2B：Colab T4 跑 Anima Aesthetic img2img
bash scripts/colab_gpu_grabber.sh --gpus "T4" -s anilab-anima --retries 5 --interval 30
colab exec -s anilab-anima --timeout 600 --env ANILAB_PROFILE=aesthetic --env ANILAB_JOB_FILE=/content/anima_job.json -f scripts/run_anima.py
bash scripts/colab_gpu_grabber.sh -s anilab-anima --stop

# Stage 3：ModelScope Qwen-Image-2.1-Turbo 局部精修（0 CU）
python3 scripts/run_modelscope_api.py \
  --model Qwen/Qwen-Image-2.1-Turbo \
  --image-url "https://..." \
  --prompt "Fix hand to exactly 5 clean fingers..." \
  --size 1024x1536 \
  --id qwen_fix

# 仓库自检
uv run tests/verify.py
```

## 鸣谢

- [ComfyUI](https://github.com/Comfy-Org/ComfyUI) & [workflow_templates](https://github.com/Comfy-Org/workflow_templates) — 底层节点推理框架
- [google-colab-cli](https://github.com/googlecolab/google-colab-cli) — Google Colab 无头命令行工具
- [Luxvanyu/prompt-craft](https://github.com/Luxvanyu/prompt-craft) — `v11.0` 提示词门禁、3D Frustum 预演器与 `V1–V6` 审图体系
- [SuzumiyaAkizuki/ComfyUI-NewBie-LLM-Formatter](https://github.com/SuzumiyaAkizuki/ComfyUI-NewBie-LLM-Formatter) — MOSS 提示词与 Layout 编译支持
- [circlestone-labs/Anima](https://huggingface.co/circlestone-labs/Anima)、[Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image)、[Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2)、[Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1)、[Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3)
- Civitai 社区 LoRA 作者（具体模型与版本详见 [`data/lora/`](data/lora/)）
- B站 Krea 2 / MOSS 二次元工作流拆解教程作者
