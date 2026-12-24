import sys, json, re, html, time, uuid, webbrowser, mimetypes, shutil, os
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,unquote
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from concurrent.futures import ThreadPoolExecutor
from threading import Timer
from collections import Counter
from engine import ROOT,run,terms,analyze,requests
import sources

PORT=int(os.environ.get('STUDIO_PORT','18761'))
HOST=f'127.0.0.1:{PORT}'
DATA=ROOT/('checks/jobs' if '--test' in sys.argv else 'jobs')
DATA.mkdir(exist_ok=True,parents=True)
pool=ThreadPoolExecutor(1)
jobs={}
batch_jobs={}
def clean(s):
    return html.unescape(re.sub('<[^>]*>','',str(s or ''))).strip()
def find(q,direction,order,platform='yt',bulk='',page=1):
    if not q.strip():raise ValueError('请先输入搜索关键词。')
    if bulk:
        rows=[]
        for line in bulk.splitlines()[:100]:
            if not line.strip():continue
            title,views,fav,link,*_=line.strip().split('\t')+['']*3
            def number(s):
                m=re.search(r'([\d.]+)\s*([万亿wW]?)',s.replace(',',''))
                return int(float(m[1])*({'万':1e4,'亿':1e8,'w':1e4,'W':1e4}.get(m[2],1))) if m else None
            if not re.match(r'https://[A-Za-z0-9.-]+/',link):link=''
            rows.append(dict(id=uuid.uuid4().hex,title=title,author='手动录入',tags=terms(title)[:6],views=number(views),fav=number(fav),date='',pic='',duration='',source=link))
        return score(rows,q,direction)
    if platform=='yt':
        try:
            raw=run([sys.executable,'-X','utf8','-m','yt_dlp','--ignore-config','--no-cache-dir','--flat-playlist','--skip-download','--dump-json','--socket-timeout','10','--extractor-retries','1','--playlist-start',str((page-1)*24+1),'ytsearch'+str(page*24)+':'+q],timeout=35)
            rows=[]
            for line in raw.splitlines():
                v=json.loads(line)
                if not re.fullmatch('[A-Za-z0-9_-]{11}',v['id']):continue
                sec=int(v.get('duration') or 0)
                rows.append(dict(id=v['id'],title=v['title'],secs=sec,uid=v.get('channel_id'),handle=v.get('uploader_id'),author=v.get('channel') or v.get('uploader') or 'YouTube',
                     tags=list(dict.fromkeys(terms(v['title'])))[:8],views=v.get('view_count'),fav=None,date='',pic='https://i.ytimg.com/vi/'+v['id']+'/hqdefault.jpg',
                     duration=f'{sec//60}:{sec%60:02}' if sec else '',source='https://www.youtube.com/watch?v='+v['id']))
            return score(rows,q,direction)
        except Exception:raise ValueError('YouTube 搜索暂不可用，请检查网络或稍后重试。')
    params={'keyword':q,'search_type':'video','page':page,'order':order if order in ('click','pubdate') else 'totalrank'}
    headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36','Referer':'https://www.bilibili.com/'}
    try:
        res=requests.get('https://api.bilibili.com/x/web-interface/search/type',params=params,headers=headers,timeout=13).json()
        items=res['data']['result']
    except Exception:raise ValueError('哔哩哔哩暂未返回结果，请稍后重试。')
    result=[]
    for row in items or []:
        vid=row.get('bvid','')
        if not re.fullmatch('BV[0-9A-Za-z]{10}',vid):continue
        title=clean(row.get('title'))
        tags=clean(row.get('tag')).split(',')
        pic=str(row.get('pic',''))
        if pic.startswith('//'):pic='https:'+pic
        if not re.match(r'^https://[\w.-]+\.hdslb\.com/',pic):pic=''
        views=int(row.get('play') or 0)
        fav=int(row['favorites']) if row.get('favorites') is not None else None
        result.append(dict(id=vid,title=title,uid=row.get('mid'),author=clean(row.get('author')),description=clean(row.get('description'))[:1500],tags=tags,views=views,fav=fav,
           date=time.strftime('%Y-%m-%d',time.localtime(row['pubdate'])) if row.get('pubdate') else '',pic=pic,duration=row.get('duration'),
           source=f'https://www.bilibili.com/video/{vid}/'))
    return score(result,q,direction)

