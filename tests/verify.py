# /// script
# dependencies = ["pillow", "playwright", "nbformat"]
# ///
from pathlib import Path
import tempfile, json, nbformat
ROOT = Path(__file__).resolve().parent.parent
NB_DIR = ROOT / 'notebooks'
WEB_DIR = ROOT / 'web'
nbformat.validate(nbformat.read(NB_DIR / 'AniLab-Anima.ipynb', 4))
from playwright.sync_api import sync_playwright
from PIL import Image
file = NB_DIR / 'AniLab-Anima.ipynb'
book=json.loads(file.read_text('utf8'))
assert len(book['cells'])==6
src=[''.join(c['source']) for c in book['cells']]
for n in [1,2,3,4]:compile(src[n],'cell','exec')
with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
    work=Path(temp)
    browser=pw.chromium.launch(executable_path='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless=True)
    page=browser.new_page();page.on('pageerror',lambda e:print(e));page.set_default_timeout(15000);page.goto((WEB_DIR/'index.html').resolve().as_uri());page.select_option('#ratio',index=2);page.fill('#prompt','银发剑士与蓝灯')
    def export(selector):
        print('testing',selector);
        with page.expect_download() as e:page.click(selector)
        return json.loads(e.value.path().read_text('utf8'))
    task=export('#task');assert file.name in page.locator('#cloud').inner_text()
    page.locator('#tabs button').nth(1).click();assert page.locator('#task').is_hidden();old=export('#save');assert '改图' in old['mode']
    page.set_viewport_size(dict(width=390,height=850));page.locator('#tabs button').first.click();assert page.evaluate('document.body.scrollWidth<=innerWidth')
    page.goto((WEB_DIR/'light.html').resolve().as_uri())
    page.wait_for_function('ready')
    page.set_viewport_size(dict(width=390,height=844));assert page.evaluate('document.body.scrollWidth<=innerWidth')
    page.set_viewport_size(dict(width=1250,height=880))
    def take(sel,target):
        with page.expect_download() as dl:page.click(sel)
        dl.value.save_as(target)
    initial=work/'start.png';Image.new('RGB',(360,480),(45,85,139)).save(initial)
    page.set_input_files('#image',initial);page.wait_for_function('ready && canvas.width===360')
    page.click('#preset');page.click('#layers button:nth-child(1)');page.click('#frame',position={'x':125,'y':150})
    page.click('#before');take('#export',work/'applied.png');take('#save',work/'settings.json')
    def pixels(name):
        with Image.open(work/name) as im:return im.convert('RGB').tobytes()
    edited=pixels('applied.png');assert edited!=pixels('start.png') and edited[:3]==pixels('start.png')[:3]
    page.click('#reset');take('#export',work/'zero.png');assert pixels('zero.png')==pixels('start.png')
    page.set_input_files('#restore',work/'settings.json');page.wait_for_function('document.querySelector("#status").textContent.includes("已恢复")');take('#export',work/'round.png');assert pixels('round.png')==edited
    page.set_input_files('#image',work/'applied.png');page.wait_for_function('ready && filename==="applied.png"');page.set_input_files('#restore',work/'settings.json');page.wait_for_function('document.querySelector("#status").textContent.includes("不匹配")')
    take('#export',work/'guard.png');assert pixels('guard.png')==edited
    print('PASS light: split-independent export, unchanged corner, original reset, exact parameter replay, wrong source blocked')
    page.goto((WEB_DIR/'blind.html').resolve().as_uri())
    def compare(other):
        page.set_input_files('#source',initial)
        page.set_input_files('#edit',work/other)
        page.click('#start')
    compare('zero.png')
    page.wait_for_function('document.querySelector("#err").textContent.includes("相同")')
    Image.new('RGB',(200,100)).save(work/'small.png')
    compare('small.png')
    page.wait_for_function('document.querySelector("#err").textContent.includes("尺寸")')
    compare('applied.png')
    page.wait_for_selector('#review')
    assert page.is_disabled('#reveal') and '原图' not in page.inner_text('body')
    page.set_viewport_size(dict(width=390,height=844))
    assert page.evaluate('document.body.scrollWidth<=innerWidth')
    page.keyboard.press('ArrowRight');assert not page.is_visible('#A') and page.is_visible('#B')
    page.click('[data-pick="tie"]');page.fill('#why','平分');page.click('#reveal')
    take('#save',work/'vote.json')
    vote=json.loads((work/'vote.json').read_text('utf8'))
    assert vote['choice']=='tie' and vote['reason']=='平分' and page.is_disabled('[data-pick="A"]')
    import hashlib
    for item in vote['images'].values():
        path={'原图':initial,'调整版':work/'applied.png'}[item['role']]
        assert item['rgbaSha256']==hashlib.sha256(Image.open(path).convert('RGBA').tobytes()).hexdigest()
    assert len({v['role'] for v in vote['images'].values()})==2
    page.click('#reset');assert page.is_visible('#setup') and not page.is_visible('#save')
    print('PASS blind vote: duplicate, dimensions, keyboard, reveal lock and pixel mapping')
    page.goto((WEB_DIR/'lab.html').resolve().as_uri())
    assert page.evaluate('document.body.scrollWidth<=innerWidth')
    page.select_option('#term','1');page.select_option('#n','4')
    baseline,variant=export('#control'),export('#variant')
    assert variant['prompt']==baseline['prompt']+' '+page.inner_text('blockquote')
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)/'Generations'
        for run in ('a','b','c'):
            folder=root/run;folder.mkdir(parents=True)
            png=folder/'01-seed-555.png'
            Image.new('RGB',(3,4)).save(png)
            if run!='c':
                png.with_suffix('.json').write_text(json.dumps(dict(prompt=run,image=png.name,seed=555,steps=9,width=768,height=1024)))
        page.goto((WEB_DIR/'gallery.html').resolve().as_uri())
        page.set_input_files('#folder',root)
        page.wait_for_selector('article:nth-child(2)')
        assert '跳过 1' in page.inner_text('#status')
        page.locator('.star').first.click()
        page.click('#stars')
        assert page.locator('article').count()==1
        page.click('#stars')
        page.locator('.pick').first.click()
        page.locator('.pick').nth(1).click()
        page.click('#compare')
        assert page.locator('mark').all_text_contents()==['b','a']
        page.click('#clear')
        page.fill('#query','b')
        assert page.locator('article').count()==1
        with page.expect_download() as download: page.get_by_role('button',name='下载单张复用任务').click()
        replay_job=json.loads(download.value.path().read_text('utf8'))
        assert replay_job['prompt']=='b' and replay_job['ratio']=='3:4'
    page.goto((WEB_DIR/'index.html').resolve().as_uri())
    page.evaluate("() => {window.showDirectoryPicker=async()=>({name:'Queue',getFileHandle:async name=>({createWritable:async()=>({write:async d=>window.written=d,close:async()=>{}}),getFile:async()=>new Blob([window.written])})})}")
    page.fill('#prompt','queue check')
    page.evaluate("document.querySelector('#enqueue').click()")
    page.wait_for_function('window.written !== undefined')
    queued=page.evaluate('window.written')
    multi={}
    for key in ['moss','krea2']:
        page.select_option('#runner',key)
        page.evaluate("async()=>{await document.querySelector('#enqueue').onclick()}")
        multi[key]=json.loads(page.evaluate('window.written'))
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)/'Generations'
        for key in ('moss','krea2'):
            folder=root/key
            folder.mkdir(parents=True)
            png=folder/'01-seed-732.png'
            Image.new('RGB',(3,4)).save(png)
            png.with_suffix('.json').write_text(json.dumps(dict(prompt='rain',model=key,image=png.name,seed=732,steps=multi[key]['replay']['steps'],width=768,height=1024)))
        page.goto((WEB_DIR/'gallery.html').resolve().as_uri())
        page.set_input_files('#folder',root)
        page.wait_for_selector('article:nth-child(2)')
        replays={}
        for key in ('moss','krea2'):
            page.fill('#query',key)
            with page.expect_download() as dl:page.get_by_role('button',name='下载单张复用任务').click()
            assert dl.value.suggested_filename.startswith(key+'-')
            replays[key]=dl.value.path().read_bytes()
    browser.close()
    ctx={'display':print};exec(src[1].replace('from IPython.display import display',''),ctx);exec(src[3].split('if not job or globals')[0],ctx)
    with tempfile.TemporaryDirectory() as tmp:
        queue=Path(tmp)
        (queue/'job-0.json').write_text('{')
        for n in (1,2): (queue/f'job-{n}.json').write_text(queued,'utf8')
        item,t=ctx['next_job'](queue)
        assert ctx['validate'](t)[0]=='queue check' and ctx['experiment_settings'](t,None)==(142857,10,1)
        assert ctx['process_queue'](item,queue,lambda:42)==42
        try: ctx['process_queue'](item,queue,lambda:1/0)
        except RuntimeError: pass
        else: raise AssertionError('duplicate')
        item,t=ctx['next_job'](queue)
        try: ctx['process_queue'](item,queue,lambda:1/0)
        except ZeroDivisionError: pass
        assert (queue/'job-1.done').exists() and (queue/'job-2.running').exists() and item[0].read_text('utf8')==queued
        print('PASS queue')
    exec('def resolve_weights'+src[2].split('def resolve_weights')[1].split('def prepare')[0],ctx)
    info=dict(sha='fixture',siblings=[dict(rfilename='split_files/'+k+'/'+n+'.safetensors') for k,n in [('diffusion_models','anima-turbo-v1.2b'),('text_encoders','qwen_3_06b_base'),('vae','qwen_image_vae')]])
    ctx['REV'],ctx['WEIGHTS']=ctx['resolve_weights'](info)
    info['siblings'].pop()
    try:ctx['resolve_weights'](info)
    except ValueError:pass
    else:raise AssertionError('missing VAE')
    assert ctx['validate'](task)==('银发剑士与蓝灯','1:1')
    for bad in (old,dict(task,prompt=' '),dict(task,ratio='8:9')):
        try:ctx['validate'](bad)
        except ValueError:pass
        else:raise AssertionError('invalid task accepted')
    for pair in (baseline,variant):
        assert ctx['validate'](pair)==(pair['prompt'],'3:4')
        assert ctx['experiment_settings'](pair,(12,8,2))==(142857,10,4)
    assert ctx['experiment_settings'](replay_job,(12,8,2))==(555,9,1)
    assert ctx['experiment_settings'](task,(12,8,2))==(142857,10,1)
    legacy={k:v for k,v in task.items() if k not in ('model','replay')}
    assert ctx['experiment_settings'](legacy,(12,8,2))==(12,8,2)
    print('PASS matching experiment settings and unchanged legacy defaults')
    def fixture(g):
        p=work/'fixture.png';Image.new('RGB',(1024,1024),(g['7']['inputs']['seed']%255,60,80)).save(p);return p
    job=dict(ctx['job'],prompt=task['prompt'],width=1024,height=1024)
    ctx['render_batch'](job,work/'images',fixture,'fixture')
    records=sorted((work/'images').glob('*.json'));assert len(records)==4
    for k,r in enumerate(records):
        meta=json.loads(r.read_text('utf8'));assert meta['workflow']['4']['inputs']['text']==task['prompt'] and meta['seed']==142857+k==meta['workflow']['7']['inputs']['seed'];assert Image.open(r.with_suffix('.png')).getpixel((0,0))[0]==meta['seed']%255
    assert Image.open(work/'images/preview.jpg').size==(688,728)
    print('PASS desktop/mobile, notebook filename, form import, 3 rejected inputs, 4 fixture pairs, contact sheet')
    from zipfile import ZipFile
    from unittest.mock import patch
    mount=work/'mounted';(mount/'MyDrive').mkdir(parents=True)
    def connect(): return ctx['connect_drive'](lambda _:None,mount)
    remote=connect()
    archives=[]
    def run_case(label,connect_fn=connect,render=fixture,enabled=True):
        ctx['run_saved'](job,work/label,render,'fixture',enabled,connect_fn,archives.append)
    def check_download(label,expected=9):
        with ZipFile(archives.pop()) as z:
            assert len(z.namelist())==expected and z.testzip() is None
            for entry in z.namelist(): assert z.read(entry)==(work/label/entry).read_bytes()
    def offline(): raise ValueError('mount denied')
    run_case('offline',offline);check_download('offline')
    run_case('disabled',offline,enabled=False);check_download('disabled')
    original=Path.write_bytes
    faults=[]
    def fault(p,data):
        if '.json.' in p.name and p.suffix=='.part':
            faults.append(p)
            if len(faults)==1 or 'quota' in p.parts:raise OSError('simulated quota')
        return original(p,data)
    with patch.object(Path,'write_bytes',fault):
        run_case('transient');assert not archives and len(faults)==5
        for file in (work/'transient').iterdir():assert file.read_bytes()==(remote/'transient'/file.name).read_bytes()
        run_case('quota');assert len(faults)==7;check_download('quota')
    def stop(g):
        if g['7']['inputs']['seed']>job['seed']:raise RuntimeError('interrupted')
        return fixture(g)
    try:run_case('partial',render=stop)
    except RuntimeError as e:assert str(e)=='interrupted'
    else:raise AssertionError('inference error masked')
    check_download('partial',2)
    from shutil import copytree
    for k in range(5):copytree(remote/'transient',remote/f'z{k}')
    (remote/'z4/preview.jpg').write_bytes(b'not a jpg')
    images=[];gallery_ctx={'Path':Path,'Image':Image,'display':images.append}
    exec('def gallery'+src[4].split('def gallery')[1].split("if action==")[0],gallery_ctx)
    gallery_ctx['gallery'](remote);assert len(images)==4
    print('PASS offline/disabled ZIP, transient retry, partial write, partial generation, gallery skips corrupt preview')

