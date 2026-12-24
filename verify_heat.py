"""Synthetic topic, public count formatting and isolated Chrome bridge, no login."""
import os,sys,time,threading
os.environ['STUDIO_PORT']='18787'
sys.argv.append('--test')
import server,pulse,site_session,content_agent as agent,public_web as web
from playwright.sync_api import sync_playwright
from concurrent.futures import ThreadPoolExecutor

def exercise():
    pulse.handle('/next',{})
    run=pulse.handle('/start',dict(platforms=['dy'],terms=['成语','成语故事'],q='成语'))
    def reply(n,profile=False):
        for _ in range(100):
            ticket=pulse.handle('/next',{})
            if ticket:break
            time.sleep(.06)
        assert ticket and bool(ticket.get('uid'))==profile
        cards=[dict(work='https://www.douyin.com/video/'+str(7611111111111111111+i),profile='https://www.douyin.com/user/MSabcdefghij',title='成语故事'+str(i),author='测试',likes=10000+i) for i in range(n)]
        pulse.handle('/reply',dict(id=ticket['id'],cards=cards,status='ok'))
    reply(3);reply(4)
    for _ in range(80):
        result=pulse.handle('/result',run)
        if result['finished']:break
        time.sleep(.06)
    assert len(result['accounts'])==1 and len(result['accounts'][0]['samples'])==4,result.get('warnings')
    with ThreadPoolExecutor(1) as pool:
        task=pool.submit(pulse.handle,'/profile',dict(platform='dy',uid='MSabcdefghij',q='成语'))
        reply(36,True)
        assert len(task.result()['items'])==30
    print('PASS two keywords, cross-query dedup, author catalog 30')
def run():
    exercise()
    h=server.ThreadingHTTPServer(('127.0.0.1',server.PORT),server.Handler)
    threading.Thread(target=h.serve_forever,daemon=True).start()
    def fake(d,find,score,update):
        samples=[('成语故事',6,None),('成语故事',7,None),('成语挑战',427000,None),('vibe知识大赏 成语',10000,None),('vibe知识大赏 做饭',20000,None),('成语来历',None,None),('成语动画',None,500000)]
        rows=[(dict(platform='bili',uid=str(i+1),name='作者'+str(i)),web.row('BV%010d'%i,t,likes=l)) for i,(t,l,_) in enumerate(samples)]
        for i,(_,v) in enumerate(rows):
            v['views']=samples[i][-1];v['routes']={'成语':1}
        return dict(accounts=agent.group(rows,d['q'],'',['成语'],score),stats={},leads=[],terms=[],queries=[],warnings=[],page=6)
    agent.research=fake
    agent.check=lambda *a:('codex','')
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome',headless=True)
        p=b.new_page()
        p.route('**/*',lambda r:r.continue_() if r.request.url.startswith('http://'+server.HOST+'/') else r.abort())
        p.set_default_timeout(6500)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.goto('http://'+server.HOST+'/')
        p.fill('#q','vibe知识大赏成语');p.click('#form .primary')
        p.wait_for_selector('.account')
        assert p.locator('.account').count()==3,p.locator('.heatBar').inner_text()
        p.get_by_text('活动内同题 1 条').click()
        assert p.locator('.account').count()==1
        p.get_by_text('同活动其他题材 1 条').click()
        assert '做饭' in p.locator('.account').inner_text()
        p.get_by_text('全部候选 7 位').click()
        assert p.locator('.account').count()==7
        p.click('#plugOpen');assert p.locator('#scanList input:checked').count()==4
        p.click('dialog .close')
        assert not errors,errors
        for platform,ht,n in [('dy','<li><a href="/video/7111111111111111111">成语</a><a href="/user/MSabcdefghij">作者</a><span data-e2e="like-count">1.6万</span><span>粉丝 900万</span></li>',16000),('xhs','<section class="note-item"><a href="/explore/'+'c'*24+'">成语</a><a href="/user/profile/'+'d'*24+'">作者</a><span class="like-wrapper"><i class="count">18,111</i></span><i class="play-icon"></i></section>',18111)]:
            tab=b.new_page()
            tab.route('**/*',lambda r:r.fulfill(body=ht,content_type='text/html; charset=utf-8'))
            tab.goto(site_session.url_for(platform,'成语'))
            row=tab.evaluate(site_session.CARD_JS,platform)['cards'][0]
            assert row['likes']==n and row['views']==None
        tab=b.new_page()
        tab.route('**/*',lambda r:r.fulfill(body='<li><a href="/video/7111111111111111111"><div>02:13</div><div><span>28.1万</span></div><div>来看看成语动画 #vibe知识大赏</div><div>@测试署名</div><div>1月前</div></a></li>',content_type='text/html; charset=utf-8'))
        tab.goto(site_session.url_for('dy','成语'))
        parsed=pulse.parse('dy',tab.evaluate(site_session.CARD_JS,'dy'))
        assert parsed and parsed[0][0]['pending'] and parsed[0][0]['name']=='测试署名' and parsed[0][1]['likes']==281000
        print('PASS 6/7 likes excluded, missing excluded, topic tiers, controls, visible metrics')
        b.close()
    h.shutdown()
if __name__=='__main__':run()
