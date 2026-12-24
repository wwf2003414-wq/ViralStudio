"""Account discovery, public catalogs and user-selected media only."""
import os,re,time,json,sys,subprocess
from urllib.parse import urlsplit,urljoin
from collections import Counter
from threading import Lock
from engine import requests,run,terms

token=os.getenv('TIKHUB_API_KEY') or os.getenv('TIKHUB_TOKEN','')
DY='douyin/app/v3/'
XHS='xiaohongshu/app_v2/'
media={}
names={}
lock=Lock()
def configure(s):
    global token
    if s and not re.fullmatch(r'[\x21-\x7e]{8,600}',s):raise ValueError('请填写有效密钥，不能包含空格。')
    token=s
    return {'configured':bool(token)}

def hub(path,params,post=False):
    if not token:raise ValueError('此数据源需要连接 TikHub，请在面板内配置。')
    try:
        r=requests.request('POST' if post else 'GET','https://api.tikhub.io/api/v1/'+path,
            headers={'Authorization':'Bearer '+token},timeout=30,allow_redirects=False,**({'json':params} if post else {'params':params}))
        if r.status_code!=200:raise ValueError('数据源拒绝请求（%s），请检查密钥、余额和接口权限。'%r.status_code)
        obj=r.json()
    except requests.RequestException:raise ValueError('TikHub 连接失败，请稍后重试。')
    if obj.get('code',200) not in (0,200,'200') or not isinstance(obj.get('data'),dict):raise ValueError('数据源未返回可用内容，已停止请求。')
    dat=obj['data']
    for _ in range(2):
        if isinstance(dat.get('data'),dict):dat=dat['data']
    return dat

def first(obj,*keys):
    if isinstance(obj,dict):
        for k in keys:
            if obj.get(k)!=None and obj[k]!='':return obj[k]
    return None
def link(o):
    if isinstance(o,str):
        if o.startswith('//'):return 'https:'+o
        return re.sub('^http:','https:',o) if o.startswith(('http://','https://')) else ''
    if isinstance(o,list):return next((u for t in o if (u:=link(t))),'')
    return link(first(o,'master_url','masterUrl','url_list','url','url_default','urlDefault','url_pre','info_list')) if isinstance(o,dict) else ''
def num(o):
    if o is None:return None
    try:
        s=str(o).replace(',','').strip('+')
        return int(float(s.rstrip('万亿wW'))*(1e8 if '亿' in s else 1e4 if re.search('[万wW]',s) else 1))
    except Exception:return None
def keycheck(platform,aid):
    patterns={'yt':r'UC[\w-]{22}','bili':r'\d{1,22}','dy':r'[A-Za-z0-9_-]{10,150}','xhs':r'[a-fA-F0-9]{24}'}
    return bool(platform in patterns and re.fullmatch(patterns[platform],aid))
def creator(kind,aid,name,**kw):
    return dict(platform=kind,uid=str(aid),name=name or '未命名账号',**kw)
def norm_account(p,row):
    u=first(row,'user_info','user','userInfo','author') or row
    return creator(p,first(u,'sec_uid','sec_user_id') if p=='dy' else first(u,'user_id','userid','id','userId'),
      first(u,'nickname','nick_name','name','nickName'),bio=first(u,'signature','desc','desc_text','description') or '',
      handle=first(u,'unique_id','red_id','redId','short_id'),avatar=link(first(u,'avatar_thumb','images','image','avatar','imageb','image_url')),
      followers=num(first(u,'follower_count','fans','fans_count','fansCount','fans_num','fansNum','fans_total')),total=num(first(u,'aweme_count','note_count','notes_count')))
