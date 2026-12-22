# /// script
# dependencies = ['reportlab','pymupdf','pillow','playwright']
# ///
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from playwright.sync_api import sync_playwright
from PIL import Image
import tempfile, fitz, sys, json
here=Path(__file__).resolve().parent
root=here.parent
out=root/'output/pdf/AniLab-Workflow.pdf'
out.parent.mkdir(parents=True,exist_ok=True)
tmp=tempfile.TemporaryDirectory(); cache=Path(tmp.name)
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless=True)
    p=browser.new_page(viewport={'width':1280,'height':880},device_scale_factor=2)
    p.goto((root/'web/index.html').as_uri());p.locator('#photo').evaluate('(i)=>i.decode()')
    assert '银发' in p.input_value('#prompt')
    p.locator('#photo').screenshot(path=cache/'warm.png')
    p.locator('#photo').evaluate('(i,s)=>{i.src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(s);return i.decode()}',(root/'web/assets/rain.svg').read_text('utf-8').replace('#ffcca2','#adf1ff'))
    p.locator('#photo').screenshot(path=cache/'cool.png')
    p.locator('#upload').set_input_files(cache/'warm.png');p.get_by_text('02　改图').click();p.fill('#edit','只改灯色');p.fill('#note','耳坠清楚')
    with p.expect_download() as dl: p.click('#save')
    j=json.loads(dl.value.path().read_text('utf-8'));assert j['reference']=='warm.png' and '只改灯色' in j['prompt'] and j['reason']=='耳坠清楚'
    p.get_by_text('03　设定集').click();assert '背面' in p.input_value('#prompt')
    p.click('#clear');p.set_viewport_size({'width':390,'height':844});assert p.evaluate('document.body.scrollWidth<=innerWidth')
    browser.close()
for k,f in {'S':'georgia.ttf','I':'georgiai.ttf','M':'consola.ttf','Z':'msyh.ttc','H':'msyhbd.ttc'}.items():pm.registerFont(TTFont(k,'C:/Windows/Fonts/'+f))
c=Canvas(str(cache/'lab.pdf'),pagesize=(900,648));c.setTitle('AniLab | 从构思到角色设定集');c.setAuthor('AniLab')
ink='#252322';rust='#aa4328';muted='#655f57';rule='#d7cdbc';bg='#faf7f0';paper='#eee9dd'
def box(x,y,w,h,col):c.setFillColor(HexColor(col));c.rect(x,648-y-h,w,h,stroke=0,fill=1)
def txt(x,y,s,font='Z',size=14,col=ink):
    w=pm.stringWidth(s,font,size);assert x+w<=873,(s,x+w)
    c.setFont(font,size);c.setFillColor(HexColor(col));c.drawString(x,648-y,s)
def image(x,y,w,name='warm'):c.drawImage(str(cache/(name+'.png')),x,648-y-w*7/6,w,w*7/6)
def goto(x,y,w,h,to):c.linkAbsolute('',str(to),(x,648-y-h,x+w,648-y),thickness=0)
titles=['从构思到角色设定集','先选一张母图','只换一盏灯的颜色','把角色画成三视图','留住可以接着画的版本']
def page(i,en):
    c.bookmarkPage(str(i));c.addOutlineEntry(titles[i-1],str(i));box(0,0,900,648,bg);txt(44,37,'AniLab','S',19);txt(127,36,'/   '+en,'M',12,rust);txt(727,36,'FIELD GUIDE   0'+str(i)+' / 05','M',11,muted);box(44,53,812,1,rule);box(44,594,812,1,rule);txt(44,620,'ANILAB   /   0.1     •     2026.12','M',11,muted)
    for n,t in enumerate(['总览','创作','改图','设定集','归档'],1):
        x=465+n*67;txt(x,620,t,'H' if n==i else 'Z',12,rust if i==n else muted);goto(x-5,600,58,32,n)
    if i>1:txt(44,109,titles[i-1],'H',28);box(449,137,1,427,rule)
def block(y,head,lines):
    txt(475,y,head,'H',16,rust)
    for i,s in enumerate(lines):txt(475,y+29+i*23,s,'Z',14)
