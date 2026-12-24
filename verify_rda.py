"""Local synthetic pages only. Do not read saved searches or visit any profile."""
import os,sys,threading
from unittest.mock import patch
os.environ['STUDIO_PORT']='18779'
sys.argv.append('--test')
import server,explore,site_session as site,public_web as web,rda,content_agent as agent
from playwright.sync_api import sync_playwright

q='下班以后慢慢回血，别讲大道理'
angles=['街头雨声','厨房沉浸式','小猫呼噜声']
def plan(*args):
    return dict(intent='放松、安静、少说教',related=['放松'],queries=angles,works=[]),False
def native(p,query):
    i=([q]+angles).index(query)
    rows=[]
    for j in range(2):
        n=i*2+j
        uid=('MSabcdefghijk'+str(n)) if p=='dy' else '%024x'%(n+1)
        vid=str(9111111111111111100+n) if p=='dy' else '%024x'%(n+1)
        rows.append((dict(platform=p,uid=uid,name='测试作者'+str(n)),web.row(vid,'窗边晚风'+str(n))))
    return rows,{},''
def semantic(*args):
    return {'choices':[{'index':2,'quote':'窗边晚风','reason':'有安静的生活场景'},{'index':1,'quote':'不存在','reason':'不能采用'}]},False

def research():
    with patch.object(agent,'check',return_value=('codex','')),patch.object(explore,'plan',plan),patch.object(site,'search',native),patch.object(site,'active',lambda p:p in site.HOME),patch.object(agent,'structured',semantic),patch.object(explore,'public_refs',return_value={}),patch.object(explore,'index_refs',return_value=({},'')):
        out=explore.research(dict(q=q,platform='all',agent=dict(kind='codex')),lambda *args,**kw:dict(items=[]),server.score,lambda *args:None)
        assert len(out['accounts'])==16 and out['reviewed']==1,(len(out['accounts']),out['reviewed'],out['native'],out['warnings'])
        assert all(set(out['native'][p])==set([q]+angles) for p in ['dy','xhs'])
        assert any(a['samples'][0].get('review') for a in out['accounts'][:2])
        print('PASS 16 nonliteral candidates across both sites, 4 routes per platform, quote verified')
        return out

def catalog(tab,p,uid):
    def item(i):
        if p=='dy':return f'<li><a href="/video/{7222222222222222200+i}">跨题材作品{i}</a></li>'
        return f'<section class="note-item"><a class="cover" href="/user/profile/{uid}/{100+i:024x}"><i class="play-icon"></i></a><h3>跨题材作品{i}</h3></section>'
    excluded='<section class="note-item"><a href="/explore/'+'c'*24+'">图文</a></section><li><a href="/video/7111111111111111111">其他人</a><a href="/user/MSanother111">其他作者</a></li>'
    html='<main style="height:3000px">'+excluded+''.join(item(i) for i in range(16))+'<script>window.onscroll=()=>{document.querySelector("main").insertAdjacentHTML("beforeend",\''+''.join(item(i) for i in range(12,39))+'\');window.onscroll=null}</script></main>'
    tab.route('**/*',lambda route:route.fulfill(status=200,body=html,content_type='text/html; charset=utf-8'))
    _,rows=rda.read_profile(p,tab,uid)
    assert [v['title'] for v in rows]==['跨题材作品'+str(i) for i in range(30)]
    print('PASS',p,'profile scroll, author filter, dedup, 30 videos')
    return rows

if __name__=='__main__':
    result=research()
    agent.research=lambda *args:result
    agent.check=lambda *args:('codex','')
    http=server.ThreadingHTTPServer(('127.0.0.1',server.PORT),server.Handler)
    threading.Thread(target=http.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome',headless=True)
        for p in ['dy','xhs']:
            a=next(v for v in result['accounts'] if v['platform']==p)
            rows=catalog(b.new_page(),p,a['uid'])
            site.sessions[p].ready=True
            site.sessions[p].profile=lambda uid,rows=rows:({},rows)
        ui=b.new_page()
        errors=[]
        ui.on('pageerror',lambda e:errors.append(str(e)))
        ui.set_default_timeout(8500)
        ui.route('**/*',lambda route:route.continue_() if route.request.url.startswith('http://'+server.HOST+'/') else route.abort())
        ui.goto('http://'+server.HOST+'/')
        ui.fill('#q',q)
        ui.click('#form button')
        ui.get_by_text('全部候选 16 位').click()
        ui.locator('.account').first.click()
        ui.wait_for_selector('#works article')
        assert ui.locator('#works article').count()==30
        assert '窗边晚风' not in ui.locator('#works').inner_text()
        ui.get_by_role('button',name='搜索命中 1').click()
        assert ui.locator('#works article').count()==1
        assert '窗边晚风' in ui.locator('#works').inner_text()
        assert not errors,errors
        print('PASS studio recent vs matches')
        b.close()
    http.shutdown()
