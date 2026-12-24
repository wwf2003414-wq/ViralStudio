"""Offline tests for login handoff and post-confirmation search with simulated DOM."""
import os,sys,time,threading
from unittest.mock import patch
os.environ['STUDIO_PORT']='18778'
sys.argv.append('--test')
import server,site_session as site,explore
from playwright.sync_api import sync_playwright

def fake_launch(self,op,q):
    self.ready=op=='check'
    if op=='open':self.set_state('waiting','等待用户登录')
    if op=='close':self.set_state('off','未连接')
    if op=='check':self.set_state('ready','站内检索可用',1)
site.Session.perform=fake_launch
http=server.ThreadingHTTPServer(('127.0.0.1',server.PORT),server.Handler)
threading.Thread(target=http.serve_forever,daemon=True).start()
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome',headless=True)
    page=b.new_page(viewport={'width':1260,'height':904})
    page.set_default_timeout(7000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://'+server.HOST+'/')
    page.fill('#q','摄影')
    page.click('#siteButton')
    page.click('#openSites')
    page.locator('#site-dy .black').wait_for()
    assert page.locator('#searchSites').is_disabled()
    page.locator('#site-dy .black').click()
    page.locator('#searchSites:enabled').wait_for()
    assert site.active('dy') and not site.active('xhs')
    page.locator('#site-xhs .black').click()
    page.get_by_text('原站可用 · 2/2').wait_for(state='attached')
    assert site.active('xhs')
    assert not errors,errors
    print('PASS open, confirm, enable')
    tab=b.new_page()
    key='a'*24
    samples={'dy':'<li><a href="/video/1234567890123456789">手机摄影</a><a href="/user/MSabcdefghij">测试用户</a></li>',
        'xhs':f'<section class="note-item"><a class="cover" href="/search_result/{key}">手机摄影</a><a href="/user/profile/{key}">测试用户</a></section>'}
    body=''
    tab.route('**/*',lambda route:route.fulfill(status=200,body=body,content_type='text/html; charset=utf-8'))
    rows={}
    for p,body in samples.items():
        rows[p]=site.read_result(p,tab,'摄影')
        assert len(rows[p][0])==1
    body='<h1>请完成验证</h1>'
    blocked=site.read_result('dy',tab,'摄影')
    assert not blocked[0] and '验证' in blocked[2]
    with patch.object(site,'search',lambda p,q:rows[p]),patch.object(explore,'public_refs',return_value={}),patch.object(explore,'index_refs',return_value=({},'索引暂不可用')):
        for p in rows:
            r=explore.research(dict(platform=p,q='摄影',agent=dict(kind='plain')),server.find,server.score,lambda *args:None)
            assert len(r['accounts'])==1 and r['stats'][p]['verified']==1
            print(p,'PASS',r['stats'][p])
    b.close()
http.shutdown()
