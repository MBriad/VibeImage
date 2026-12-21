# /// script
# dependencies = ["pillow", "playwright", "pymupdf"]
# ///
"""Generate the 4-page A4 left-visual / right-text Krea 2 & MOSS LoRA + Prompt Field Guide PDF.

Matches AniLab's Anima-Prompt-Field-Guide.html editorial visual language:
warm paper ground, serif chapter headers, forest-green / rust accents,
left visual plate (SVG diagrams + verified render plates) paired with
right concise Chinese explanations and copyable English prompt keywords.
"""

from __future__ import annotations

import base64
import io
from pathlib import Path
import pymupdf as fitz
from PIL import Image
from playwright.sync_api import sync_playwright

ANILAB_ROOT = Path(r"d:\Users\MBri\Documents\Learn\04-illustration-and-animation\AniLab")
OUT_DIR = ANILAB_ROOT / "output" / "pdf"
OUT_HTML = OUT_DIR / "Krea2-MOSS-LoRA-Prompt-Field-Guide.html"
OUT_PDF = OUT_DIR / "Krea2-MOSS-LoRA-Prompt-Field-Guide.pdf"

SCRATCH = Path(r"C:\Users\MBri\.gemini\antigravity\brain\acbe51f3-6ea3-4896-88d3-347ada5a2abf\scratch")
PREVIEW_DIR = SCRATCH / "pdf_preview"

PLATES = {
    "moss_solo": SCRATCH / "moss_poster" / "moss_poster_142857.png",
    "moss_zzz_base": SCRATCH / "moss_poster_zzz" / "moss_zzz_142857.png",
    "moss_zzz_5lora": SCRATCH / "moss_poster_zzz" / "moss_zzz_5lora_142857.png",
    "moss_zzz_overlay": SCRATCH / "moss_poster_zzz" / "overlay_check.png",
    "krea2_v3": SCRATCH / "krea2_zzz" / "krea2_youneedanewname_v3_142857.png",
    "krea2_uwu": SCRATCH / "krea2_zzz" / "krea2_yunmiyun_uwu_v2_142857.png",
    "bili_01": SCRATCH / "pdf_plates" / "bili_01_pulse.jpg",
    "bili_07": SCRATCH / "pdf_plates" / "bili_07_crystal.jpg",
}