def discover(p,q,direction,find,score=None,provider='public',page=1):
    if not q:raise ValueError('请先填写关键词。')
    if p in ('dy','xhs') and provider!='hub':
        import public_web
        acc=public_web.search(p,q,score,page)
    elif p in ('dy','xhs'):
        data=hub('douyin/search/fetch_user_search_v2',dict(keyword=q,cursor=0),True) if p=='dy' else hub(XHS+'search_users',dict(keyword=q,page=1))
        rows=first(data,'user_list','users','items','list','user_infos') or []
        candidates=[norm_account(p,a) for a in rows if isinstance(a,dict)]
        acc={a['uid']:a for a in candidates if keycheck(p,a['uid'])}
    elif p in ('yt','bili'):
        acc={}
        for v in find(q,direction,'totalrank',p)['items']:
            aid=str(v.get('uid',''))
            if not keycheck(p,aid):continue
            a=acc.setdefault(aid,creator(p,aid,v['author'],handle=v.get('handle'),samples=[],bio=''))
            a['samples'].append(v)
    else:raise ValueError('未知平台。')
    words=terms(q) or [q.lower()]
    focus=terms(direction) or ([direction.lower()] if direction else [])
    for a in acc.values():
        a['provider']='hub' if p in ('dy','xhs') and provider=='hub' else 'public'
        if p=='bili':names[a['uid']]=a['name']
        samples=a.get('samples',[])
        text=' '.join([str(a.get('name')),str(a.get('bio')),str(a.get('handle'))]+[s['title'] for s in samples]).lower()
        a['hits']=[w for w in dict.fromkeys(words+focus) if w in text]
        a['match']=100 if q.startswith('https://') else round(100*sum(w in text for w in words+focus)/len(words+focus))
        a['top']=max((v['views'] or 0 for v in samples),default=0)
    return sorted(acc.values(),key=lambda x:(any(v.get('hasStream') for v in x.get('samples',[])),x['match'],x['top']),reverse=True)

def yt_catalog(uid,kind,page):
    tab='shorts' if kind=='shorts' else 'videos'
    try:
        data=json.loads(run([sys.executable,'-X','utf8','-m','yt_dlp','--ignore-config','--no-cache-dir','--flat-playlist','-J','--playlist-start',str(page*30+1),'--playlist-end',str((page+1)*30),'--socket-timeout','12','--extractor-retries','1','https://www.youtube.com/channel/'+uid+'/'+tab],timeout=45))
    except Exception:raise ValueError('未获取到此栏目，可能没有公开作品。可切换常规视频和 Shorts。')
    av=next((t['url'] for t in data.get('thumbnails',[]) if 'avatar' in str(t.get('id'))),'')
    a=creator('yt',uid,data.get('channel') or data.get('uploader'),bio=data.get('description',''),avatar=av,followers=data.get('channel_follower_count'),handle=data.get('uploader_id'))
    rows=[]
    for v in data.get('entries',[]):
        if not v or not re.fullmatch(r'[\w-]{11}',v.get('id','')) or v.get('live_status') in ('is_live','is_upcoming'):continue
        rows.append(dict(id=v['id'],title=v['title'],views=v.get('view_count'),secs=num(v.get('duration')),fav=None,pic='https://i.ytimg.com/vi/'+v['id']+'/hqdefault.jpg'))
    return a,rows,str(page+1) if len(data.get('entries',[]))==30 else ''

def bili_catalog(uid,page,name,find):
    try:
        dat=requests.get('https://api.bilibili.com/x/space/arc/search',params={'mid':uid,'ps':30,'order':'pubdate','pn':page+1},timeout=6).json()['data']
        vs=dat['list']['vlist']
        a=creator('bili',uid,vs[0]['author'],total=dat.get('page',{}).get('count'))
        rows=[dict(id=v['bvid'],title=v['title'],views=num(v.get('play')),duration=v.get('length'),fav=None,pic=link(v.get('pic'))) for v in vs]
        return a,rows,str(page+1) if len(rows)==30 else ''
    except Exception:
        name=names.get(uid,name)
        if page or not name:raise ValueError('哔哩哔哩暂未提供该账号作品列表。')
        try:
            rows=[v for v in find(name,'','pubdate','bili')['items'] if str(v['uid'])==uid]
            if not rows:raise ValueError()
            return creator('bili',uid,rows[0]['author'],notice='主页目录暂不可用，已按作者名补充公开搜索结果并核对账号 ID。以下为匹配样本，不代表账号全部作品。'),rows,''
        except Exception:raise ValueError('暂时无法从哔哩哔哩补充此账号的作品。')

