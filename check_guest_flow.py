"""Isolated live search check. Read only the stream header, then test analysis on our own clip."""
import os,sys,threading,time,shutil
os.environ['STUDIO_PORT']='18768'
sys.argv.append('--test')
import server,sources,public_web
from playwright.sync_api import sync_playwright
sources.token=''
def blocked(*a,**kw):raise AssertionError('paid API attempted')
sources.hub=blocked
def checkstream(url,path,music):
    with sources.requests.get(url,headers={'Range':'bytes=0-1023'},stream=True,timeout=14) as r:
        header=next(r.iter_content(1024))
        print('STREAM',r.status_code,r.headers.get('Content-Type'),header[4:8],flush=True)
        if r.status_code not in (200,206) or b'ftyp' not in header:raise ValueError('missing stream header')
    shutil.copyfile('checks/video.mp4',path/'input.bin')
    return music
sources.download_url=checkstream
http=server.ThreadingHTTPServer(('127.0.0.1',server.PORT),server.Handler)
threading.Thread(target=http.serve_forever,daemon=True).start()
try:
 with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome',headless=True)
    page=b.new_page(viewport={'width':1320,'height':886})
    page.set_default_timeout(65000)
    page.on('pageerror',lambda e:print('ERROR',e,flush=True))
    page.goto('http://'+server.HOST+'/')
    passed=[]
    for k,q in [('xhs','vlog 视频'),('dy','vibe知识大赏')]:
        page.locator('#home').click()
        page.locator('#platform').select_option(k)
        page.locator('#mode').select_option('account')
        page.fill('#q',q)
        page.click('#form button')
        page.wait_for_function("document.querySelector('.account')||document.body.innerText.includes('未能读取')")
        print(k,page.inner_text('#content')[:220],flush=True)
        page.screenshot(path='checks/'+k+'-results.png')
        if not page.locator('.account').count():continue
        if not page.locator('.account').filter(has_text='看视频列表').count():continue
        page.locator('.account').filter(has_text='看视频列表').first.click()
        page.locator('.profile').wait_for()
        page.click('.profile button')
        page.locator('#works input').first.check()
        page.screenshot(path='checks/'+k+'-select.png')
        page.click('#submitJobs')
        assert 'TikHub' not in page.locator('dialog').inner_text()
        page.click('#runJobs')
        page.locator('.task').first.wait_for()
        for _ in range(45):
            if all('error' in t or t.get('progress')==100 for t in server.jobs.values()):break
            time.sleep(1)
        print('TASK',list(server.jobs.values())[-1],flush=True)
        assert len(page.context.pages)==1 and page.url=='http://'+server.HOST+'/'
        assert list(server.jobs.values())[-1].get('progress')==100
        passed.append(k)
    b.close()
    assert passed==['xhs','dy'], 'Incomplete live checks. Verified platforms: '+str(passed)
finally:http.shutdown()
