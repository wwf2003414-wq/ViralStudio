"""Read guest-visible search listings, creator pages and individual works.
Nothing here uses a stored login, a paid API, or a private browser profile.
"""
import re, time, json, threading, copy
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from lxml import html
import requests
import sources as src
from engine import terms
from cachetools import TTLCache

_lock=threading.RLock()
_cards=TTLCache(maxsize=600,ttl=1800)
_index=TTLCache(maxsize=120,ttl=600)
_posts=TTLCache(maxsize=600,ttl=600)
_unavailable=TTLCache(maxsize=90,ttl=60)
_browser=threading.Semaphore(2)
HOSTS={'dy':'douyin.com','xhs':'xiaohongshu.com'}
def text(s):
    return re.sub(r'\s+',' ',re.sub('[\u200b-\u200f\ufe00-\ufe0f\ufffd\u07c0-\u07ff]','',str(s or ''))).strip()
def getmatch(expr,string):
    m=re.search(expr,string)
    return text(m.group(1)) if m else ''
def compact(d):
    return {k:v for k,v in d.items() if v is not None and v!='' and v!=[]}
def safe_img(s):
    u=src.link(s)
    return u if u and (urlsplit(u).hostname or '').endswith(('.xhscdn.com','.douyinpic.com','.douyinstatic.com','.byteimg.com','.douyin.com','.pstatp.com','.xiaohongshu.com','.douyincdn.com','.douyinvod.com','.bdxiguastatic.com')) else ''
def ref(p,url):
    try:
        u=urlsplit(url)
        if u.scheme not in ('http','https') or u.hostname not in (HOSTS[p],'www.'+HOSTS[p],'m.'+HOSTS[p],'www.iesdouyin.com' if p=='dy' else 'www.xiaohongshu.com'):return None
        if p=='dy' and u.path.startswith('/share/'):u=u._replace(path=u.path[6:])
        for kind,prefix in (('account','/user/' if p=='dy' else '/user/profile/'),('work','/video/' if p=='dy' else '/explore/'),('work','/discovery/item/' if p=='xhs' else '/video/')):
            if u.path.startswith(prefix):
                value=u.path[len(prefix):].strip('/')
                if (src.keycheck if kind=='account' else src.valid_video)(p,value):return kind,value
    except ValueError:pass
    return None
def shared_ref(p,s):
    m=re.search(r'https?://[a-zA-Z0-9.-]+/[a-zA-Z0-9_\-/]+',s)
    if not m:return None
    url=m[0]
    redirect_hosts={'dy':{'v.douyin.com'},'xhs':{'xhslink.com','www.xhslink.com','xhslink.cn'}}
    for _ in range(3):
        target=ref(p,url)
        if target:return target
        u=urlsplit(url)
        if u.hostname not in redirect_hosts[p] or not re.fullmatch(r'/[a-zA-Z0-9_\-/]{3,120}',u.path):break
        try:
            with requests.get('https://'+u.hostname+u.path,timeout=7,stream=True,allow_redirects=False) as response:
                if not response.is_redirect:break
                url=response.headers['Location']
        except Exception:break
    raise ValueError('未能解析该分享链接，请核对平台或使用完整的公开作品、主页地址。')
