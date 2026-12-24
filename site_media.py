"""Fetch only the selected, playable work inside its verified desktop session."""
import contextlib, json, re, time
from urllib.parse import urlsplit,urljoin,parse_qs
from engine import detect,run
import public_web as web
import sources as src
import rda

LIMIT=650*1024**2
BLOCK=4*1024**2
HOSTS={'dy':('.douyinvod.com','.douyin.com','.douyincdn.com','.bytecdn.cn','.zjcdn.com','.amemv.com','.ixigua.com','.iesdouyin.com'),
       'xhs':('.xhscdn.com','.xiaohongshu.com')}
class MediaError(ValueError):pass

def allowed(p,url):
    try:
        u=urlsplit(url)
        return u.scheme=='https' and not u.username and not u.password and u.port in (None,443) and (u.hostname or '').endswith(HOSTS[p])
    except ValueError:return False

def target(p,url,uid,vid):
    u=urlsplit(url)
    if u.scheme!='https' or u.netloc!='www.'+web.HOSTS[p]:return False
    path=u.path.rstrip('/')
    if p=='dy':return path=='/video/'+vid or (path=='/user/'+uid and parse_qs(u.query).get('modal_id')==[vid])
    return path in ('/explore/'+vid,'/search_result/'+vid,'/discovery/item/'+vid,'/user/profile/'+uid+'/'+vid)

def transfer(p,api,url,dest,report):
    start=0;size=None;redirects=0;etag=None
    deadline=time.monotonic()+300
    with dest.open('wb') as f:
        while size is None or start<size:
            if not allowed(p,url):raise MediaError('播放源不属于对应平台，已停止。')
            if time.monotonic()>deadline:raise MediaError('原站传输超时，请稍后重试。')
            headers={'Range':'bytes=%d-%d'%(start,start+BLOCK-1),'Referer':'https://www.'+web.HOSTS[p]+'/'}
            response=api.get(url,headers=headers,timeout=30000,max_redirects=0)
            try:
                h=response.headers
                if response.status in (301,302,303,307,308):
                    redirects+=1
                    if redirects>4 or not h.get('location'):raise MediaError('媒体重定向异常。')
                    url=urljoin(url,h['location']);continue
                if response.status not in (200,206):
                    raise MediaError('原站未允许下载（HTTP %d），请检查登录及作品权限。'%response.status)
                if not h.get('content-type','').lower().split(';')[0].startswith(('video/','application/octet-stream','binary/octet-stream')):
                    raise MediaError('原站未返回视频文件。')
                if etag and h.get('etag')!=etag:raise MediaError('原站文件发生变化，请重新下载。')
                etag=h.get('etag')
                if response.status==206:
                    m=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',h.get('content-range',''))
                    if not m:raise MediaError('原站分段响应不完整。')
                    lo,hi,total=map(int,m.groups())
                    if lo!=start or hi<lo or hi>=total or (size is not None and size!=total):
                        raise MediaError('原站视频分段不连续，已停止。')
                    expected=hi-lo+1;size=total
                else:
                    if start:raise MediaError('原站未返回后续视频分段。')
                    expected=size=src.num(h.get('content-length'))
                if size and size>LIMIT:raise MediaError('视频超过 650 MB。')
                data=response.body()
                if not data or (expected is not None and len(data)!=expected):raise MediaError('原站返回的视频不完整。')
                if start+len(data)>LIMIT:raise MediaError('视频超过 650 MB。')
                if size is None:size=len(data)
                f.write(data);start+=len(data)
                report('RDA · 下载 %.1f / %.1f MB'%(start/1048576,size/1048576),4+int(4*start/size))
            finally:response.dispose()