def cap(y,s):txt(44,y,s,'Z',12,muted)
def row(y,n,title,sub):
    txt(475,y,n,'M',18,rust);txt(517,y,title,'H',16);txt(517,y+23,sub,'Z',13,muted);box(475,y+40,378,.65,rule);goto(470,y-22,386,60,int(n)+1)
page(1,'CHARACTER WORKFLOW');image(44,79,388);cap(560,'《雨夜》  /  原创矢量示意，演示构图与配色。');txt(475,136,'AniLab','S',60);txt(475,184,titles[0],'H',26);txt(475,220,'跟着银发剑士完成一次创作。点击步骤跳页。','Z',14,muted)
row(274,'01','构思与选图','在工作台写好指令，到 Gemini 生成候选图。');row(345,'02','局部修改','以母图为参照，只改街灯的颜色。');row(416,'03','角色设定','比较正面、侧面和背面的角色特征。');row(487,'04','归档与复用','把图片、实际指令和选择理由放在一起。');txt(475,564,'本版手动衔接 Gemini，第一轮无需 Colab。','Z',13,rust);c.showPage()
page(2,'01   /   ART DIRECTION');image(44,143,300)
for i,(a,b) in enumerate([('01','银发'),('02','蓝瞳'),('03','耳坠')]):
    y=176+i*99;txt(363,y,a,'M',15,rust);txt(363,y+26,b,'H',16);box(363,y+43,49,4,['#b2c6d9','#4879a2','#cb8059'][i])
cap(526,'先看缩略图能否认出角色，再放大检查耳坠和眼睛。');cap(551,'示意图只演示选图依据，成图比例由你指定。');block(157,'01   /   打开 index.html，选择「创作」',['填入角色、场景、画风和比例，复制指令。','点击「打开 Gemini」，粘贴后发送。'])
block(261,'可复制的第一条指令',['请画一张 3:4 竖幅日系动画插画。24 岁的','银发女剑士，冰蓝瞳，戴菱形银耳坠，身穿','黑色长风衣。她侧身望向雨夜街道的右侧。','身后是一盏圆形暖橙街灯，湿路映出灯光。','冷蓝阴影，人物轮廓清晰，画面不加文字。'])
block(432,'02   /   选定母图',['再试一张，只把镜头从半身改为全身。','想看清耳饰，就优先选半身像；想设计服装，','就选全身像。下载选中的原图，命名为','rain-01-master，保留原格式。'])
c.linkURL('https://gemini.google.com/app',(476,430,847,480),relative=0,thickness=0);c.showPage()
page(3,'02   /   TARGETED EDITING');image(44,170,184);image(242,170,184,'cool');txt(44,412,'A   /   原图 · 暖橙','H',14);txt(242,412,'B   /   目标 · 淡蓝','H',14);box(44,440,382,1,rule);txt(44,478,'A → B','Z',21,rust);txt(132,477,'改变：灯色     保留：身份、机位','Z',14);cap(521,'两张图来自同一幅矢量插画，只替换了灯的填色。');cap(544,'这组对照展示验收目标，实际生成结果需要另查。')
block(157,'01   /   把母图交给 Gemini',['工作台载入图片只用于预览。切到「改图」，','复制指令，在 Gemini 上传同一张母图再发送。']);block(269,'可复制的改图指令',['请只把人物身后的圆形街灯从暖橙色改成','淡蓝色。保留灯的大小、位置和原有构图。','保持人物的脸、发型、耳饰与服装不变。']);block(407,'02   /   并排检查',['先看灯色，再看眼睛和耳坠。若耳坠消失，','重新上传母图，明确要求保留菱形耳坠。','通过后另存为 rain-02-blue，保留母图。']);txt(475,551,'Targeted edit  /  Limit the change to the lamp.','I',14,rust);c.showPage()
page(4,'03   /   CHARACTER SHEET');box(44,153,382,315,paper)
for y in [189,224,292,398]:box(54,y,362,1,'#cfc7ba')
for i,x in enumerate([111,235,359]):
    w=[31,20,31][i];c.setFillColor(HexColor('#25344b'));c.roundRect(x-w,648-338,2*w,99,9,fill=1,stroke=0)
    for d in [-1,1]:box(x+d*10-6,332,12,66,'#26304a')
    c.setFillColor(HexColor('#879db3'));c.ellipse(x-25,648-253,x+25,648-189,fill=1,stroke=0)
    if i<2:
        c.setFillColor(HexColor('#ffdbb4'));c.circle(x+9*i,648-220,17,fill=1,stroke=0);box(x+9*i+6,218,6,3,'#294967');box(x-17,232,3,12,'#ae482b')
        if i==0:box(x-11,218,6,3,'#294967');box(x+14,232,3,12,'#ae482b')
    if i>0:box(x-23,214,15 if i==1 else 46,65,'#879db3')
    txt(x-16,434,['正面','侧面','背面'][i],'H',15)
