"""Read public work cards in the dedicated desktop browser only."""
import re, time
from urllib.parse import urlsplit
import public_web as web
import sources as src

PROFILE_JS=r"""({dy,uid})=>{
 const txt=e=>e?.innerText?.trim()||''
 const challenge=/请完成验证|验证码中间页|请登录后查看|安全限制|当前网络存在风险|请完成下方验证|登录后查看作品/
 if(challenge.test(document.title+'\n'+txt(document.body).slice(0,350)))return {blocked:true}
 const scope=document.querySelector(dy?'[data-e2e="user-post-list"],[data-e2e="user-post-container"]':'.user-page .feeds-container,.user-page .notes-container,.user-page .feeds-tab-container,.feeds-container')
 const root=scope||document.querySelector('main,.user-page,#userDom')||document
 const items=[]
 for(const a of root.querySelectorAll(dy?'a[href*="/video/"]':'section.note-item a[href]')){
   if(!a.getClientRects().length||a.origin!==location.origin)continue
   const path=a.pathname.split('/').filter(Boolean)
   const id=dy&&path[0]==='video'&&path.length===2?path[1]:!dy&&['explore','discovery'].includes(path[0])?path.at(-1):!dy&&path[0]==='user'&&path[1]==='profile'&&path[2]===uid&&path.length===4?path[3]:''
   if(!id)continue
   const block=a.closest(dy?'[data-e2e="user-post-item"],li,[data-e2e="user-post-list-item"]':'section.note-item')||(scope?a:null)
   if(!block||block.closest('aside,nav,[class*="recommend"],[data-e2e*="recommend"],[role=dialog]'))continue
   if([...block.querySelectorAll('a[href*="/user/"]')].some(link=>{
       const bits=link.pathname.split('/').filter(Boolean)
       return bits[0]==='user'&&(dy?bits[1]:bits[2])!==uid
   }))continue
   const img=block.querySelector('img')
   const title=txt(block.querySelector('[data-e2e="video-desc"],.title,h2,h3'))||a.title||img?.alt||txt(a).split('\n').filter(s=>s!=='置顶'&&!/^[\d.:万亿]+$/.test(s)).join(' ')
   const duration=txt(block).match(/(?:^|\s)(\d{1,3}:\d\d)(?:\s|$)/)?.[1]
   const video=dy||!!duration||!!block.querySelector('.play-icon,.video-icon,video,[class*="play-icon"],[class*="video-icon"],[aria-label="视频"],use[href*="play"]')
   const like=txt(block.querySelector('.like-wrapper .count,[data-e2e="video-like-count"],[data-e2e="user-post-like"],[data-e2e="like-count"]'))
   items.push({id,title:title.slice(0,230),pic:(img?.currentSrc||img?.src||'').split('?')[0],like,video,duration,pinned:/(^|\n)置顶(\n|$)/.test(txt(block))})
 }
 const header=document.querySelector(dy?'[data-e2e="user-detail"],[data-e2e="user-info"]':'.user-page .user-info,.user-page .user')
 const name=txt(header?.querySelector(dy?'[data-e2e="user-title"],h1':'.user-name'))
 const bio=txt(header?.querySelector(dy?'[data-e2e="user-signature"]':'.user-desc'))
 const fans=txt(header).match(/粉丝\s*([\d.]+[万亿]?)|([\d.]+[万亿]?)\s*粉丝/)
 return {items,name:name.slice(0,65),bio:bio.slice(0,240),followers:fans?.[1]||fans?.[2]}
}"""

SCROLL_JS="""dy=>{
 const card=document.querySelector(dy?'[data-e2e="user-post-list"],[data-e2e="search-card-video"],a[href*="/video/"]':'section.note-item')
 let el=card?.parentElement
 while(el&&el!==document.body){
   if(el.scrollHeight>el.clientHeight+10&&/auto|scroll/.test(getComputedStyle(el).overflowY))break
   el=el.parentElement
 }
 if(!el||el===document.body)el=document.scrollingElement
 el.scrollBy(0,Math.max(360,el.clientHeight*.87))
}"""

def scroll(page,p):
    page.evaluate(SCROLL_JS,p=='dy')

def read_profile(p,page,uid):
    if p not in ('dy','xhs') or not src.keycheck(p,uid):raise ValueError('无效账号。')
    path=('/user/' if p=='dy' else '/user/profile/')+uid
    origin='https://www.'+web.HOSTS[p]
    page.goto(origin+path,wait_until='domcontentloaded',timeout=16000)
    cards={};info={}
    idle=0
    end=time.monotonic()+20
    for _ in range(24):
        if time.monotonic()>end:break
        page.wait_for_timeout(680)
        u=urlsplit(page.url)
        if u.scheme+'://'+u.netloc!=origin or u.path.rstrip('/')!=path:
            raise ValueError('原站未停留在目标主页，无法核实账号。')
        response=page.evaluate(PROFILE_JS,dict(dy=p=='dy',uid=uid))
        if response.get('blocked'):raise ValueError('原站要求登录或验证，请在登录窗口完成后重新启用。')
        info.update(web.compact(dict(name=web.text(response.get('name')),bio=web.text(response.get('bio')),followers=src.num(response.get('followers')))))
        before=len(cards)
        for card in response['items']:
            vid=card['id']
            if not src.valid_video(p,vid):continue
            if vid not in cards or not cards[vid].get('title'):cards[vid]=card
        idle=0 if len(cards)>before else idle+1
        if sum(c['video'] and not c['pinned'] for c in cards.values())>=30 or idle>=(5 if cards else 12):break
        if cards:scroll(page,p)
    rows=[]
    for c in sorted(cards.values(),key=lambda c:c['pinned']):
        if not c['video']:continue
        duration=c.get('duration') or ''
        secs=None
        if re.fullmatch(r'\d+:\d\d',duration):
            m,s=duration.split(':');secs=int(m)*60+int(s)
        rows.append(web.row(c['id'],c['title'] or '视频作品',c['pic'],c['like'],secs=secs,
            duration=duration,fromBrowser=True,pinned=c['pinned']))
        if len(rows)==30:break
    if not rows:raise ValueError('该主页没有读到带视频标识的公开作品。')
    return info,rows
