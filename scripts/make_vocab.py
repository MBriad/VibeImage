# /// script
# dependencies = ['playwright','pillow','pypdf']
# ///
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image, ImageOps, ImageEnhance
from pypdf import PdfReader
import io,base64
out=Path('output/personal')
a,b=[Image.open(out/'Full'/f).convert('RGB') for f in ('Rain.png','Light.png')]
def tint(rgb):
    return Image.merge('RGB',[ch.point(lambda x:x*k) for ch,k in zip(a.split(),rgb)])
def pic(im,rect):
    im=ImageOps.fit(im.crop(rect),(720,410)); buf=io.BytesIO();im.save(buf,'JPEG',quality=96)
    return 'data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode()
face=(219,130,473,275)
hair=(28,32,526,316)
pairs=[(a,b,face),(a,b,(154,231,452,401)),(a,b,(480,737,768,901)),(a,ImageOps.colorize(ImageOps.grayscale(a),'#0d2238','#bcf4ff'),(497,59,768,213)),(tint((.8,1,1.18)),tint((1.26,1,.81)),hair),(tint((.81,1.21,.86)),tint((1.26,.85,1.15)),hair),(a,ImageOps.colorize(ImageOps.grayscale(a),'#00183c','#ffcb76'),(173,36,768,375)),(a,ImageEnhance.Brightness(b).enhance(1.45),(0,481,380,698))]
css='''@page{size:900px 620px;margin:0}*{box-sizing:border-box}body{margin:0;color:#192d40;font:19px/1.36 Arial,'Microsoft YaHei'}section{height:620px;padding:32px 42px;background:#faf7f0;page-break-after:always;position:relative}header,footer{display:flex;justify-content:space-between;font:bold 13px Arial;letter-spacing:2px;color:#96501d}header{border-bottom:1px solid #c7c3b9;padding-bottom:13px}footer{position:absolute;bottom:25px;left:42px;right:42px;font-size:12px;letter-spacing:1px}main{display:grid;grid-template-columns:340px 1fr;gap:40px;margin-top:24px}img{width:340px;display:block;border-radius:9px}figure{margin:0 0 13px}figcaption{font:bold 15px Arial;color:#536573;margin-top:6px}h1{font:42px Georgia;margin:0 0 12px}p{margin:5px 0 16px}small{font:bold 13px Arial;letter-spacing:2px;color:#975329}blockquote{background:#132b41;color:#ffe0ae;margin:7px 0 0;padding:15px 18px;border-radius:8px;font:21px/1.27 Georgia}article{display:grid;grid-template-columns:1fr 1fr;gap:14px 32px}article div{font-size:16px;line-height:1.55}b{color:#91501f;font-size:18px}'''
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe');page=browser.new_page();page.add_script_tag(path=str(Path(__file__).resolve().parent.parent/'web/vocabulary.js'));terms=page.evaluate('terms');html='<meta charset=utf-8><title>AniLab · Light &amp; Color 01</title><style>'+css+'</style>';guide=''
    for n,(t,(left,right,rect)) in enumerate(zip(terms,pairs),1):
        html+=f'''<section><header>ANILAB　 /　 LIGHT &amp; COLOR<span>FIELD NOTES　 0{n} / 08</span></header><main><div><figure><img src="{pic(left,rect)}"><figcaption>A　 {t[7]}</figcaption></figure><figure><img src="{pic(right,rect)}"><figcaption>B　 {t[8]}</figcaption></figure></div><div><h1>{t[0]}</h1><small>IN PLAIN ENGLISH</small><p>{t[2]}</p><small>MEANING</small><p>{t[3]}</p><small>LOOK CLOSER</small><p>{t[4]}</p><small>TRY THIS PROMPT</small><blockquote>{t[5]}</blockquote></div></main><footer>RAIN STUDY　 /　 ILLUSTRATIVE EDITS<span>GUIDE　09</span></footer></section>'''
        guide+=f'<div><b>0{n}　{t[1]}</b><br>{t[6]}</div>'
    html+=f'<section><header>ANILAB　 /　 LIGHT &amp; COLOR<span>09　 /　 中文导读</span></header><h1 style="font:28px Microsoft YaHei;margin:20px 0">雨夜观察笔记</h1><article>{guide}</article><footer>图例由同一张雨夜插画裁切、调色制作。提示词效果需另行生图验证。<span>01　 /　 08</span></footer></section>'
    page.set_content(html);page.evaluate('document.fonts.ready');assert page.evaluate('Array.from(document.querySelectorAll("main,article")).every(e=>e.getBoundingClientRect().bottom-e.parentElement.getBoundingClientRect().top<578)');pdf=out/'AniLab-Light-Color-01.pdf';page.pdf(path=pdf,print_background=True,prefer_css_page_size=True);browser.close()
    book=PdfReader(pdf);assert len(book.pages)==9 and '雨夜观察笔记' in book.pages[-1].extract_text();print(pdf)