cap(508,'三视图布局示意：让头顶、肩线、衣摆与脚底对齐。');cap(534,'侧面不必出现被头发遮挡的另一只耳坠。');block(157,'01   /   用同一张图锁定身份',['选择「设定集」。上传选定的清晰母图，','先做三视图，表情与道具留到下一轮。']);block(269,'可复制的设定指令',['以参考图中的银发剑士为原型，画一张 16:9','横版设定表。按正面、侧面、背面依次排列','三个等高全身像。统一发长、风衣下摆和','耳饰形状，浅灰背景，脚底对齐。']);block(433,'02   /   决定哪些细节可以复用',['先比较三视图的发长和衣摆。原图没有展示','的背面属于新设计，确认后再纳入角色设定。','如果只错了背面，下一轮只要求重画背面。']);c.showPage()
page(5,'04   /   HANDOFF');box(44,146,380,267,paper);txt(63,181,'AniLab  /  Rain','S',23);box(77,205,1,172,'#af9986')
for i,(n,d) in enumerate([('rain-01-master','选中的原图'),('rain-02-blue','灯色修改版'),('rain-03-sheet','确认过的三视图'),('rain-02-2.json','改图指令和理由')]):
    y=230+i*48;box(77,y-5,18,1,'#af9986');txt(104,y,n,'M',15);txt(274,y,d,'Z',13)
cap(449,'图片沿用下载格式。示例版本名 rain-02 加模式号 2，');cap(471,'对应工作台「改图」导出的 rain-02-2.json。');txt(44,518,'Keep the original. Save each edit separately.','I',15,rust);cap(550,'下次打开目录时，应能找到这次修改所用的原图。')
block(157,'01   /   切换模式前导出记录',['把最终发送的文字填回指令框，填写版本名和','选择理由，点击「导出记录」。JSON 只记录','文字和参考文件名，图片需要另存。']);block(287,'02   /   把图片和记录放在一起',['将文件放入 Learn 内同一个作品目录。需要','跨设备查看时，到 Drive 网页核对文件版本。','GitHub 用于维护源码，作品留在个人目录。']);block(417,'下一步   /   需要批量比较画风时',['可在 Colab 试用 Anima，另记模型版本、','种子、采样步数和耗时。当前工作台未接入','云端推理或自动上传。'])
for x,t,u in [(475,'Gemini 编辑帮助   >','https://support.google.com/gemini/answer/14286560?hl=zh-Hans'),(669,'Anima 模型卡   >','https://huggingface.co/circlestone-labs/Anima')]:
    txt(x,554,t,'H',13,rust);c.linkURL(u,(x,84,x+155,114),relative=0,thickness=0)
c.showPage();c.save();doc=fitz.open(cache/'lab.pdf');assert len(doc)==5 and len(doc.get_toc())==5
for pg,title in zip(doc,titles):
    assert title in pg.get_text() and all(0<=a['page']<5 for a in pg.get_links() if a['kind']==1)
    assert all(0<=b[0]<b[2]<=900 and 0<=b[1]<b[3]<=648 for b in pg.get_text('blocks'))
print('Browser, labels and export passed;',len(doc),'pages,',sum(len(p.get_links()) for p in doc),'links')
if len(sys.argv)>1:
    thumb=Image.new('RGB',(1350,648),'#eeeae3')
    for i,pg in enumerate(doc):
        pix=pg.get_pixmap(matrix=fitz.Matrix(1.5,1.5));im=Image.frombytes('RGB',(pix.width,pix.height),pix.samples);thumb.paste(im.resize((450,324)),(i%3*450,i//3*324))
    thumb.save(sys.argv[1])
out.write_bytes((cache/'lab.pdf').read_bytes())