def b64_img(path: Path, max_w: int = 560, quality: int = 86) -> str:
    im = Image.open(path).convert("RGB")
    if im.width > max_w:
        h = max(1, round(im.height * (max_w / im.width)))
        im = im.resize((max_w, h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def build_html() -> str:
    imgs = {k: b64_img(p, max_w=540) for k, p in PLATES.items()}
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Krea 2 &amp; MOSS LoRA 与提示词实战手册</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#e6e5df;color:#262722;font:14px/1.55 "Segoe UI","Microsoft YaHei",sans-serif;--paper:#faf9f5;--line:#d5d3c9;--green:#276552;--rust:#a15236;--navy:#1b3248;--serif:Georgia,STZhongsong,"Songti SC","Noto Serif CJK SC",SimSun,serif}}
main{{width:min(940px,100% - 36px);margin:auto}}
.leaf{{margin:18px auto;padding:32px 42px 20px;background:var(--paper)}}
.chapterline{{display:flex;align-items:baseline;gap:14px;padding-bottom:8px;border-bottom:2px solid #262722}}
.chapterline>span{{font:28px Georgia,serif;color:var(--rust)}}
h2{{margin:0;font:400 24px/1.2 var(--serif);color:#23241e}}
.chapterline small{{margin-left:auto;font:600 10.5px "Segoe UI",sans-serif;letter-spacing:.14em;color:#686c63}}
.subtitle{{margin:8px 0 4px;color:#5b5e57;font-size:12.8px}}
.entry{{display:grid;grid-template-columns:28% minmax(0,1fr);gap:3.6%;align-items:center;padding:12px 0;border-bottom:1px solid var(--line)}}
.entry:last-of-type{{border-bottom:none}}
.art{{width:100%;min-width:0}}
.plate{{display:block;width:100%;height:auto;border-radius:3px}}
.plate text{{font-family:Consolas,"Segoe UI",sans-serif;letter-spacing:.01em}}
.photo-box{{background:#162426;border:1px solid #c9c7bc;border-radius:3px;padding:4px}}
.photo-box img{{display:block;width:100%;height:auto;border-radius:2px}}
.photo-cap{{font:600 9.5px/1.3 Consolas,"Microsoft YaHei",sans-serif;color:#cbd8d4;text-align:center;padding:4px 2px 1px}}
.trio-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:4px;background:#162426;padding:5px;border-radius:3px}}
.trio-grid figure{{margin:0}}
.trio-grid img{{display:block;width:100%;aspect-ratio:3/4;object-fit:cover;border-radius:2px}}
.trio-grid figcaption{{font:600 8.5px/1.25 Consolas,"Microsoft YaHei",sans-serif;color:#dbe6e3;text-align:center;margin-top:3px}}
.ab-grid{{display:grid;grid-template-columns:1fr 1fr;gap:5px;background:#162426;padding:5px;border-radius:3px}}
.ab-grid figure{{margin:0}}
.ab-grid img{{display:block;width:100%;aspect-ratio:3/4;object-fit:cover;border-radius:2px}}
.ab-grid figcaption{{font:600 8.5px/1.25 Consolas,"Microsoft YaHei",sans-serif;color:#dbe6e3;text-align:center;margin-top:3px}}
.copy{{min-width:0}}
.tag-head{{font:700 10.5px/1.35 "Segoe UI","Microsoft YaHei",sans-serif;letter-spacing:.08em;color:var(--green);margin-bottom:3px}}
.entry:nth-of-type(even) .tag-head{{color:var(--rust)}}
h3{{margin:0 0 6px;font:400 18px/1.28 var(--serif);color:#23241e}}
.desc{{margin:0 0 6px;font-size:12.6px;line-height:1.54;color:#34362f}}
.desc b{{color:#1e201b}}
.kw-row{{display:flex;flex-wrap:wrap;gap:4px;margin-top:5px}}
.kw{{display:inline-block;padding:1.5px 6px;border-radius:3px;background:#edf3ef;border:1px solid #d4e2da;color:#165446;font:10.8px/1.35 Consolas,monospace}}
.kw.warn{{background:#f9efe9;border-color:#e8cfc2;color:#8e4126}}
.wide{{padding:10px 0 2px}}
.wide h4{{margin:0 0 6px;font:700 11.5px/1.35 "Microsoft YaHei",sans-serif;letter-spacing:.06em;color:#3a3d35}}
table{{width:100%;border-collapse:collapse;font-size:11.2px;line-height:1.42}}
th,td{{padding:5.5px 7.5px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}
th{{font-weight:700;color:#3d4039;border-top:1.5px solid #9f9d91;border-bottom:1px solid #9f9d91;background:#f2f0e8}}
td.en{{font-family:Consolas,monospace;font-size:10.6px;color:#145648;line-height:1.45}}
td.cn-name{{font-weight:700;color:#262722;white-space:nowrap}}
td.cn-note{{color:#4a4d45}}
.tip-box{{margin:9px 0 3px;padding:7px 11px;border-left:3px solid var(--rust);background:#f4f2eb;font-size:11.4px;line-height:1.48;color:#3f413a}}
.tip-box code{{font:10.8px Consolas,monospace;color:#8e4126}}
.pblock{{margin:5px 0 8px;padding:8px 11px;background:#f4f3ee;border:1px solid #d5d3c9;border-left:3px solid var(--green);border-radius:3px;font:10.5px/1.44 Consolas,monospace;color:#17473c;white-space:pre-wrap;overflow-wrap:anywhere}}
.folio{{margin-top:11px;border-top:1px solid var(--line);padding-top:7px;font:600 10px Georgia,serif;letter-spacing:.14em;color:#686c63;display:flex;justify-content:space-between}}
@media print{{
  @page{{size:A4;margin:10.5mm 11.5mm}}
  body{{background:white;font-size:8.9pt;line-height:1.46}}
  main{{width:100%}}
  .leaf{{margin:0;padding:0;background:white;break-before:page}}
  .leaf:first-child{{break-before:auto}}
  .entry{{grid-template-columns:28.5% minmax(0,1fr);gap:3.2%;padding:7.5px 0;break-inside:avoid}}
  .plate,.photo-box,.trio-grid,.ab-grid,.kw,.tip-box,th,.pblock{{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
  .chapterline>span{{font-size:19pt}}
  h2{{font-size:17.5pt}}
  h3{{font-size:12pt;margin-bottom:4px}}
  .subtitle{{font-size:8.4pt;margin:6px 0 3px}}
  .desc{{font-size:8.3pt;line-height:1.46;margin-bottom:4px}}
  .kw{{font-size:7.1pt;padding:1px 5px}}
  .wide{{padding:6px 0 2px;break-inside:avoid}}
  th,td{{font-size:7.6pt;padding:4px 5.8px}}
  td.en{{font-size:7.2pt}}
  .tip-box{{font-size:7.5pt;padding:5.5px 9px;margin:7px 0 2px}}
  .pblock{{padding:6.5px 9px;margin:4px 0 6px;font-size:7.2pt;line-height:1.38}}
  .folio{{margin-top:8px;padding-top:5px;font-size:7.2pt}}
}}
</style>
</head>
<body>
<main>

<!-- PAGE 1: THREE-MODEL ROUTING & BENCHMARK -->
<section class="leaf">
  <div class="chapterline">
    <span>01</span>
    <h2>三大引擎选型与实测横评</h2>
    <small>ANIMA · MOSS · KREA 2 ROUTING</small>
  </div>
  <p class="subtitle">先定画面核心诉求（精确排版 / 极速视觉冲击 / 轻量画师混搭），再选对应底模与提示词形态。</p>

  <div class="entry">
    <div class="art">
      <svg class="plate" width="260" height="218" viewBox="0 0 260 218" xmlns="http://www.w3.org/2000/svg">
        <defs><linearGradient id="p1g" x2="1" y2="1"><stop stop-color="#223b3c"/><stop offset="1" stop-color="#122124"/></linearGradient></defs>
        <rect width="260" height="218" fill="url(#p1g)" rx="3"/>
        <text x="130" y="23" fill="#b7cbc6" text-anchor="middle" font-size="9.5" font-weight="700">ENGINE SELECTION MATRIX (L4 22G)</text>
        <rect x="14" y="38" width="232" height="46" rx="3" fill="#1b3033" stroke="#99d9bd" stroke-width="1.3"/>
        <text x="24" y="56" fill="#99d9bd" font-size="10.5" font-weight="700">MOSS-Image SFT INT8 (14.4G)</text>
        <text x="24" y="73" fill="#dbe7e4" font-size="7.8">Layout bbox · 30步 · 精确文字与多角色排版</text>
        <rect x="14" y="94" width="232" height="46" rx="3" fill="#2c2420" stroke="#ffc483" stroke-width="1.5"/>
        <text x="24" y="112" fill="#ffc483" font-size="10.5" font-weight="700">Krea 2 Turbo INT8 (17.3G)</text>
        <text x="24" y="129" fill="#f7eedf" font-size="8.4">6-11段长英文 · 8-12 steps · 极速流光/动感商业插画</text>
        <rect x="14" y="150" width="232" height="46" rx="3" fill="#1c2736" stroke="#8fb8e8" stroke-width="1.2"/>
        <text x="24" y="168" fill="#8fb8e8" font-size="10.5" font-weight="700">Anima Base v1.0 (5.3G · T4)</text>
        <text x="24" y="185" fill="#d9e4f2" font-size="8.4">Tag+2句NL · 30 steps · @画师加权混搭与轻量出图</text>
      </svg>
    </div>
    <div class="copy">
      <div class="tag-head">引擎分工</div>
      <h3>不要拿同一套写法硬套三台机器</h3>
      <p class="desc"><b>MOSS</b> 强在官方像素 <code>bbox</code> 空间锁死与中英文海报文字渲染；<b>Krea 2</b> 强在 4B Qwen3-VL 长段落理解与 8–12 步极速光影表现；<b>Anima</b> 强在 T4 轻量快跑与 <code>(@artist:weight)</code> 画师混合。</p>
      <div class="kw-row">
        <span class="kw">MOSS: Layout + 30步</span>
        <span class="kw">Krea 2: 长段 + 8-12步</span>
        <span class="kw warn">切大模型前必调 POST /free</span>
      </div>
    </div>
  </div>

  <div class="entry">
    <div class="art">
      <div class="trio-grid">
        <figure><img src="{imgs['moss_zzz_5lora']}" alt="MOSS 5-LoRA"><figcaption>MOSS+5LoRA<br>flat 0.503</figcaption></figure>
        <figure><img src="{imgs['krea2_uwu']}" alt="Krea2 UWU v2"><figcaption>Krea2 UWU v2<br>8步 · 50s</figcaption></figure>
        <figure><img src="{imgs['krea2_v3']}" alt="Krea2 Anime v3"><figcaption>Krea2 v3.0<br>nw 0.008</figcaption></figure>
      </div>
    </div>
    <div class="copy">
      <div class="tag-head">同种子实测对照 (seed 142857 · 1056×1408)</div>
      <h3>妄想天使三小只三方横评结论</h3>
      <p class="desc">同题材同画幅实测：<b>MOSS + 5-LoRA</b> 的画册肌理最厚实（<code>flat 0.503</code>）、原设最准且 5 处文字像素级不碰人物；<b>Krea2 UWU v2.0</b> 仅 8 步无框也落齐 5 处文字并给出带鞋强透视全身；<b>Krea2-Anime v3.0</b> 曝光最克制（<code>nw 0.008</code>），适合清透立绘，但无框时容易裁掉顶角小字。</p>
      <div class="kw-row">
        <span class="kw">海报/多格 → MOSS</span>
        <span class="kw">动态主视觉 → Krea2 UWU</span>
        <span class="kw">柔和赛璐璐 → Krea2 v3</span>
      </div>
    </div>
  </div>

  <div class="wide">
    <h4>Colab L4 实测基线参数速查（零自定义节点原生 ComfyUI）</h4>
    <table>
      <thead><tr><th>模型栈</th><th>扩散权重 + 文本编码器 + VAE</th><th>采样器 / 步数 / CFG</th><th>负向处理</th><th>单张实测耗时</th></tr></thead>
      <tbody>
        <tr><td class="cn-name">MOSS SFT INT8</td><td class="en">moss_image_sft_int8_convrot (5.0G)<br>qwen3.5_9b_int8_convrot (9.1G) + flux2-vae</td><td class="en">euler / sgm_uniform<br>30 steps · CFG 3.0 · SLG=22</td><td class="cn-note">留空 <code>""</code>（靠正文与 SLG 控图）</td><td class="en">70–74s (0.11–0.16 CU)</td></tr>
        <tr><td class="cn-name">Krea 2 Turbo</td><td class="en">krea2_turbo / anime_v3 / uwu_v2 INT8 (12.6G)<br>qwen3vl_4b_int8_convrot (4.5G) + qwen_vae</td><td class="en">er_sde 或 euler / simple<br>8–12 steps · CFG 1.0</td><td class="cn-note">单阶用 <code>ConditioningZeroOut</code>；浅色防3D可加显式负向</td><td class="en">50–80s (含冷加载)</td></tr>
        <tr><td class="cn-name">Anima Base v1.0</td><td class="en">anima-base-v1.0 (T4 15G 即可)<br>qwen_3_06b_base + qwen_image_vae</td><td class="en">euler 或 er_sde / simple<br>30 steps · CFG 4.0</td><td class="cn-note">完整负向（含耳垂/斜影防崩词）</td><td class="en">52–68s (T4)</td></tr>
      </tbody>
    </table>
    <div class="tip-box"><b>显存换档铁律：</b>在 22 GiB L4 上连续切换两款 13 GiB Krea 2 或 MOSS 底模时，两次出图之间务必发送 <code>POST /free {{"unload_models":true,"free_memory":true}}</code> 彻底清显存，实测全程零 OOM。</div>
  </div>
  <div class="folio"><span>ANILAB FIELD GUIDE · KREA 2 &amp; MOSS</span><span>01 / 04</span></div>
</section>

<!-- PAGE 2: KREA 2 LORA STACKING & TWO-STAGE PIPELINE -->
<section class="leaf">
  <div class="chapterline">
    <span>02</span>
    <h2>Krea 2 六层 LoRA 叠层与两阶精炼</h2>
    <small>KREA 2 LORA STACKING &amp; PIPELINE</small>
  </div>
  <p class="subtitle">拆解高阶二次元 Krea 2 配方：如何把 6 个画风 LoRA 叠到总重 2.85–3.10 而不炸图，以及何时启用 ×1.2 二阶精炼。</p>

  <div class="entry">
    <div class="art">
      <svg class="plate" width="260" height="224" viewBox="0 0 260 224" xmlns="http://www.w3.org/2000/svg">
        <defs><linearGradient id="p2g" x2="1" y2="1"><stop stop-color="#1e2d3b"/><stop offset="1" stop-color="#111a24"/></linearGradient></defs>
        <rect width="260" height="224" fill="url(#p2g)" rx="3"/>
        <text x="130" y="21" fill="#a8c7e0" text-anchor="middle" font-size="9.2" font-weight="700">6-LORA LAYERED WEIGHT STACK</text>
        <text x="14" y="42" fill="#ffc483" font-size="8.2" font-weight="700">LAYER 1 · 构图与主画风骨架 (0.55-0.80)</text>
        <text x="14" y="58" fill="#e8edf5" font-size="8.2">z3zz4-k2-4 5000</text>
        <rect x="118" y="49" width="110" height="10" rx="2" fill="#2a3d52"/><rect x="118" y="49" width="88" height="10" rx="2" fill="#f06446"/>
        <text x="234" y="57" fill="#ffd166" font-size="8">0.80</text>
        <text x="14" y="75" fill="#e8edf5" font-size="8.2">si_(wooupp)</text>
        <rect x="118" y="66" width="110" height="10" rx="2" fill="#2a3d52"/><rect x="118" y="66" width="66" height="10" rx="2" fill="#f06446"/>
        <text x="234" y="74" fill="#ffd166" font-size="8">0.60</text>
        <text x="14" y="99" fill="#99d9bd" font-size="8.2" font-weight="700">LAYER 2 · 商业构图与氛围桥梁 (0.50)</text>
        <text x="14" y="115" fill="#e8edf5" font-size="8.2">KREA_MIDJ_1</text>
        <rect x="118" y="106" width="110" height="10" rx="2" fill="#2a3d52"/><rect x="118" y="106" width="55" height="10" rx="2" fill="#38c172"/>
        <text x="234" y="114" fill="#99d9bd" font-size="8">0.50</text>
        <text x="14" y="139" fill="#8fb8e8" font-size="8.2" font-weight="700">LAYER 3 · 笔触/光效/细腻润色 (0.40)</text>
        <text x="14" y="155" fill="#e8edf5" font-size="8.2">wlop 4000 (w10p)</text>
        <rect x="118" y="146" width="110" height="10" rx="2" fill="#2a3d52"/><rect x="118" y="146" width="44" height="10" rx="2" fill="#5aa9fa"/>
        <text x="234" y="154" fill="#b7d7f7" font-size="8">0.40</text>
        <text x="14" y="172" fill="#e8edf5" font-size="8.2">light / LightSlider</text>
        <rect x="118" y="163" width="110" height="10" rx="2" fill="#2a3d52"/><rect x="118" y="163" width="44" height="10" rx="2" fill="#5aa9fa"/>
        <text x="234" y="171" fill="#b7d7f7" font-size="8">0.40</text>
        <text x="14" y="189" fill="#e8edf5" font-size="8.2">Krea2Rella 8000</text>
        <rect x="118" y="180" width="110" height="10" rx="2" fill="#2a3d52"/><rect x="118" y="180" width="44" height="10" rx="2" fill="#5aa9fa"/>
        <text x="234" y="188" fill="#b7d7f7" font-size="8">0.40</text>
        <text x="130" y="211" fill="#a8c7e0" text-anchor="middle" font-size="8.1">Total 2.85–3.10 · 三层错位职责避免过曝</text>
      </svg>
    </div>
    <div class="copy">
      <div class="tag-head">多 LoRA 不炸图的核心技巧</div>
      <h3>按「骨架 → 桥梁 → 润色」三层阶梯配权</h3>
      <p class="desc">把 6 个 LoRA 叠在一起仍能保持线条锐利，秘密不是平均分配，而是<b>职责正交 + 阶梯降权</b>：① 选 1–2 个定二次元脸型与构成骨架的主画风（<code>0.55–0.80</code>）；② 用 1 个 <code>0.50</code> 级商业审美桥梁（<code>KREA_MIDJ_1</code>）把二次元拉向电影/海报级构图；③ 其余光影、丝绸高光与细腻色彩（<code>wlop</code>、<code>light</code>、<code>Rella</code>）统一压到 <code>0.40</code> 只做润色，绝不抢主线。</p>
      <div class="kw-row">
        <span class="kw">触发词: w10p</span>
        <span class="kw">主画风 0.60-0.80</span>
        <span class="kw">润色层 ≤ 0.40</span>
        <span class="kw warn">禁用多个高权重同类画风硬叠</span>
      </div>
    </div>
  </div>

  <div class="entry">
    <div class="art">
      <svg class="plate" width="260" height="196" viewBox="0 0 260 196" xmlns="http://www.w3.org/2000/svg">
        <defs><linearGradient id="p2g2" x2="1" y2="1"><stop stop-color="#284643"/><stop offset="1" stop-color="#132526"/></linearGradient></defs>
        <rect width="260" height="196" fill="url(#p2g2)" rx="3"/>
        <text x="130" y="21" fill="#b7cbc6" text-anchor="middle" font-size="9.2" font-weight="700">SINGLE-PASS vs 2-STAGE LATENT</text>
        <rect x="14" y="34" width="232" height="54" rx="3" fill="#1c3534" stroke="#99d9bd" stroke-width="1.3"/>
        <text x="24" y="51" fill="#99d9bd" font-size="9.5" font-weight="700">模式 A · 原生单阶直出（暗底流光）</text>
        <text x="24" y="67" fill="#e4efec" font-size="8.2">1920×1080 · er_sde/simple · 12步 · CFG 1.0</text>
        <text x="24" y="80" fill="#b7cbc6" font-size="7.8">ZeroOut 条件零化 · 速度快、光轨顺滑无重影</text>
        <rect x="14" y="100" width="232" height="82" rx="3" fill="#322721" stroke="#ffc483" stroke-width="1.4"/>
        <text x="24" y="117" fill="#ffc483" font-size="9.5" font-weight="700">模式 B · ×1.2 Latent 二阶精炼（亮底高密）</text>
        <text x="24" y="134" fill="#faf4df" font-size="8.2">① 1920×1088 · er_sde/simple · 12步定大构图</text>
        <text x="24" y="150" fill="#faf4df" font-size="8.2">② ×1.2 Latent (2304×1304) 放大潜空间</text>
        <text x="24" y="166" fill="#ffc483" font-size="8.2">③ euler · 8步 · denoise 0.4 + 显式反 3D 负向</text>
      </svg>
    </div>
    <div class="copy">
      <div class="tag-head">采样器与二阶超分取舍</div>
      <h3>用 <code>er_sde 12步</code> 打骨架，<code>euler 0.4</code> 磨微细节</h3>
      <p class="desc"><b>单阶直出</b>适合深色背景与粒子光轨（如《星轨流形》）：12 步 <code>er_sde/simple</code> 已经能拉出极稳的层次与负空间；<b>二阶精炼</b>适合亮白背景、高频发丝、透明碎玻璃与服装褶皱（如《晶羽解构舞台》）：把潜空间微扩 <code>×1.2</code> 后用 <code>euler</code> 以 <code>denoise 0.4</code> 精修 8 步，既补足微结构锐度又不会跑偏大构图，并搭配显式反 3D 负向防止高密材质变塑料 CG。</p>
      <div class="kw-row">
        <span class="kw">一阶: er_sde / 12 steps</span>
        <span class="kw">二阶: euler / 8 steps / denoise 0.4</span>
        <span class="kw">倍率: ×1.2 Latent</span>
      </div>
    </div>
  </div>

  <div class="wide">
    <h4>已同步到本地 <code>AniLab/lora/krea2/</code> 的 6 款 Krea 2 LoRA 清单（均已校验 <code>.safetensors</code> 文件头）</h4>
    <table>
      <thead><tr><th>本地文件名</th><th>原配方名称</th><th>星轨 / 晶羽强度</th><th>核心职责与说明</th></tr></thead>
      <tbody>
        <tr><td class="en">01_krea2_si_wooupp_2500.safetensors</td><td class="en">si_(wooupp)</td><td class="en">0.60 / 0.60</td><td class="cn-note">主二次元人物线稿、清透五官与现代插画笔触（218 MB）</td></tr>
        <tr><td class="en">02_krea2_z3zz4_k2_4_st5000.safetensors</td><td class="en">z3zz4-k2-4 5000</td><td class="en">0.55 / 0.80</td><td class="cn-note">先锋构成、晶羽/几何图形张力；亮底高密构图提至 0.80（448 MB）</td></tr>
        <tr><td class="en">03_krea2_KREA_MIDJ_1.safetensors</td><td class="en">KREA_MIDJ_1</td><td class="en">0.50 / 0.50</td><td class="cn-note">Midjourney 商业级构图平衡与氛围统一桥梁（218 MB）</td></tr>
        <tr><td class="en">04_krea2_wlop_st4000.safetensors</td><td class="en">wlop 4000</td><td class="en">0.40 / 0.40</td><td class="cn-note">丝绸反光、空气光晕与戏剧边缘光；需保留触发词 <code>w10p</code>（224 MB）</td></tr>
        <tr><td class="en">05_krea2_light_slider_loraholic.safetensors</td><td class="en">light 2000 (替代)</td><td class="en">0.40 / 0.40</td><td class="cn-note">原 <code>light 2000</code> 未公开索引，已配置 Civitai 实测光影滑块替代（13.7 MB）</td></tr>
        <tr><td class="en">06_krea2_Rella_st8000.safetensors</td><td class="en">Krea2Rella 8000</td><td class="en">0.40 / 0.40</td><td class="cn-note">透明丝带、精致发丝配色层次与商业宣发插画质感（224 MB）</td></tr>
      </tbody>
    </table>
  </div>
  <div class="folio"><span>ANILAB FIELD GUIDE · KREA 2 &amp; MOSS</span><span>02 / 04</span></div>
</section>

<!-- PAGE 3: KREA 2 MODULAR PROMPT ENGINEERING -->
<section class="leaf">
  <div class="chapterline">
    <span>03</span>
    <h2>Krea 2 模块化长段 Prompt 工程</h2>
    <small>MODULAR PROSE &amp; GUARDRAILS</small>
  </div>
  <p class="subtitle">复盘两份公开标杆长提示词（437 词与 592 词）：Krea 2 吃透长段自然语言的关键，是把画面拆成彼此不打架的 6–11 个职责模块。</p>

  <div class="entry">
    <div class="art">
      <div class="photo-box">
        <img src="{imgs['bili_01']}" alt="01 星轨流形">
        <div class="photo-cap">01 星轨流形 · 437 Words · 1920×1080</div>
      </div>
    </div>
    <div class="copy">
      <div class="tag-head">案例一 · 空间占比 + 流场力学 + 四级发光排序</div>
      <h3>用物理流场和「留白地盘」取代空洞形容词</h3>
      <p class="desc"><b>01 主体与负空间</b>先锁死单人占比（<code>roughly one third</code>）与安静深黑留白区（<code>upper-left and far-left</code>）；<b>02–04 流场与遮罩</b>借桑基图/轨道力学设一个胸前无形引力点，规定光带「绕过脸、在肩手汇合、向右侧分叉」，并明确只有下摆和外发丝做透明数据遮罩，脸/眼/手保持实心锐利；<b>05 发光排序</b>直接给模型排优先级：<code>face first → major flow bands second → circular nodes third → micro-details last</code>。</p>
      <div class="kw-row">
        <span class="kw">occupying roughly one third</span>
        <span class="kw">curve around without touching face</span>
        <span class="kw">face first, major bands second</span>
      </div>
    </div>
  </div>

  <div class="entry">
    <div class="art">
      <div class="photo-box">
        <img src="{imgs['bili_07']}" alt="07 晶羽解构舞台">
        <div class="photo-cap">07 晶羽解构舞台 · 592 Words · 2304×1304</div>
      </div>
    </div>
    <div class="copy">
      <div class="tag-head">案例二 · 原创角色锁死 + 羽翼解绑 + 白底分色</div>
      <h3>浅色高密图不糊、不串角、不长真翅膀的四招</h3>
      <p class="desc">① <b>防原创角色被强先验吞掉</b>：用极具体细节（<code>black double-bar clip resembling an equals sign on her left temple</code>）并声明 <code>without converting her into another established character</code>；② <b>非生物羽翼解绑</b>：明写 <code>detached accessories and environmental forms rather than literal biological wings</code>；③ <b>白发融进白底</b>：靠 <code>graphite shadows, cobalt edge light</code> 切出边界；④ <b>护栏收尾</b>：最后一段集中列「零可读文字（用抽象线/点替代）+ 不换发色瞳色 + 不加多余角色」。</p>
      <div class="kw-row">
        <span class="kw">detached accessories, not biological wings</span>
        <span class="kw">graphite shadows + cobalt rim</span>
        <span class="kw warn">abstract bars &amp; rings instead of letters</span>
      </div>
    </div>
  </div>

  <div class="wide">
    <h4>可复用 Krea 2 六段式长提示词骨架（融合 <code>prompt-craft</code> 七维 + 上述两案精华）</h4>
    <div class="pblock">[01 SUBJECT &amp; NEGATIVE SPACE] Create a wide 16:9 anime key visual featuring ONE character positioned slightly right of center, occupying roughly one third of the frame. Reserve broad quiet negative space on the opposite upper corner; keep face, eyes, and hands unobstructed.
[02 CHARACTER ANCHORS] Specify exact hair silhouette, eye color, 1 signature accessory with left/right placement, and modest/exact clothing layers. Preserve this design without converting into another established character.
[03 STRUCTURAL FLOW / STAGE] Define one physical directional flow (orbital streams / diagonal unfolding panels) entering from one edge, framing—never covering—the face, and expanding toward the far edge. State detached forms explicitly as environmental structures, not biological wings.
[04 VALUE &amp; RESTRAINED PALETTE] Lock dominant ground tone + 2–3 core pigment colors + 1 tiny accent (&lt;10%). For pale hair on pale backgrounds, separate edges with graphite shadows and cool cobalt rim light.
[05 LIGHT &amp; VISUAL HIERARCHY] State single light direction, soft facial illumination, and strict priority: face first, primary silhouette/flow second, secondary graphic nodes third, micro-details last.
[06 CLEAN GUARDRAILS] Zero readable text (use abstract lines, blank bars, dots, and rings instead of letters—or wrap exact poster text in "QUOTES"). One anatomically coherent figure, five distinct fingers per visible hand, no random smoke, no logos, no duplicate characters.</div>
    <div class="tip-box"><b>Krea 2 文字开关铁律：</b>不要文字时必须写「用抽象几何线/点替代字母」（纯写 <code>no text</code> 容易失效）；需要精确海报文字时，则像 Krea 2 官方规则那样把字面内容用英文双引号 <code>"ANGELS OF DELUSION"</code> 包起来并指定安静留白落位。</div>
  </div>
  <div class="folio"><span>ANILAB FIELD GUIDE · KREA 2 &amp; MOSS</span><span>03 / 04</span></div>
</section>

<!-- PAGE 4: MOSS 5-LORA & ANTI-BLEEDING POSTER CRAFT -->
<section class="leaf">
  <div class="chapterline">
    <span>04</span>
    <h2>MOSS 5-LoRA 与防串色海报实战</h2>
    <small>MOSS LAYOUT &amp; 5-LORA</small>
  </div>
  <p class="subtitle">结合 <code>prompt-craft</code> 的 14 道关与我们本机已落地的 L4 实测：如何把 MOSS 的像素级排版优势与画册级 5-LoRA 质感合二为一。</p>

  <div class="entry">
    <div class="art">
      <div class="ab-grid">
        <figure><img src="{imgs['moss_zzz_base']}" alt="MOSS Zero-LoRA"><figcaption>无 LoRA 基线<br>flat 0.714</figcaption></figure>
        <figure><img src="{imgs['moss_zzz_5lora']}" alt="MOSS 5-LoRA"><figcaption>5-LoRA 叠加<br>flat 0.503</figcaption></figure>
      </div>
    </div>
    <div class="copy">
      <div class="tag-head">MOSS 5-LoRA 实测升级（同种子 142857）</div>
      <h3>仅增 2 秒耗时，把平涂海报抬升到画册级质感</h3>
      <p class="desc">串联 5 个 <code>LoraLoaderModelOnly</code>（全部纯 DiT 权重，零未匹配键告警）：<b>detail tweaker sft (0.60)</b> + <b>quality textslider sft (0.40)</b> + <b>梦幻柔光 nai5其五 (0.20)</b> + <b>油画厚涂 nai5其三 (0.20)</b> + <b>LzzyHale v1.1 (0.90)</b>。实测推理仅从 <code>72.1s → 74.1s</code>，<code>flat</code> 平涂占比直降 <code>-0.211</code>，过曝 <code>nw</code> 降至 <code>0.037</code>，纸底多出精致硬投影，且 5 处中英文字丝毫不糊。</p>
      <div class="kw-row">
        <span class="kw">SFT 底模配 SFT 滑块</span>
        <span class="kw">LoraLoaderModelOnly 串联</span>
        <span class="kw">总耗时 +2.0s</span>
      </div>
    </div>
  </div>

  <div class="entry">
    <div class="art">
      <div class="ab-grid">
        <figure><img src="{imgs['moss_solo']}" alt="雨幕观象"><figcaption>单人海报 01<br>nw 0.0005</figcaption></figure>
        <figure><img src="{imgs['moss_zzz_overlay']}" alt="叠框核验"><figcaption>16px 间距叠框<br>5/5 零错字</figcaption></figure>
      </div>
    </div>
    <div class="copy">
      <div class="tag-head">prompt-craft 海报防崩四铁律</div>
      <h3>16px 角色间隔防串色，一处文字一个独立框</h3>
      <p class="desc">① <b>多角色零 <code>trait bleeding</code></b>：角色框彼此留出至少 <code>16px</code> 净间距、每人框内清点双手、绝不在 <code>summary</code> 里全局广播服饰；② <b>文字独立拆框</b>：主标、中文字标、页眉日期各占独立 <code>text</code> 框，严禁合并成全图大框；③ <b>中文定制字形</b>：禁写裸 <code>Songti/Heiti</code>，直接描写笔画（如极细横线配菱形针锋衬脚）；④ <b>先测再发</b>：先跑 <code>lint.py</code> + <code>preview.py</code> 查重叠，再交 L4。</p>
      <div class="kw-row">
        <span class="kw">16px 角色框间距</span>
        <span class="kw">text 独立拆框</span>
        <span class="kw">禁止 #HEX 写进正文</span>
        <span class="kw warn">probe.py 盯紧 nw &amp; flat</span>
      </div>
    </div>
  </div>

  <div class="wide">
    <h4>AniLab 本地监测台与 <code>prompt-craft</code> 闭环工具链速查</h4>
    <table>
      <thead><tr><th>阶段</th><th>入口文件 / 命令</th><th>作用与本地零算力守门点</th></tr></thead>
      <tbody>
        <tr><td class="cn-name">起草与审稿</td><td class="en">lint.py draft.json [--swap]<br>preview.py draft.json --out layout.png</td><td class="cn-note">过 14 道关（0 FAIL）并目视检查文字与人物框是否碰撞，零 GPU 成本。</td></tr>
        <tr><td class="cn-name">官方编译</td><td class="en">compile_prompt.py draft.json --output out.txt<br>translate.py draft.json --target krea2</td><td class="cn-note">MOSS 输出单行 <code>abs_centralized / yxyx</code> JSON；Krea 2 转长段后补全引号文案。</td></tr>
        <tr><td class="cn-name">云端跑图</td><td class="en">Monitor.cmd (127.0.0.1:18761)<br>colab_ssh_tunnel.sh --setup-moss --with-moss-loras</td><td class="cn-note">本地监测余额/费率/VRAM、可选加载 NewBie 画布，Colab 端直下 LoRA 后自动删密钥并 3 次重试停机验 <code>0.00/hr</code>。</td></tr>
        <tr><td class="cn-name">量化复盘</td><td class="en">probe.py out.png<br>verify.py ref.png out.png --tag ab</td><td class="cn-note">核对明度五档、<code>nw</code>（防死白）、<code>flat</code>（防塑料平涂）与 6×6 色差热图，只改失真那一句，绝不整篇推倒重写。</td></tr>
      </tbody>
    </table>
  </div>
  <div class="folio"><span>ANILAB FIELD GUIDE · KREA 2 &amp; MOSS</span><span>04 / 04</span></div>
</section>

</main>
</body>
</html>
"""


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    html = build_html()
    OUT_HTML.write_text(html, encoding="utf-8")
    print(f"Wrote HTML: {OUT_HTML} ({OUT_HTML.stat().st_size / 1024:.1f} KB)")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
            headless=True,
        )
        page = browser.new_page()
        page.goto(OUT_HTML.resolve().as_uri(), wait_until="networkidle")
        page.pdf(
            path=str(OUT_PDF),
            format="A4",
            print_background=True,
            prefer_css_page_size=True,
        )
        browser.close()
    print(f"Wrote PDF: {OUT_PDF} ({OUT_PDF.stat().st_size / 1024:.1f} KB)")

    doc = fitz.open(OUT_PDF)
    print(f"Rendered PDF pages: {len(doc)}")
    for idx, p in enumerate(doc, 1):
        pix = p.get_pixmap(dpi=150)
        png_path = PREVIEW_DIR / f"page_{idx:02d}.png"
        pix.save(png_path)
        print(f"  Saved raster: {png_path} ({pix.width}x{pix.height})")
    doc.close()


if __name__ == "__main__":
    main()
