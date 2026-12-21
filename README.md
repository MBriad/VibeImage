# VibeImage / AniLab

Anima、Krea 2、MOSS 与 LoRA 创作工作台。项目代码与配置存放在本仓库，生成结果、模型权重与参考手册（PDF）存放在 Google Drive 的 `AniLab/` 目录中。

## 目录结构

```text
VibeImage/
├── AGENTS.md           # 协作与发布规范
├── notebooks/          # Colab / ComfyUI 笔记本
├── web/                # 前端工作台页面与静态资源
│   └── assets/         # 页面内置示意资源 (rain.svg)
├── src/                # 核心 Python 模块与本地监控服务
│   ├── anima_core.py
│   └── monitor_server.py
├── data/               # 画师预设与 LoRA 清单
│   ├── anima_artists.json
│   └── lora/
│       ├── krea2/
│       └── moss/
├── scripts/            # 启动器、SSH 隧道与文档生成脚本
└── tests/              # 自动化校验脚本
    ├── verify.py
    └── verify_monitor.py
```

## 资产位置（Google Drive: `AniLab/`）

- `Finals/` — 最终成图
- `Generations/` — 过程出图与 JSON
- `Notebooks/` — 同步到云端的 Notebook 副本
- `Queue/` — 待处理队列
- `Docs/` — 导出的 PDF / HTML 流程手册

## 常用命令

```bash
# 运行本地监控与工作台服务
python src/monitor_server.py

# 或在 Windows 下双击
scripts\Monitor.cmd

# 校验工作台与存储逻辑
uv run tests/verify.py
```