def score(result,q,direction):
    keywords=list(dict.fromkeys(terms(q) or [q.lower()]))
    goals=list(dict.fromkeys(terms(direction) or ([direction.lower()] if direction else [])))
    has_fav=any(r['views'] for r in result) and all(r['fav'] is not None for r in result if r['views'])
    use_likes=not any(r['views'] for r in result) and any(r.get('likes') for r in result)
    for r in result:
        text=' '.join([r['title'],r.get('longTitle',''),r.get('shortTitle',''),r.get('description',''),*r.get('topics',[]),*r['tags']]).lower()
        hits=[w for w in keywords if w in text]
        fit=[w for w in goals if w in text]
        rel=round((35 if goals else 55)*len(hits)/len(keywords)+(20*len(fit)/len(goals) if goals else 0))
        r.update(hits=hits,fit=fit,keywords=keywords,goals=goals,rel=rel,reachMax=25 if has_fav else 45)
    def rank(value,values,weight):
        vals=[v for v in values if v is not None]
        if value is None or value==0:return 0
        if len(vals)<2:return round(weight/2)
        return round(weight*(sum(v<value for v in vals)+(vals.count(value)-1)*.5)/(len(vals)-1))
    for x in result:
        metric='likes' if use_likes else 'views'
        x['rankBy']=metric
        x['reach']=rank(x.get(metric),[r.get(metric) for r in result],x['reachMax'])
        def rate(r):return r['fav']/r['views'] if r['views'] and r['fav']!=None else None
        x['save']=rank(rate(x),[rate(r) for r in result],20) if has_fav else 0
        x['score']=x['rel']+x['reach']+x['save']
    return {'items':result,'suggest':[t for t,n in Counter(t for x in result for t in x['tags'] if t and t!=q).most_common(10)]}

def work(key,title,vid,model,focus,platform='',author='',uid='',provider='public'):
    p=DATA/key
    def report(status,progress):jobs[key]=dict(status=status,progress=progress)
    try:
        music=''
        if platform in ('dy','xhs'):
            report('下载选中的视频',3)
            if provider=='hub':
                music=sources.download_hub(platform,vid,p)
            else:
                import site_session,public_web
                if site_session.active(platform):
                    report('RDA · 等待原站窗口',1)
                    music=site_session.sessions[platform].download(uid,vid,p,report)
                else:
                    report('访客通道 · 核实公开作品',2)
                    try:music=public_web.download(platform,uid,vid,p)
                    except ValueError as issue:raise ValueError(str(issue)+' 请登录原站，验证后重试。')
        elif vid:
            report('下载选中的视频',3)
            try:
                raw=run([sys.executable,'-X','utf8','-m','yt_dlp','--ignore-config','--no-cache-dir','--no-playlist','--max-filesize','600M',
                    '--print','after_move:%(.{track,artist,album,creator})j','--no-simulate',
                    '--match-filter','duration <= 1800','--socket-timeout','12','--retries','1',
                    '-f','bv*[height<=720]+ba/b[height<=720]/b','--merge-output-format','mp4','-o',str(p/'input.%(ext)s'),
                    'https://www.bilibili.com/video/'+vid+'/' if len(vid)==12 else 'https://www.youtube.com/watch?v='+vid],timeout=300)
                try:
                    meta=json.loads(raw.splitlines()[-1])
                    if meta.get('track'):music=' · '.join(str(meta[k]) for k in ('track','artist','album') if meta.get(k))
                except Exception:pass
                files=[f for f in p.iterdir() if f.is_file() and f.name in ['input.webm','input.mkv','input.mov','input.mp4']]
                if len(files)!=1:raise ValueError()
                if files[0].name!='input.bin':files[0].rename(p/'input.bin')
            except Exception:raise ValueError('下载未完成，作品可能受平台、时长或大小限制。')
        result=analyze(p,report,model)
        result.update(id=key,title=title,vid=vid,focus=focus,created=int(time.time()),author=author,uid=uid,platform=platform,music=music)
        (p/'report.tmp').write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
        (p/'report.tmp').rename(p/'report.json')
        report('素材已准备',100)
    except Exception as ex:
        jobs[key]={'error':str(ex) if isinstance(ex,ValueError) else '视频处理失败，请检查文件编码，或换一个 MP4 重试。'}
        print('Job failed:',type(ex).__name__,flush=True)
        if p.parent==DATA and re.fullmatch('[0-9a-f]{32}',p.name):
            shutil.rmtree(p,ignore_errors=True)