_pause=TTLCache(maxsize=2,ttl=180)
_recent_index=TTLCache(maxsize=256,ttl=3600)
_index_lock=threading.Lock()
def index_search(p,q,page=1,natural=False):
    key=(p,q,page,natural)
    with _index_lock:
        def failed(why,wide=False):
            if wide:_pause['so']=why
            _unavailable[key]=why
            old=_recent_index.get(key)
            return (old,why+'，沿用本次会话中的索引结果') if old else (None,why)
        if key in _index:return _index[key],''
        if 'so' in _pause:return failed(_pause['so'])
        if key in _unavailable:return failed(_unavailable[key])
        params={'q':q if natural else q+' site:'+HOSTS[p]}
        if page>1:params['pn']=page
        try:
            r=requests.get('https://www.so.com/s',params=params,timeout=(4,7),allow_redirects=False)
            if r.is_redirect:
                if 'captcha' in r.headers.get('location','').lower():return failed('360 搜索要求验证码，已暂停该来源',True)
                return failed('360 搜索未返回结果页')
            if r.status_code in (403,429):return failed('360 搜索限制访问，已暂停该来源',True)
            if r.status_code!=200:return failed('360 搜索返回 HTTP '+str(r.status_code))
            doc=html.fromstring(r.content.decode('utf-8','replace'))
            if re.search(r'访问异常|访问受限|验证码中间页|安全验证|验证中心',doc.xpath('string(//title)')):
                return failed('360 搜索要求网页验证，已暂停该来源',True)
            rows={}
            for a in doc.xpath('//a[@data-mdurl or @href]'):
                k=ref(p,a.get('data-mdurl','')) or ref(p,a.get('href',''))
                if not k or k in rows:continue
                title=text(a.text_content())
                if not title or re.fullmatch(r'[\d:]+',title):continue
                li=a.xpath('ancestor::li[1]')
                summary=text(li[0].text_content()) if li else ''
                summary=summary.removeprefix(title).strip().split('www.'+HOSTS[p])[0][:200]
                rows[k]=(title,summary)
            if rows:_recent_index[key]=rows
            _index[key]=rows
            return rows,''
        except requests.Timeout:return failed('360 搜索响应超时')
        except requests.RequestException:return failed('360 搜索网络连接失败')
        except Exception:return failed('360 搜索结果格式无法识别')
def lookup(p,q,page=1,natural=False):
    return index_search(p,q,page,natural)[0]

def account_from_index(p,uid,title,summary):
    name=re.sub(r'(?:的抖音|的主页)?\s*[-_–]\s*(?:抖音|小红书).*$', '',title).strip()[:80]
    handle=getmatch(r'(?:抖音号|小红书号)[:：]\s*([a-zA-Z0-9._-]+?)(?=IP|[^\w.-]|[\u4e00-\u9fff]|$)',summary)
    bio=re.sub(r'^(?:\d{4}年\d+月\d+日|\d+\s*(?:分钟|小时|天)前)\s*-\s*','',summary)
    bio=re.split(r'精选 推荐|登录|广告投放|反馈',bio)[0]
    bio=re.sub(r'(?:小红书号|抖音号)[:：][\w.-]*?IP属地[:：]\s*[\u4e00-\u9fa5]{2,5}','',bio)
    bio=re.sub(r'[\w.-]+@[\w.-]+|1[3-9]\d{9}','',bio)
    return src.creator(p,uid,name,handle=handle or None,bio=bio[:115],origin='公开索引')

def row(vid,title,pic='',likes=None,fav=None,secs=None,note=False,**extras):
    return dict(id=vid,title=text(title)[:230] or ('图文笔记' if note else '视频作品'),pic=safe_img(pic),likes=src.num(likes),fav=src.num(fav),
        secs=secs,views=None,photo=note,tags=list(dict.fromkeys(terms(title)))[:10],**extras)
def read_json_field(page,key):
    # Parse the requested public page component only. Do not execute page scripts.
    raw=page.partition('window.__INITIAL_STATE__=')[2].partition('</script>')[0]
    marker='"'+key+'":'
    if not raw or marker not in raw:return {}
    data=raw.partition(marker)[2].lstrip()
    data=re.sub(r'(?<=[\[,:])undefined(?=[,}\]])','null',data)
    try:return json.JSONDecoder().raw_decode(data)[0]
    except (ValueError,TypeError):return {}
def xhs_page(path):
    r=requests.get('https://www.xiaohongshu.com/'+path,timeout=(5,8),allow_redirects=False)
    if r.status_code!=200:return ''
    return r.content.decode('utf8','replace')
