import os,sys,json,time,threading
os.environ['STUDIO_PORT']='18772'
sys.argv.append('--test')
import server,content_agent as a
from playwright.sync_api import sync_playwright
from pathlib import Path
from unittest.mock import patch

def unit():
    q='美股'
    empty=a.web.row('7612345678901234567','美食教学')
    assert not a.group([(a.src.creator('dy','MSabcdefghijk','美股',bio='美股'),empty)],q,'',[],server.score)
    for key,value in [('description','美股每日观察'),('shortTitle','今日美股'),('longTitle','美股复盘'),('topics',['美股']),('description','纳斯达克')]:
        v={**empty,key:value}
        assert a.match(v,q,'',['纳斯达克'])
        print(v['evidence'][0]['field'])
    assert not a.match(empty,q,'美食',[])
    for p in ['dy','xhs']:
        v={'id':'a'*24,'aweme_id':'1234567890123','author':dict(sec_uid='MSabcdefghi111',user_id='c'*24,nickname='测试作者'),'title':'财报','desc':'美股','video':{}}
        if p=='xhs':v.pop('aweme_id')
        with patch.object(a.src,'hub',return_value={'items':[v]}):
            assert a.src.hub_works(p,q)
    assert a.hints({'works':[dict(url='https://example.com/video/1234567890123')]},['dy'])=={'dy':{}}
def ui():
    example=json.loads(Path('checks/live_group.json').read_text(encoding='utf8'))
    def fake(data,find,score,update):
        assert data['agent']['kind']=='codex'
        return example
    a.research=fake
    v=example['accounts'][0]['samples'][0]
    a.structured=lambda *args:({'picks':[dict(index=0,evidence=v['title'][:7],reason='内容选择依据'),dict(index=1,evidence='无中生有的文字',reason='不应显示')]},False)
    server.sources.catalog=lambda data,*args:dict(account={},items=[],cursor='')
    http=server.ThreadingHTTPServer(('127.0.0.1',server.PORT),server.Handler)
    threading.Thread(target=http.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True)
        p=browser.new_page(viewport={'width':1300,'height':850})
        p.set_default_timeout(6500)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.goto('http://'+server.HOST+'/')
        p.click('#agentLabel')
        p.select_option('#agentKind','local')
        assert p.locator('#agentPort').is_visible()
        p.select_option('#agentKind','codex')
        p.click('#checkAgent')
        p.wait_for_function("document.querySelector('#connState').textContent.includes('ChatGPT')")
        p.click('#saveAgent')
        p.wait_for_selector('dialog',state='hidden')
        p.select_option('#platform','dy')
        p.fill('#q','美股')
        p.fill('#focus','财报解读')
        p.click('#form button')
        p.wait_for_selector('.account')
        print(p.inner_text('#content')[:390])
        p.screenshot(path='checks/agent-search.png')
        p.click('.agentPick')
        p.wait_for_selector('.studyItem')
        assert p.locator('.studyItem').count()==1
        assert '内容选择依据' in p.inner_text('#content')
        p.locator('.groupFilters button').last.click()
        assert p.locator('.account').count()==2
        p.locator('.groupFilters button').first.click()
        p.locator('.studyTabs button').nth(1).click()
        assert p.locator('.studyItem').count()>=2
        p.locator('.studyTabs button').nth(3).click()
        assert p.locator('.studyItem').count()
        p.locator('.studyTabs button').nth(0).click()
        p.locator('.account').first.click()
        p.wait_for_selector('#works .card')
        assert len(p.context.pages)==1 and not errors,errors
        p.click('#home')
        p.set_viewport_size({'width':390,'height':850})
        print('mobile width',p.evaluate('document.documentElement.scrollWidth'))
        p.screenshot(path='checks/agent-mobile.png')
        browser.close()
    http.shutdown()
if __name__=='__main__':unit();ui()
