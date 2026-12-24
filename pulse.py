"""Loopback bridge shared by the desktop workspace and the opt-in Chrome extension."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from concurrent.futures import ThreadPoolExecutor
import json,threading,time,uuid,re
from engine import ROOT,terms
from cachetools import TTLCache
import public_web as web, sources as src, content_agent as agent
from server import score

ORIGIN='http://127.0.0.1:18761'
ADDR='127.0.0.1:18762'
lock=threading.RLock()
pool=ThreadPoolExecutor(3)
runs=TTLCache(25,1800)
waiting={}
seen=0
def online():return seen>0 and time.monotonic()-seen<10

def ask(p,q='',uid='',visible=False,vid=''):
    key=uuid.uuid4().hex
    ticket=dict(id=key,platform=p,q=q,uid=uid,visible=visible,vid=vid)
    row=dict(task=ticket,event=threading.Event(),taken=False)
    with lock:waiting[key]=row
    try:
        if not row['event'].wait(72):return dict(status='timeout')
        return row['reply']
    finally:
        with lock:waiting.pop(key,None)

def parse(p,data,uid=''):
    out=[]
    for card in data.get('cards',[])[:100]:
        if not isinstance(card,dict):continue
        w=web.ref(p,str(card.get('work','')))
        a=web.ref(p,str(card.get('profile','')))
        title=web.text(card.get('title'))[:230]
        pending=not a and not uid and p=='dy' and card.get('byline') is True
        if not w or w[0]!='work' or not title:continue
        if not pending and (not a or a[0]!='account' or (uid and a[1]!=uid)):continue
        name=web.text(card.get('author'))[:65]
        if not name and not uid:continue
        def number(k):
            val=card.get(k)
            return val if type(val)==int and 0<=val<=10**11 else None
        v=web.row(w[1],title,str(card.get('pic','')),number('likes'),number('fav'),fromBrowser=True,
                  formatUnknown=p=='xhs' and not card.get('video'),source=card['work'].split('?')[0],observed=int(time.time()))
        v.update(views=number('views'),pinned=bool(card.get('pinned')))
        out.append((src.creator(p,'署名:'+name if pending else a[1],name,pending=pending,origin='Chrome 原站署名' if pending else 'Chrome 原站'),v))
    return out

def message(p,status):
    return agent.NAMES[p]+' · '+{'timeout':'扩展响应超时','login':'请在 Chrome 原站完成登录或验证','empty':'页面没有可核实作者的视频卡片','failed':'扩展读取失败','stopped':'已停止连接'}.get(status,'没有新的作品')

def scan(run,platforms,qs):
    rows={};warnings=[];done=[]
    try:
        for p in platforms:
            for q in qs:
                if not online():warnings.append('Chrome 未连接或已断开');break
                data=ask(p,q,visible=run.get('visible',False))
                pairs=parse(p,data)
                done.append([p,q,len(pairs)])
                if not pairs:warnings.append(message(p,data.get('status')))
                for i,(a,v) in enumerate(pairs,1):
                    k=p,v['id']
                    if k not in rows:rows[k]=(a,v)
                    prev=rows[k][1]
                    for stat in ('likes','views','fav'):
                        if v.get(stat)!=None:prev[stat]=v[stat]
                    prev.setdefault('routes',{})[q]=i
                accounts=agent.group(list(rows.values()),run['q'],run['focus'],qs,score,benchmark=run['ref'])
                with lock:run.update(accounts=accounts,done=list(done),warnings=list(dict.fromkeys(warnings)))
                if data.get('status') in ('timeout','login','failed','stopped') or (run.get('visible') and data.get('status')=='empty'):break
    except Exception:warnings.append('扩展返回异常，已保留读到的作品。')
    finally:
        with lock:run.update(finished=True,warnings=list(dict.fromkeys(warnings)))

def handle(path,d):
    global seen
    if path.startswith('/deep'):
        import director,server
        return director.route(server.DATA,path,d)
    if path=='/state':return dict(online=online())
    if path=='/next':
        with lock:
            seen=time.monotonic()
            for r in waiting.values():
                if not r['taken']:
                    r['taken']=True
                    return r['task']
        return {}
    if path=='/ping':
        seen=time.monotonic()
        return {}
    if path=='/reply':
        with lock:
            seen=time.monotonic()
            r=waiting.get(d.get('id'))
            if r and r['taken'] and not r['event'].is_set():
                r['reply']=d;r['event'].set()
        return {}
    if path=='/resolve':
        vid=str(d.get('vid',''))
        if not src.valid_video('dy',vid):raise ValueError('作品编号无效')
        if online():
            detail=ask('dy',vid=vid)
            owner=web.ref('dy',str(detail.get('profile','')))
            if owner and owner[0]=='account':
                return dict(uid=owner[1],pending=False)
            if detail.get('status')=='login':raise ValueError(message('dy','login'))
        obj=web.details('dy',[vid]).get(vid)
        if not obj:raise ValueError('暂时无法从这条视频核实作者主页，请稍后再试。')
        a,v,_=obj
        return dict(name=a['name'],uid=a['uid'],followers=a.get('followers'),pending=False)
    if path=='/picks':
        rows=[]
        for a in d.get('accounts',[])[:90]:
            if a.get('platform') not in agent.NAMES:continue
            samples=[dict(id=str(v['id'])[:128],title=web.text(v.get('title'))[:230],description=web.text(v.get('description'))[:100]) for v in a.get('samples',[])[:2]]
            if samples:rows.append(dict(platform=a['platform'],uid=str(a['uid'])[:160],samples=samples))
        return agent.choose_visible(d.get('agent') or {'kind':'plain'},web.text(d.get('q'))[:100],web.text(d.get('focus'))[:100],rows)
    if path=='/library':
        q=web.text(d.get('q'))[:100]
        f=ROOT/'topic-hits.json'
        if not q or not f.exists():return []
        rows=[(a,v) for a,v in json.loads(f.read_text('utf8')) if 0<=time.time()-v.get('observed',0)<86400]
        for a,v in rows:a['origin']='本轮专题核实 · 抖音作品页'
        anchors=list(dict.fromkeys([q.replace(' ','').lower()]+[x for x in terms(q) if x not in ('知识','大赏','学习','故事','一个','如何','成于','vibe','什么','哪些','一下')]))
        if '知识大赏' in q:anchors.append('知识大赏')
        rows=[(a,v) for a,v in rows if any(w in v['title'].lower().replace(' ','') for w in anchors)]
        return agent.group(rows,q,web.text(d.get('focus'))[:100],anchors,score)
    if path=='/result':
        with lock:
            r=runs.get(d.get('id'))
            if not r:raise ValueError('本次检索已过期')
            return {k:r[k] for k in ('done','finished','accounts','warnings')}
    if not online():raise ValueError('请先在 Chrome 启用逐帧扩展。')
    if path=='/profile':
        p=d.get('platform');uid=str(d.get('uid',''))
        if p not in ('dy','xhs') or not src.keycheck(p,uid):raise ValueError('账号标识无效。')
        data=ask(p,uid=uid)
        videos={v['id']:v for a,v in parse(p,data,uid) if not v.get('formatUnknown')}
        if not videos:raise ValueError(message(p,data.get('status')))
        items=sorted(videos.values(),key=lambda v:v.get('pinned',False))[:30]
        return dict(score(items,web.text(d.get('q'))[:100],web.text(d.get('focus'))[:100]),account={'notice':('主页可识别视频 %d 条'%len(items))},catalogSource='Chrome 原站主页',cursor='')
    if path=='/start':
        platforms=[p for p in ('dy','xhs') if p in d.get('platforms',[])]
        qs=agent.clean_terms(d.get('terms',[]),8)
        if not platforms or not qs:raise ValueError('请选择平台并勾选检索词。')
        key=uuid.uuid4().hex
        run=dict(q=web.text(d.get('q'))[:100],focus=web.text(d.get('focus'))[:100],ref=d.get('benchmark') or {},visible=d.get('visible') is True,done=[],finished=False,accounts=[],warnings=[])
        with lock:
            if sum(not i['finished'] for i in runs.values())>=2:raise ValueError('请等待当前检索完成。')
            runs[key]=run
        pool.submit(scan,run,platforms,qs)
        return dict(id=key)
    raise ValueError('无效操作')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def checks(self):
        if self.headers.get('Origin')!=ORIGIN or self.headers.get('Host')!=ADDR:
            self.send_error(403);return False
        return True
    def reply(self,d):
        body=json.dumps(d,ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin',ORIGIN)
        self.send_header('Access-Control-Allow-Methods','POST')
        self.send_header('Access-Control-Allow-Headers','X-Studio,Content-Type')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_OPTIONS(self):
        if self.checks():self.reply({})
    def do_POST(self):
        if not self.checks():return
        try:
            n=int(self.headers.get('Content-Length',0))
            if self.headers.get('X-Studio')!='1' or not 0<n<350000:return self.send_error(403)
            data=json.loads(self.rfile.read(n))
            self.reply(handle(self.path,data))
        except ValueError as e:self.reply(dict(error=str(e)[:140]))
        except Exception:self.reply(dict(error='Chrome 连接未完成'))
def serve():
    try:http=ThreadingHTTPServer(('127.0.0.1',18762),Handler)
    except OSError:return
    http.serve_forever()
if __name__=='__main__':serve()