def xhs_row(note,vid):
    image=note.get('cover') or (note.get('imageList') or [{}])[0]
    stats=note.get('interactInfo') or {}
    video=note.get('video') or {}
    dur=src.num((video.get('capa') or {}).get('duration') or video.get('duration') or ((video.get('media') or {}).get('video') or {}).get('duration'))
    title=note.get('title') or note.get('displayTitle') or (note.get('desc') or '')[:90]
    tags=[text(t.get('name')) for t in note.get('tagList') or [] if isinstance(t,dict)]
    return row(vid,title,image,stats.get('likedCount'),stats.get('collectedCount'),dur,note.get('type')!='video' and not video,
        shortTitle=text(note.get('displayTitle')),longTitle=text(note.get('title')),description=text(note.get('desc'))[:4000],topics=tags)
def xhs_note(vid):
    t=xhs_page('explore/'+vid)
    n=(read_json_field(t,'noteDetailMap').get(vid) or {}).get('note') or {}
    if not n or n.get('noteId')!=vid:return None
    u=n.get('user') or {}
    uid=u.get('userId','')
    if not src.keycheck('xhs',uid) or not u.get('nickname'):return None
    a=src.creator('xhs',uid,text(u['nickname']),avatar=safe_img(u.get('avatar')),origin='公开笔记')
    video=n.get('video') or {}
    url=src.media_url(video)
    if not url and video:
        tree=html.fromstring(t)
        url=src.link(tree.xpath('//meta[@property="og:video" or @name="og:video"]/@content|//video/@src|//video/source/@src'))
    return a,xhs_row(n,vid),url
def xhs_profile(uid):
    raw=xhs_page('user/profile/'+uid)
    info=read_json_field(raw,'userPageData')
    bi=info.get('basicInfo') or {}
    a={}
    if bi.get('nickname'):
        a=src.creator('xhs',uid,bi['nickname'],avatar=safe_img(bi.get('images')),bio=text(bi.get('desc'))[:220],handle=bi.get('redId'),origin='公开主页')
        for stat in info.get('interactions',[]):
            if stat.get('type')=='fans':a['followers']=src.num(stat.get('count'))
    notes=read_json_field(raw,'notes')
    rows=[]
    if isinstance(notes,list):
        for obj in (notes[0] if notes and isinstance(notes[0],list) else notes) or []:
            if not isinstance(obj,dict):continue
            n=obj.get('noteCard') or {}
            vid=obj.get('id','')
            if (n.get('user') or {}).get('userId')==uid and src.valid_video('xhs',vid):
                rows.append(xhs_row(n,vid))
    return a,rows