models_book=nbformat.read(NB_DIR/'AniLab-Models.ipynb',4)
nbformat.validate(models_book)
cells=[c.source for c in models_book.cells if c.cell_type=='code']
for cell in cells: compile(cell,'models','exec')
model_ctx={}
exec(cells[0].split('from google.colab')[0],model_ctx)
with tempfile.TemporaryDirectory() as tmp:
    q=Path(tmp)
    for key,data in multi.items():
        (q/(key+'-1.json')).write_text(json.dumps(data))
        try:ctx['validate'](data)
        except ValueError:pass
        else:raise AssertionError('wrong model accepted')
    for key,steps in [('moss',50),('krea2',8)]:
        task,(file,raw)=model_ctx['pick'](q,key)
        assert task['model']==key and task['steps']==steps and task['prompt']=='queue check'
        assert file.name==key+'-1.json'
    print('PASS model selection, mixed queues and notebook syntax')

with tempfile.TemporaryDirectory() as temp:
    q=Path(temp)
    for key,data in replays.items():
        (q/(key+'-2.json')).write_bytes(data)
        j,_=model_ctx['pick'](q,key)
        assert (j['model'],j['seed'],j['prompt'],j['steps'])==(key,732,'rain',50 if key=='moss' else 8)
    print('PASS gallery to model queue')
