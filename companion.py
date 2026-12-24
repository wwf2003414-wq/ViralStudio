"""Opt-in bridge to the local Chrome/Edge companion. Only search metadata crosses it."""
import threading,time,uuid
from urllib.parse import urlsplit
import public_web as web
import sources as src

LOCK=threading.Lock()
PENDING={}
last_poll=0
def online():
    return time.monotonic()-last_poll<12 and last_poll>0
def next_request():
    global last_poll
    with LOCK:
        last_poll=time.monotonic()
        for key,r in PENDING.items():
            if not r['claimed']:
                r['claimed']=True
                return dict(id=key,platform=r['platform'],q=r['q'])
    return {}
def reply(data):
    with LOCK:
        r=PENDING.get(data.get('id'))
        if r and r['claimed'] and not r['done'].is_set():
            r['response']=data
            r['done'].set()
    return {'ok':True}
def read_cards(p,data):
    out=[];refs={}
    for card in data.get('cards',[])[:60]:
        if not isinstance(card,dict):continue
        vid=web.ref(p,str(card.get('work','')))
        uid=web.ref(p,str(card.get('profile','')))
        title=web.text(card.get('title'))[:220]
        name=web.text(card.get('author'))[:65]
        if not vid or vid[0]!='work' or not title:continue
        vid=vid[1]
        if not (uid and uid[0]=='account' and name):
            refs[vid]=dict(platform=p,id=vid,title=title,author=name,domain=web.HOSTS[p],citation=True)
            continue
        a=src.creator(p,uid[1],name,origin='浏览器搜索页')
        v=web.row(vid,title,web.safe_img(str(card.get('pic',''))),note=False)
        for field in ('likes','views','fav'):
            n=card.get(field)
            if type(n)==int and 0<=n<=10**11:v[field]=n
        v['source']=str(card['work']).split('?')[0]
        v['observed']=int(time.time())
        v['formatUnknown']=p=='xhs' and not card.get('video')
        v['fromBrowser']=True
        out.append((a,v))
    return out,refs
def search(p,q):
    if not online():return [],{},'浏览器未连接，已继续其他来源'
    key=uuid.uuid4().hex
    entry=dict(claimed=False,done=threading.Event(),platform=p,q=q[:100])
    with LOCK:PENDING[key]=entry
    try:
        if not entry['done'].wait(46):return [],{},'浏览器搜索页超时'
        data=entry['response']
        rows,refs=read_cards(p,data)
        msg={'login':'平台需要在已连接浏览器中登录或验证','empty':'搜索页未显示可读取的作品卡片','failed':'浏览器无法打开该平台的搜索页'}.get(data.get('status'),'')
        return rows,refs,msg
    finally:
        with LOCK:PENDING.pop(key,None)