def trackinfo(d):
    music=d.get('music') or d.get('music_info') or {}
    if isinstance(music,dict):return ' · '.join(str(x) for x in (first(music,'title','name','music_name'),first(music,'author','artist','singer')) if x)
    return ''
def media_url(d):
    if isinstance(d,list):return next((u for x in d if (u:=media_url(x))),'')
    if not isinstance(d,dict):return ''
    for k in ('play_addr','playAddr','master_url','masterUrl','play_url','video_url','url_list'):
        if k in d and (u:=link(d[k])):return u
    for k in ('video','media','stream','h264','h265','h266','streams','videos','video_info','videoInfo','note','notes','items','note_card','note_list','data','aweme_detail','aweme_list'):
        if k in d and (u:=media_url(d[k])):return u
    return ''
def remember(p,vid,url,music):
    with lock:
        for key,m in list(media.items()):
            if time.time()-m[0]>1800:media.pop(key,None)
        media[p,vid]=(time.time(),url,music)
def hub_catalog(p,uid,cursor,kind):
    dy=p=='dy'
    data=hub(DY+'fetch_user_post_videos',dict(sec_user_id=uid,max_cursor=int(cursor or 0),count=30,sort_type=int(kind=='hot'))) if dy else hub(XHS+'get_user_posted_notes',dict(user_id=uid,cursor=cursor))
    posts=first(data,'aweme_list','notes','items','note_list') or []
    rows=[]
    a={}
    for obj in posts:
        v=obj.get('note_card') or obj
        if not a and (u:=first(v,'author','user','user_info')):
            a=norm_account(p,u)
            a['uid']=uid
        vid=str(first(v,'aweme_id','note_id','id') or obj.get('id',''))
        if not valid_video(p,vid):continue
        video=v.get('video') or v.get('video_info') or {}
        if (dy and (v.get('images') or not video)) or (not dy and not video and str(v.get('type')) not in ('video','2')):continue
        pic=link(first(video,'cover','origin_cover')) or link(first(v,'cover','image_list','images_list','images'))
        stat=v.get('statistics') or v.get('interact_info') or v
        dur=num(first(video,'duration','time') or v.get('duration'))
        if dur and (dy or dur>7200):dur=round(dur/1000)
        music=trackinfo(v)
        remember(p,vid,media_url(video),music)
        date=num(first(v,'create_time','time','timestamp'))
        rows.append(dict(id=vid,title=(first(v,'title','display_title','desc') or '视频作品')[:260],pic=pic,secs=dur,
          date=time.strftime('%Y-%m-%d',time.localtime(date/1000 if date>1e11 else date)) if date else '',
          views=num(first(stat,'play_count','view_count')) or None,likes=num(first(stat,'digg_count','liked_count','likes','likes_count')),
          fav=num(first(stat,'collect_count','collected_count','collected')),music=music))
    nex=first(data,'max_cursor','cursor','next_cursor') or (first(posts[-1],'cursor','note_id','id') if posts and not dy else '')
    return a,rows,str(nex) if nex and str(nex)!=cursor and data.get('has_more',1) else ''
def valid_video(p,v):
    pattern={'dy':r'\d{10,24}','xhs':'[0-9a-fA-F]{24}','yt':r'[\w-]{11}','bili':'BV[0-9a-zA-Z]{10}'}
    return p in pattern and bool(re.fullmatch(pattern[p],v))
def catalog(data,score,find=None):
    p=data['platform']
    uid=data['uid']
    if not keycheck(p,uid):raise ValueError('账号标识不正确。')
    c=str(data.get('cursor') or '')[:100]
    kind=data.get('kind','videos')
    if p=='yt':a,rows,nex=yt_catalog(uid,kind,int(c or 0))
    elif p=='bili':a,rows,nex=bili_catalog(uid,int(c or 0),data.get('name','')[:100],find)
    elif data.get('provider')!='hub':
        import public_web
        return public_web.catalog(data,score)
    else:a,rows,nex=hub_catalog(p,uid,c,kind)
    for v in rows:
        v['tags']=list(dict.fromkeys(terms(v['title'])))[:10]
        if v.get('secs'):v['duration']='%d:%02d'%divmod(v['secs'],60)
    result=score(rows,data.get('q','')[:100],data.get('focus','')[:100])
    result.update(account=a,cursor=nex,catalogSource='作者搜索补充' if a.get('notice') else '主页目录')
    return result