# Restrict extraction to author/works sections, not sidebars, comments or footer recommendations.
DY_POST=r"""() => {
 const el=s=>document.querySelector(s), val=s=>el('[data-e2e="'+s+'"]')?.innerText||''
 const user=el('[data-e2e="user-info"]')
 const author=Array.from(user?.querySelectorAll('a[href*="/user/MS"]')||[]).find(a=>a.innerText.trim())
 const vid=el('[data-e2e="video-detail"] video')||el('video')
 const poster=el('[data-e2e="video-detail"] .xgplayer-poster')
 const pic=el('meta[property="og:image"],meta[name="og:image"]')?.content||vid?.poster||
 (poster?getComputedStyle(poster).backgroundImage.match(/url\(["']?([^"')]+)/)?.[1]:'')||''
 const urls=vid?[...Array.from(vid.querySelectorAll('source')).map(s=>s.src),vid.currentSrc]:[]
 return {url:author?.href,author:author?.innerText,info:user?.innerText||'',avatar:user?.querySelector('img')?.src,
 title:document.title,desc:val('video-desc')||el('meta[name="description"]')?.content||'',
 shortTitle:el('meta[property="og:title"]')?.content||'',
 topics:Array.from(document.querySelectorAll('[data-e2e="video-desc"] a[href*="/hashtag/"]')).map(a=>a.innerText),
 likes:val('video-player-digg'),fav:val('video-player-collect'),date:val('detail-video-publish-time'),
 duration:el('.xgplayer-time-duration')?.innerText,pic,urls}
}"""
DY_USER=r"""() => {
 const el=s=>document.querySelector('[data-e2e="'+s+'"]')
 const user=el('user-detail')||el('user-info')
 const list=el('user-post-list')
 const works=Array.from(list?.querySelectorAll('a[href*="/video/"]')||[]).slice(0,36).map(a=>{
 const img=a.querySelector('img')||a.closest('li')?.querySelector('img')
 return {url:a.href,title:img?.alt||a.getAttribute('title')||a.innerText,pic:img?.src,likes:a.querySelector('[data-e2e="like-count"]')?.innerText}
 })
 return {title:document.title,body:user?.innerText||'',avatar:user?.querySelector('img')?.src,
 fans:el('user-info-fans')?.innerText,total:el('user-work-tab')?.innerText,works}
}"""
def dy_pages(ids,profile=False):
    from playwright.sync_api import sync_playwright
    out={}
    with _browser,sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome',headless=True)
        try:
            c=b.new_context(locale='zh-CN',accept_downloads=False)
            c.route('**/*',lambda route:route.abort() if route.request.resource_type in ('media','image','font') else route.continue_())
            pages=[]
            for ident in ids:
                page=c.new_page()
                try:
                    page.goto('https://www.douyin.com/'+('user/' if profile else 'video/')+ident,wait_until='commit',timeout=6500)
                    pages.append((ident,page))
                except Exception:pass
            deadline=time.monotonic()+8
            for ident,page in pages:
                try:
                    page.wait_for_function("""() => document.querySelector('[data-e2e="user-post-list"], [data-e2e="video-detail"] ~ * [data-e2e="user-info"],[data-e2e="user-info"] a[href*="/user/MS"]')||document.title.includes('验证码')""",timeout=max(500,int((deadline-time.monotonic())*1000)))
                except Exception:pass
                try:
                    if '验证码' in page.title() or ref('dy',page.url)!=('account' if profile else 'work',ident):continue
                    if profile:
                        try:page.wait_for_selector('[data-e2e="user-post-list"] a[href*="/video/"]',state='attached',timeout=2300)
                        except Exception:pass
                    out[ident]=page.evaluate(DY_USER if profile else DY_POST)
                except Exception:pass
        finally:b.close()
    return out
def dy_post(vid,d):
    who=ref('dy',d.get('url') or '')
    if not who or who[0]!='account' or not d.get('author'):return None
    name=text(d['author'].splitlines()[0].split('认证徽章')[0])
    followers=src.num(getmatch(r'粉丝\s*([\d.]+万?)',d.get('info','')))
    if not name:return None
    a=src.creator('dy',who[1],name,avatar=safe_img(d.get('avatar')),followers=followers,origin='公开作品')
    title=re.sub(r'\s*[-_]\s*抖音$','',d['title'])
    tm=d.get('duration') or ''
    secs=None
    if re.fullmatch(r'\d+:\d\d',tm):
        m,s=tm.split(':')
        secs=int(m)*60+int(s)
    url=next((u for u in d['urls'] if u.startswith('https://') and (urlsplit(u).hostname or '').endswith('.douyinvod.com')),'')
    if not url:url=next((u for u in d['urls'] if u.startswith('https://www.douyin.com/aweme/v1/play/')),'')
    return a,row(vid,title,d.get('pic'),text(d['likes']),text(d['fav']),secs,date=getmatch(r'(\d{4}[-/]\d+[-/]\d+)',d['date']),
        longTitle=title,shortTitle=text(d.get('shortTitle')),description=text(d.get('desc'))[:4000],topics=d.get('topics') or []),url

def dy_profile(uid):
    d=dy_pages([uid],True).get(uid,{})
    name=getmatch(r'^(.+?)的抖音\s*-\s*抖音',d.get('title',''))
    if not name:return {},[]
    body=d.get('body','')
    a=src.creator('dy',uid,name,origin='公开主页',avatar=safe_img(d.get('avatar')),
           handle=getmatch(r'抖音号[：:]\s*([\w.-]+)',body),
           followers=src.num(getmatch(r'粉丝\s*([\d.]+万?)',body) or getmatch(r'([\d.]+万?)',d.get('fans',''))),
           total=src.num(getmatch(r'作品\s*([\d.]+万?)',body) or getmatch(r'([\d.]+万?)',d.get('total',''))))
    rows=[]
    for v in d.get('works',[]):
        k=ref('dy',v['url'])
        if k and k[0]=='work':rows.append(row(k[1],v.get('title') or '视频作品',v.get('pic'),v.get('likes')))
    return a,rows