def enqueue(data):
    p,uid=data['platform'],data['uid']
    if not sources.keycheck(p,uid):raise ValueError('账号标识无效。')
    provider='hub' if p in ('dy','xhs') and data.get('provider')=='hub' else 'public'
    if provider=='hub' and not sources.token:raise ValueError('可选接口未配置，请使用公开检索。')
    videos=data['videos']
    if not 1<=len(videos)<=20 or not all(sources.valid_video(p,v['id']) for v in videos):raise ValueError('请选择 1 至 20 条有效视频。')
    ids=[]
    for v in videos:
        prior=next((k for k,row in list(batch_jobs.items()) if row['platform']==p and row['vid']==v['id'] and not jobs[k].get('error')),None)
        if prior:
            ids.append(prior)
            continue
        failed=next((k for k,row in list(batch_jobs.items()) if row['platform']==p and row['vid']==v['id'] and row['uid']==uid and jobs[k].get('error') and not (DATA/k).exists()),None)
        k=failed or uuid.uuid4().hex
        (DATA/k).mkdir()
        ids.append(k)
        title=v['title'][:260]
        jobs[k]=dict(status='等待下载',progress=0)
        batch_jobs[k]=dict(id=k,platform=p,uid=uid,author=data['author'][:100],title=title,vid=v['id'],provider=provider,focus=data.get('focus','')[:150])
        pool.submit(work,k,title,v['id'],data.get('model','')[:100],data.get('focus','')[:150],p,data['author'][:100],uid,provider)
    return {'ids':ids}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def reply(self,obj,status=200):
        buf=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json;charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(buf)))
        self.end_headers()
        self.wfile.write(buf)
    def file(self,path):
        if not path.is_file():return self.send_error(404)
        size=path.stat().st_size
        a,b=0,size-1
        m=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
        if m:
            a=int(m[1])
            if m[2]:b=min(int(m[2]),b)
            if a>b:return self.send_error(416)
        self.send_response(206 if m else 200)
        if m:self.send_header('Content-Range',f'bytes {a}-{b}/{size}')
        self.send_header('Accept-Ranges','bytes')
        self.send_header('Content-Type',mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
        self.send_header('Content-Length',str(b-a+1))
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cache-Control','no-cache')
        self.end_headers()
        with path.open('rb') as f:
            f.seek(a)
            while a<=b:
                block=f.read(min(1024*128,b-a+1))
                if not block:break
                self.wfile.write(block)
                a+=len(block)
    def do_GET(self):
        if self.headers.get('Host')!=HOST:return self.send_error(403)
        path=urlsplit(self.path).path
        try:
            if path=='/site-session':
                if self.headers.get('X-Studio')!='1':return self.send_error(403)
                import site_session
                return self.reply(site_session.status())
            if path=='/bridge':return self.file(ROOT/'bridge.html')
            if path in ['/','/index.html','/style.css','/app.js','/accounts.js','/research.js','/director.js','/site-session.js']:return self.file(ROOT/(path[1:] or 'index.html'))
            m=re.fullmatch(r'/data/([0-9a-f]{32})/(report.json|video.mp4|\d+\.jpg)',path)
            if m:return self.file(DATA/m[1]/m[2])
            if self.headers.get('X-Studio')!='1':return self.send_error(403)
            if path in ('/bridge/next','/bridge/state'):
                import companion
                return self.reply(companion.next_request() if path.endswith('next') else dict(online=companion.online()))
            if path=='/settings':
                import content_agent as agent
                return self.reply({'configured':bool(sources.token),'clients':{k:bool(v) for k,v in agent.BINS.items()}})
            if path.startswith('/director/'):
                import director
                try:return self.reply(director.get(DATA,path.split('/')[-1]))
                except ValueError as e:return self.reply({'error':str(e)},400)
            if path.startswith('/research/'):
                import content_agent as agent
                return self.reply(agent.poll(path.split('/')[-1]))
            if path=='/queue':return self.reply([dict(row,**jobs[k]) for k,row in list(batch_jobs.items())])
            if path=='/history':
                rows=[]
                for f in DATA.glob('*/report.json'):
                    r=json.loads(f.read_text(encoding='utf8'))
                    rows.append({k:r.get(k) for k in ('id','created','title','duration','vid','author','platform','uid')})
                return self.reply(sorted(rows,key=lambda x:-x['created']))
            if path.startswith('/status/'):return self.reply(jobs.get(path.split('/')[-1],{'error':'任务已中断，请重新导入。'}))
            self.send_error(404)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
    def do_POST(self):
        if self.headers.get('Host')!=HOST or self.headers.get('X-Studio')!='1' or self.headers.get('Origin') not in (None,'http://'+HOST):return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length',0))
            if self.path in ('/deep','/deep-start','/deep-watch','/deep-status') and 0<n<120000:
                import director
                return self.reply(director.route(DATA,self.path,json.loads(self.rfile.read(n))))
            if self.path in ('/accounts','/profile','/queue','/settings','/share','/research','/connector','/preview','/shortlist','/director','/bridge/reply','/site-session') and 0<n<120000:
                data=json.loads(self.rfile.read(n))
                if self.path=='/site-session':
                    import site_session
                    return self.reply(site_session.request(data))
                if self.path=='/bridge/reply':
                    import companion
                    return self.reply(companion.reply(data))
                if self.path=='/director':
                    import director
                    return self.reply(director.start(DATA,data))
                if self.path in ('/research','/connector','/preview','/shortlist'):
                    import content_agent as agent
                    if self.path=='/shortlist':return self.reply(agent.shortlist(data['id'],data.get('filter','all')))
                    if self.path=='/research':return self.reply(agent.start(data,find,score))
                    if self.path=='/connector':return self.reply(dict(message=agent.status(data)))
                    return self.reply(agent.preview(data))
                if self.path=='/share':
                    import public_web
                    if data.get('platform') not in ('dy','xhs'):raise ValueError('不支持该平台。')
                    task=public_web.import_share(data['platform'],data['url'][:1500])
                    return self.reply(enqueue(dict(task,focus=data.get('focus',''),model=data.get('model',''))))
                if self.path=='/settings':return self.reply(sources.configure(data['key'].strip()))
                if self.path=='/accounts':return self.reply(sources.discover(data['platform'],data['q'].strip()[:250],data.get('focus','')[:100],find,score,data.get('provider','public'),min(5,max(1,int(data.get('page',1))))))
                if self.path=='/profile':return self.reply(sources.catalog(data,score,find))
                return self.reply(enqueue(data))
            if self.path=='/search' and n<=100000:
                data=json.loads(self.rfile.read(n))
                return self.reply(find(data['q'][:100],data['focus'][:100],data['order'],data['platform'],data.get('bulk','')))
            if self.path!='/analyze':return self.send_error(404)
            if n>650*1024*1024:raise ValueError('文件大于 650 MB，请先压缩。')
            val=lambda name:unquote(self.headers.get('X-'+name,''))[:160]
            vid=val('Video')
            if vid and not re.fullmatch('BV[0-9A-Za-z]{10}|[A-Za-z0-9_-]{11}',vid):raise ValueError('链接格式不正确。')
            if not vid and not n:raise ValueError('请先选择视频。')
            key=uuid.uuid4().hex
            p=DATA/key
            p.mkdir()
            if not vid:
                with (p/'input.bin').open('wb') as f:
                    while n:
                        buf=self.rfile.read(min(n,1024*1024))
                        if not buf:raise ValueError('导入中断，请重试。')
                        f.write(buf)
                        n-=len(buf)
            jobs[key]=dict(progress=1,status='等待处理')
            pool.submit(work,key,val('Title') or vid or '新视频',vid,val('Model'),val('Focus'))
            self.reply(dict(id=key))
        except ValueError as e:self.reply({'error':str(e)},400)
        except Exception:self.reply({'error':'请求失败，请稍后再试。'},500)

if __name__=='__main__':
    # Preserve finished queue entries on a local service upgrade, without opening any media.
    restored=os.environ.pop('STUDIO_FINISHED_QUEUE','')
    if restored:
        try:
            for entry in json.loads(restored):
                k=entry.get('id','')
                if not re.fullmatch('[a-f0-9]{32}',k) or not (entry.get('error') or entry.get('progress')==100):continue
                batch_jobs[k]={field:entry.get(field,'') for field in ('id','platform','uid','author','title','vid','provider','focus')}
                jobs[k]={field:entry[field] for field in ('error','status','progress') if field in entry}
        except (TypeError,AttributeError,ValueError):pass
    url=f'http://{HOST}/'
    try:server=ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    except OSError:
        if '--open' in sys.argv:webbrowser.open(url)
        sys.exit(0)
    if PORT==18761:
        import pulse,threading
        threading.Thread(target=pulse.serve,daemon=True).start()
    if '--open' in sys.argv:Timer(.6,webbrowser.open,args=[url]).start()
    print(url,flush=True)
    server.serve_forever()
