import os,sys,time,subprocess,requests
from pathlib import Path
os.environ['STUDIO_PORT']='18769'
sys.path.insert(0,'packages')
from playwright.sync_api import sync_playwright
web=subprocess.Popen([sys.executable,'-X','utf8','server.py','--test'])
try:
    time.sleep(1.3)
    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',headless=True)
        page=b.new_page(viewport={'width':1366,'height':850})
        page.set_default_timeout(12000)
        page.on('pageerror',lambda e:print('UI ERROR',e))
        page.goto('http://127.0.0.1:18769')
        page.screenshot(path='checks/home.png')
        page.locator('.bar .black').click()
        page.set_input_files('#file','checks/video.mp4')
        page.locator('#start').click()
        page.locator('#player').wait_for(timeout=30000)
        page.wait_for_timeout(500)
        page.locator('tr[data-s]').nth(1).click()
        print('Time',page.eval_on_selector('video','v=>v.currentTime'))
        page.locator('.tabs button').nth(1).click()
        print(page.locator('#sheet').inner_text()[:480])
        page.locator('.tabs button').nth(2).click()
        page.locator('.tabs button').nth(3).click()
        page.locator('.tabs button').nth(4).click()
        assert 'dBFS' in page.inner_text('#sheet')
        print(page.inner_text('#sheet')[:200])
        page.locator('.tabs button').nth(5).click()
        assert len(page.locator('.logic').all())==3
        page.locator('.tabs button').first.click()
        with page.expect_download() as event:page.locator('#content .black').click()
        print(event.value.suggested_filename)
        page.screenshot(path='checks/detail.png',full_page=True)
        page.locator('#home').click()
        page.set_viewport_size({'width':390,'height':840})
        page.reload()
        page.screenshot(path='checks/mobile.png',full_page=True)
        b.close()
finally:
    web.terminate()
    web.wait()