def optional(fn,*args):
    try:return fn(*args)
    except Exception:return None
def details(p,ids):
    pending=[]
    valid={}
    with _lock:
        for vid in dict.fromkeys(ids):
            if not src.valid_video(p,vid):continue
            if (p,vid) in _posts:valid[vid]=copy.deepcopy(_posts[p,vid])
            else:pending.append(vid)
    if not pending:return valid
    if p=='dy':
        data=optional(dy_pages,pending) or {}
        results={v:optional(dy_post,v,d) for v,d in data.items()}
    else:
        with ThreadPoolExecutor(3) as pool:
            results=dict(zip(pending,pool.map(lambda v:optional(xhs_note,v),pending)))
    with _lock:
        for vid,entry in results.items():
            if entry:
                entry[1]['hasStream']=bool(entry[2]) and not entry[1].get('photo')
                valid[vid]=entry
                _posts[p,vid]=copy.deepcopy(entry)
    return valid

def remember_cards(acc):
    with _lock:
        for a in acc.values():
            last=copy.deepcopy(_cards.get((a['platform'],a['uid']),{}))
            works={s['id']:s for s in last.get('samples',[])+a.get('samples',[])}
            last.update(compact(a))
            last['samples']=list(works.values())[:35]
            _cards[a['platform'],a['uid']]=last

def search(p,q,score,page=1):
    direct=shared_ref(p,q)
    limited=False
    if direct:
        kind,ident=direct
        if kind=='account':
            pair=optional(dy_profile if p=='dy' else xhs_profile,ident)
            if not pair or not pair[0]:raise ValueError('该主页没有返回访客可读数据。可用账号名或具体的公开作品链接检索。')
            a,rows=pair
            a['samples']=score(rows,a['name'],'')['items']
            remember_cards({ident:a})
            return {ident:a}
        indexed={direct:('','')}
    else:
        if re.match('https?://',q):raise ValueError('链接与当前平台不匹配，请使用该平台完整的主页或作品地址。')
        if p=='dy':
            main=lookup(p,q+' 抖音号',page,natural=True)
        else:
            main=lookup(p,q,page)
        limited=main is None
        indexed=dict(main or {})
        if not limited and (not any(k[0]=='work' for k in indexed) or not any(k[0]=='account' for k in indexed)):
            extra=lookup(p,q if p=='dy' else '小红书号 '+q,page)
            indexed.update(extra or {})
            limited=extra is None
    acc={}
    for (kind,ident),(title,summary) in indexed.items():
        if kind=='account':acc[ident]=account_from_index(p,ident,title,summary)
    vids=[v for typ,v in indexed if typ=='work'][:(3 if p=='dy' else 6)]
    posts=details(p,vids)
    if not limited and not direct and p=='xhs' and '视频' not in q and not any(x[1]['hasStream'] for x in posts.values()):
        more=lookup(p,q+' 视频教程',page)
        limited=more is None
        posts.update(details(p,[v for typ,v in (more or {}) if typ=='work' and v not in vids][:4]))
    if posts:
        scored=score([v for a,v,url in posts.values()],next(iter(posts.values()))[0]['name'] if direct else q,'')['items']
        for v in scored:
            a=posts[v['id']][0]
            owner=acc.setdefault(a['uid'],a)
            owner.update(compact(a))
            owner.setdefault('samples',[]).append(v)
    if not acc:
        if limited:
            with _lock:
                acc={uid:copy.deepcopy(a) for (platform,uid),a in _cards.items()
                     if platform==p and q.lower() in (' '.join([a.get('name',''),a.get('bio','')]+[v['title'] for v in a.get('samples',[])])).lower()}
            if not acc:raise ValueError('公开索引暂时受限或网络不可用，无法确认搜索结果。请稍后重试，或在搜索框直接输入公开作品链接。')
            for a in acc.values():a['cached']=True
            return acc
        if indexed:raise ValueError('找到了公开页面，但平台未提供可核验的作者信息，请改用账号名或公开主页链接。')
        raise ValueError('公开索引没有返回可用的账号或作品。可换用作者名、具体选题或完整的公开链接。')
    for a in acc.values():
        if 'samples' in a:
            a['samples'].sort(key=lambda x:(not x.get('hasStream'),x.get('photo',False)))
    remember_cards(acc)
    return acc