def check_file(dest,expected=0):
    try:
        info=json.loads(run(['ffprobe','-v','error','-protocol_whitelist','file','-f',detect(dest),
                             '-show_streams','-show_format','-of','json',dest],timeout=20))
        video=next(s for s in info['streams'] if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic'))
        seconds=float(video.get('duration') or info['format']['duration'])
    except Exception:raise MediaError('文件不是可解析的完整视频。')
    if not .4<=seconds<=1800:raise MediaError('请使用 0.4 秒至 30 分钟的视频。')
    if expected and abs(seconds-expected)>max(3,expected*.05):raise MediaError('文件时长与所选作品不符，已停止。')
    if not any(s['codec_type']=='audio' for s in info['streams']):return False
    return True

DETAIL=r"""dy=>{
 const body=document.body?.innerText||''
 const alerts=[...document.querySelectorAll('[role="dialog"],.login-container,.login-modal')].filter(e=>e.getClientRects().length).map(e=>e.innerText).join('')
 if(/请完成验证|安全验证|登录后查看|请先登录|登录后观看|扫码登录|当前网络存在风险/.test(document.title+body.slice(0,180)+alerts))return {problem:'请在原站完成登录或验证，再重试该任务。'}
 if(/作者已关闭下载|作者不允许下载|禁止下载|暂不支持下载|已设置为私密|仅好友可见|作品已删除|笔记已删除|无权查看|付费后观看/.test(body))return {problem:'原站限制观看或下载，无法处理该作品。'}
 const root=document.querySelector(dy?'[data-e2e="video-detail"],[data-e2e="feed-active-video"]':'#noteContainer,.note-detail-mask .note-container,.note-container')||document
 const aSel=dy?'[data-e2e="user-info"] a[href*="/user/"],[data-e2e="video-author"] a[href*="/user/"],a[data-e2e="video-author"]':'.author a[href*="/user/profile/"],.author-wrapper a[href*="/user/profile/"],.username[href*="/user/profile/"]'
 const valid=a=>a.origin===location.origin&&a.getClientRects().length&&!a.closest('section.note-item,[class*="comment"],[class*="reply"],[class*="recommend"],aside,nav,[class*="related"]')
 let links=[]
 if(dy){
   links=[...root.querySelectorAll(aSel)].filter(valid)
   if(!links.length&&root!==document)links=[...document.querySelectorAll(aSel)].filter(valid)
 }else{
   for(const sel of ['.author-container','.note-content .author-wrapper','.author-wrapper','.author']){
     const group=[...root.querySelectorAll(sel)].find(el=>[...el.querySelectorAll('a[href*="/user/profile/"]')].some(valid))
     if(group){links=[...group.querySelectorAll('a[href*="/user/profile/"]')].filter(valid);break}
   }
   if(!links.length&&root!==document)links=[...root.querySelectorAll('a.username[href*="/user/profile/"]')].filter(valid)
 }
 const owners=[...new Set(links.map(a=>a.origin+a.pathname))]
 const videos=[...root.querySelectorAll('video')].filter(e=>e.getClientRects().length&&e.clientWidth>40&&e.clientHeight>40)
 if(videos.length!==1)return {owners}
 const v=videos[0]
 if(v.mediaKeys||v.controlsList?.contains('nodownload'))return {problem:'播放器限制下载，已停止。'}
 const urls=[v.currentSrc,v.src,...[...v.querySelectorAll('source')].map(s=>s.src),document.querySelector('meta[property="og:video"],meta[name="og:video"]')?.content].filter(Boolean)
 return {owners,urls,duration:Number.isFinite(v.duration)?v.duration:0,ready:v.readyState>=1,blob:v.currentSrc.startsWith('blob:'),music:root.querySelector('[data-e2e="video-music"],.music-info')?.innerText?.slice(0,120)||''}
}"""

def original_link(page,p,uid,vid):
    # The site's own card may include temporary navigation parameters. Never persist or return these to the UI.
    origin='https://www.'+web.HOSTS[p]
    profile=origin+('/user/' if p=='dy' else '/user/profile/')+uid
    direct=origin+('/video/' if p=='dy' else '/explore/')+vid
    if p=='dy':return direct
    try:
        page.goto(profile,wait_until='domcontentloaded',timeout=14000)
        for i in range(14):
            page.wait_for_timeout(600)
            if page.url.split('?')[0].rstrip('/')!=profile:break
            links=page.locator('section.note-item a[href*="'+vid+'"]').evaluate_all('els=>els.filter(e=>e.getClientRects().length).map(e=>e.href)')
            for href in links:
                if target(p,href,uid,vid):return href
            if i>=2:rda.scroll(page,p)
    except Exception:pass
    return direct

def download(session,uid,vid,path,report):
    p=session.p
    if not src.keycheck(p,uid) or not src.valid_video(p,vid):raise MediaError('作品标识无效。')
    page=session.ctx.new_page()
    dest=path/'rda.part'
    try:
        report('RDA · 定位原站作品',2)
        url=original_link(page,p,uid,vid)
        page.goto(url,wait_until='domcontentloaded',timeout=20000)
        report('RDA · 核对作品、作者和播放状态',3)
        mismatch=0
        for _ in range(24):
            page.wait_for_timeout(600)
            if not target(p,page.url,uid,vid):raise MediaError('原站跳转到其他页面，请在原站窗口检查登录和作品权限。')
            result=page.evaluate(DETAIL,p=='dy')
            if result.get('problem'):raise MediaError(result['problem'])
            owners={web.ref(p,s) for s in result.get('owners',[])}-{None}
            mismatch=mismatch+1 if owners and owners!={('account',uid)} else 0
            if mismatch>=4 and result.get('ready'):raise MediaError('作品署名与所选作者不一致，未下载。')
            if owners=={('account',uid)} and result.get('ready') and result.get('urls'):break
        else:
            if not owners:raise MediaError('原站作品页没有显示可核实的作者，请刷新作者主页再选片。')
            if len(owners)>1:raise MediaError('署名区显示多个账号，无法确认单一作者，未下载。')
            if owners!={('account',uid)}:raise MediaError('原站作者与选择的账号不一致，未下载。')
            raise MediaError('原站播放器没有就绪，请检查作品是否为视频及登录状态。')
        if not target(p,page.url,uid,vid):raise MediaError('播放页面已变化，请重试。')
        urls=list(dict.fromkeys(u for u in result['urls'] if allowed(p,u)))
        if not urls:raise MediaError('播放器仅提供分段或受限播放，未找到可直接保存的视频文件。')
        for url in urls[:3]:
            transfer(p,page.request,url,dest,report)
            sound=check_file(dest,result.get('duration'))
            if sound:break
        dest.replace(path/'input.bin')
        return result.get('music','')
    except MediaError:raise
    except Exception:raise MediaError('原站页面或视频传输中断，请检查登录窗口和网络后重试。')
    finally:
        with contextlib.suppress(OSError):dest.unlink(missing_ok=True)
        with contextlib.suppress(Exception):page.close()
