"""Look up an explicitly entered account name independently from content discovery."""
import json,re,sys,html,contextlib
from urllib.parse import quote
from engine import requests,run
import public_web as web
import sources as src
import ranking

def author(p,uid,name,want):
    name=web.text(html.unescape(re.sub(r'<[^>]*>','',name or '')))
    uid=str(uid or '')
    if not src.keycheck(p,uid) or not ranking.name_type(name,want):return None
    return src.creator(p,uid,name,origin='平台用户搜索',provider='public',samples=[],identity=ranking.name_type(name,want),match=None,bio='用户搜索候选，尚无作品样本，请查看主页核实。')

def browser(p,session,name):
    import site_session
    session.pump()
    if not session.ready:return []
    page=session.ctx.new_page()
    try:
        page.goto(site_session.url_for(p,name),wait_until='domcontentloaded',timeout=14500)
        if not site_session.origin_ok(p,page.url):return []
        tab=page.get_by_text('用户',exact=True).filter(visible=True)
        if tab.count()!=1:
            page.wait_for_timeout(1700)
        if tab.count()!=1:return []
        tab.click(timeout=3500)
        for _ in range(8):
            page.wait_for_timeout(750)
            if not site_session.origin_ok(p,page.url):return []
            links=page.evaluate(r"""dy=>[...document.querySelectorAll(dy?'a[href*="/user/"]':'a[href*="/user/profile/"]')]
              .filter(e=>e.origin===location.origin&&e.getClientRects().length).slice(0,100)
              .map(e=>[e.origin+e.pathname,(e.querySelector('.name,.user-name,h2,h3')?.innerText||e.innerText||e.title||'').trim().split('\n')[0]])""",p=='dy')
            matches={}
            for url,label in links:
                ref=web.ref(p,url)
                if ref and ref[0]=='account' and (a:=author(p,ref[1],label,name)):matches[a['uid']]=a
            if matches:return list(matches.values())
        return []
    finally:
        with contextlib.suppress(Exception):page.close()

def search(p,name):
    if p in ('xhs','dy'):
        import site_session
        session=site_session.sessions[p]
        if not session.ready:return []
        return session.executor.submit(browser,p,session,name).result(timeout=55)
    if p=='bili':
        payload=requests.get('https://api.bilibili.com/x/web-interface/search/type',
            params={'search_type':'bili_user','keyword':name,'page':1},
            headers={'User-Agent':'Mozilla/5.0','Referer':'https://search.bilibili.com/'},timeout=12).json()
        if payload.get('code')!=0:raise ValueError('用户搜索暂不可用，已保留内容搜索。')
        records=[(row.get('mid'),row.get('uname')) for row in (payload.get('data') or {}).get('result') or []]
    else:
        url='https://www.youtube.com/results?search_query='+quote(name,safe='')+'&sp=EgIQAg%3D%3D'
        data=json.loads(run([sys.executable,'-X','utf8','-m','yt_dlp','--ignore-config','--no-cache-dir','--flat-playlist','-J','--playlist-end','12','--socket-timeout','10','--extractor-retries','1',url],timeout=35))
        records=[(e.get('id'),e.get('channel') or e.get('title')) for e in data.get('entries',[]) if e]
    return [a for k,n in records if (a:=author(p,k,n,name))]