def download_hub(p,vid,path):
    stamp,url,music=media.get((p,vid),(0,'',''))
    if not url or time.time()-stamp>1200:
        if p=='dy':
            body=hub(DY+'fetch_one_video',{'aweme_id':vid})
            music=trackinfo(body.get('aweme_detail') or {}) or music
        else:body=hub(XHS+'get_notes_detail_batch',dict(notes=[vid]),True)
        url=media_url(body)
    return download_url(url,path,music)

def download_url(url,path,music):
    if not url:raise ValueError('平台没有提供这条作品的可用视频地址。')
    for _ in range(5):
        parsed=urlsplit(url)
        if parsed.scheme!='https' or not (parsed.hostname or '').endswith(('.douyinvod.com','.douyin.com','.amemv.com','.snssdk.com','.bytecdn.cn','.byteimg.com','.xiaohongshu.com','.xhscdn.com','.xhslink.com','.ixigua.com','.zjcdn.com','.douyincdn.com','.iesdouyin.com','.byteoversea.com','.bytedance.com')):
            raise ValueError('平台视频地址不在允许的媒体域名内，未下载。')
        with requests.get(url,stream=True,allow_redirects=False,timeout=30) as r:
            if r.is_redirect:
                url=urljoin(url,r.headers['Location'])
                continue
            if not r.ok:raise ValueError('视频地址已过期或不可下载，请刷新作品列表。')
            if 'text/' in r.headers.get('Content-Type','') or 'json' in r.headers.get('Content-Type',''):
                raise ValueError('作品没有返回可用视频流。')
            with (path/'input.bin').open('wb') as f:
                for chunk in r.iter_content(256*1024):
                    if f.tell()+len(chunk)>650*1024**2:raise ValueError('视频超过 650 MB。')
                    f.write(chunk)
            return music
    raise ValueError('平台未返回视频文件。')


def hub_works(p,q):
    # One opt-in keyword request. Never silently spend credits on expanded queries.
    dy=p=='dy'
    data=hub('douyin/search/fetch_video_search_v2',dict(keyword=q,cursor=0,sort_type='0',publish_time='0',filter_duration='0',
        content_type='1',search_id='',backtrace=''),True) if dy else hub(XHS+'search_notes',dict(keyword=q,page=1,note_type='视频笔记'))
    out=[]
    for obj in first(data,'business_data','items','notes','aweme_list','note_list') or []:
        if not isinstance(obj,dict):continue
        container=obj.get('data') or obj
        if not isinstance(container,dict):continue
        v=container.get('aweme_info') or container.get('note_card') or container.get('note') or container
        if not isinstance(v,dict):continue
        vid=str(first(v,'aweme_id','note_id','id') or obj.get('id',''))
        a=norm_account(p,v)
        if not keycheck(p,a['uid']) or not valid_video(p,vid):continue
        video=v.get('video') or v.get('video_info') or {}
        if v.get('images') and dy or not isinstance(video,dict):continue
        url=media_url(video)
        stat=v.get('statistics') or v.get('interact_info') or v
        title=str(first(v,'title','display_title','desc') or '视频作品')
        topics=[str(first(t,'cha_name','name','tag_name')) for t in first(v,'cha_list','tag_list','topics') or [] if isinstance(t,dict)]
        remember(p,vid,url,trackinfo(v))
        out.append((a,dict(id=vid,title=title[:240],longTitle=title[:1500],shortTitle=first(v,'display_title','short_title') or '',
            description=str(v.get('desc') or '')[:4000],topics=topics,tags=terms(title)[:10],views=num(stat.get('play_count')) or None,
            likes=num(first(stat,'digg_count','liked_count','likes')),fav=num(first(stat,'collect_count','collected_count')),
            pic=link(first(video,'cover','origin_cover')) or link(first(v,'cover','image_list','images_list')),**({'hasStream':True} if url else {}))))
    return out