book=nbformat.read(NB_DIR/'AniLab-Finish.ipynb',4)
nbformat.validate(book)
for cell in book.cells: compile(cell.source,'finish','exec')
finish={}
exec(book.cells[0].source.split('from google.colab')[0],finish)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    for i,key in enumerate(['anima','moss','krea2']):
        d=root/'Generations'/str(i)
        d.mkdir(parents=True)
        p=d/'01-seed-1.png'
        Image.new('RGB',(48,64),(i,1,2)).save(p)
        meta=dict(image=p.name,seed=1)
        if i:meta['model']=key
        p.with_suffix('.json').write_text(json.dumps(meta))
    picks,grid=finish['sheet'](root/'Generations','all',4)
    assert len(picks)==3 and grid.size==(800,920)
    for key in ('moss','krea2','anima'):
        chosen,_=finish['sheet'](root/'Generations',key,4)
        assert len(chosen)==1
        finish.update(root=root,selected=chosen[0],picks=picks,display=lambda x:None)
        exec(book.cells[2].source,finish)
    assert len(list((root/'Finals').glob('*/final.json')))==3
    assert all(Image.open(x).size==(96,128) for x in (root/'Finals').glob('*/final.png'))
    print('PASS three model filters and 2x export')
studio=nbformat.read(NB_DIR/'AniLab-Studio.ipynb',4)
nbformat.validate(studio)
with tempfile.TemporaryDirectory() as temp:
    base=Path(temp)
    batch=base/'runs'/'latest'
    batch.mkdir(parents=True)
    for n in range(1,5):
        png=batch/f'{n:02}-seed-{n}.png'
        Image.new('RGB',(48,64),(n,0,0)).save(png)
        png.with_suffix('.json').write_text(json.dumps(dict(image=png.name,prompt='rain',seed=n)))
    state=dict(display=lambda *_:None,batch_ready=batch,job={'count':4},save_to_drive=True)
    exec(studio.cells[4].source.replace('number = 1','number = 3'),state)
    state['root']=base/'AniLab'
    exec(studio.cells[5].source,state)
    final=next(base.glob('AniLab/Finals/*/final.png'))
    assert Image.open(final).getpixel((0,0))==(3,0,0)
    assert json.loads(final.with_suffix('.json').read_text())['generation']['seed']==3
    print('PASS studio 3 of 4')