def catalog(data,score):
    p,uid=data['platform'],data['uid']
    with _lock:base=copy.deepcopy(_cards.get((p,uid),{}))
    known=base.pop('samples',[])
    name=base.get('name') or data.get('name','')[:80]
    page=min(5,max(1,int(data.get('cursor') or 1)))
    a={}
    fetched=[]
    import site_session
    reason=''
    source='公开主页'
    if page==1 and site_session.active(p):
        try:
            a,fetched=site_session.sessions[p].profile(uid)
            source='原站主页 · RDA'
        except ValueError as exc:reason=str(exc)
        except Exception:reason='原站主页未能读取。'
    if page==1 and not fetched:
        a,fetched=optional(dy_profile if p=='dy' else xhs_profile,uid) or ({},[])
    base.update(compact(a))
    # Only enrich works present on the account page, never inject keyword hits.
    previous={v['id']:v for v in known}
    rows={}
    for v in fetched:
        if v.get('photo') or v.get('formatUnknown'):continue
        saved=previous.get(v['id'],{})
        rows[v['id']]={**v,**saved} if saved.get('hasStream') else v
    result={}
    if not rows and name:
        source='作者搜索补充'
        query=name+' 抖音' if p=='dy' else name+' 视频'
        result=lookup(p,query,page,natural=p=='dy') or {}
        vids=[v for kind,v in result if kind=='work']
        for owner,v,url in details(p,vids[:(3 if p=='dy' else 6)]).values():
            if owner['uid']==uid and not v.get('photo'):rows[v['id']]=v
    videos=list(rows.values())[:30]
    for v in videos:
        if v.get('secs'):v['duration']='%d:%02d'%divmod(v['secs'],60)
    response=score(videos,data.get('q','')[:100],data.get('focus','')[:100])
    if not videos:notice='未取得主页视频。可登录原站后刷新，或切到「搜索命中」查看已有样本。'
    elif source=='作者搜索补充':notice='主页目录不可用，当前只显示按作者 ID 核对的补充样本，无法确认发布时间顺序。'
    elif len(videos)<30:notice='本次主页只读到 %d 条可识别的视频。'%len(videos)
    else:notice=''
    base.update(platform=p,uid=uid,notice=reason+notice)
    if name and not base.get('name'):base['name']=name
    remember_cards({uid:{**base,'samples':videos}})
    response.update(account=base,catalogSource=source,cursor=str(page+1) if page<5 and result else '')
    return response

def import_share(p,url):
    target=shared_ref(p,url)
    if not target or target[0]!='work':raise ValueError('导入需要具体作品的分享链接，账号主页可在搜索框查询。')
    verified=details(p,[target[1]]).get(target[1])
    if not verified:raise ValueError('平台未向访客返回此视频的公开详情。')
    account,v,source=verified
    if v.get('photo'):raise ValueError('这条链接是图文笔记，请选择视频。')
    if not source:raise ValueError('平台未提供此作品的公开播放源。')
    return dict(platform=p,uid=account['uid'],author=account['name'],videos=[dict(id=v['id'],title=v['title'])])

def download(p,uid,vid,path):
    result=details(p,[vid]).get(vid)
    if not result:raise ValueError('访客页面未返回作者和播放信息，无法判断作品是否公开。')
    owner,v,url=result
    if owner['uid']!=uid:raise ValueError('作品作者与所选账号不符，已停止。')
    if v.get('photo'):raise ValueError('这是图文笔记，不能作为视频拆解。')
    if not url:raise ValueError('平台没有提供访客可用的视频流。')
    try:return src.download_url(url,path,v.get('music',''))
    except requests.RequestException:raise ValueError('视频传输失败，请稍后重试。')