lora=nbformat.read(NB_DIR/'AniLab-LoRA.ipynb',4)
nbformat.validate(lora)
for cell in lora.cells[1:]:compile(cell.source,'lora','exec')
ctx2={}
exec(lora.cells[1].source.replace('from IPython.display import display',''),ctx2)
exec(lora.cells[3].source.split('if not job or globals')[0],ctx2)
ctx2.update(WEIGHTS={'diffusion_models':'model','text_encoders':'encoder','vae':'vae'},REV='fixture',active_style={'file':'test.safetensors','sha256':'fixture'})
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    im=root/'sample.png'
    Image.new('RGB',(64,64)).save(im)
    for mode,values in [('compare',[0,.4,.7,1]),('fixed',[.7]*4),('off',[0]*4)]:
        ctx2.update(style_mode=mode,levels=ctx2['plan'](mode,.7,4))
        ctx2['render_batch'](dict(ctx2['job'],width=64,height=64),root/mode,lambda g:im,'test')
        rows=[json.loads(p.read_text('utf8')) for p in sorted((root/mode).glob('*.json'))]
        assert len(rows)==4
        for i,(r,v) in enumerate(zip(rows,values)):
            g=r['workflow'];sampler=g['7']['inputs']
            assert sampler['seed']==r['seed']==142857+(0 if mode=='compare' else i)
            assert sampler['model']==(['90',0] if v else ['1',0])
            assert r['lora']['strength']==v
            if v:assert g['90']['inputs']['strength_model']==v
            else:assert '90' not in g
print('PASS LoRA 12 records')
