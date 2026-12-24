const home='http://127.0.0.1:18761/bridge'
chrome.action.onClicked.addListener(()=>chrome.tabs.create({url:home}))
chrome.runtime.onMessage.addListener((req,sender,respond)=>{
 if(sender.url!==home||!sender.tab||sender.id!==chrome.runtime.id||!['dy','xhs'].includes(req.platform)||typeof req.q!=='string')return
 if(req.vid){
  if(req.platform!=='dy'||!/^\d{10,24}$/.test(req.vid))return
  readOwner(req.vid).then(respond,()=>respond({status:'failed',cards:[]}))
  return true
 }
 const uid=req.uid||''
 if(uid&&!(req.platform==='dy'?/^[\w-]{10,150}$/:/^[a-f0-9]{24}$/i).test(uid))return
 readSearch(req.platform,req.q.slice(0,100),uid,req.visible===true).then(respond,()=>respond({status:'failed',cards:[]}))
 return true
})
async function readOwner(vid){
 const url='https://www.douyin.com/video/'+vid
 const tab=(await chrome.windows.create({url,focused:false,width:1280,height:900,type:'normal'})).tabs[0]
 let keep=false
 try{
  await chrome.tabs.update(tab.id,{muted:true})
  for(let i=0;i<15;i++){
   await new Promise(r=>setTimeout(r,850))
   const state=await chrome.tabs.get(tab.id)
   if((await chrome.windows.get(tab.windowId)).focused)keep=true
   if(state.url?.split('?')[0]!==url)continue
   const [{result}]=await chrome.scripting.executeScript({target:{tabId:tab.id},args:[vid],func:id=>{
    if(location.pathname!=='/video/'+id||location.origin!=='https://www.douyin.com')return null
    if(/验证码|请完成验证/.test(document.title))return {status:'login'}
    const box=document.querySelector('[data-e2e="user-info"]')
    const a=[...(box?.querySelectorAll('a[href*="/user/MS"]')||[])].find(el=>el.innerText.trim()&&el.getClientRects().length)||document.querySelector('a[data-e2e="video-author"][href*="/user/MS"]')
    if(!a||a.origin!==location.origin||!a.getClientRects().length)return null
    const author=(a.innerText||a.title||box?.querySelector('a[href*="/user/MS"] ~ a')?.innerText||'').trim().split('\n')[0].replace(/^@/,'').slice(0,65)
    return {status:'ok',profile:a.origin+a.pathname,author}
   }})
   if(result){if(result.status==='login')keep=true;return {...result,cards:[]}}
  }
  return {status:'empty',cards:[]}
 }finally{
  if(!keep)try{const t=await chrome.tabs.get(tab.id);if(!(await chrome.windows.get(tab.windowId)).focused&&t.url?.split('?')[0]===url)await chrome.tabs.remove(tab.id)}catch{}
 }
}
function cardsFromPage(p,uid='',scroll=false){
 const dy=p==='dy',base=dy?'https://www.douyin.com':'https://www.xiaohongshu.com'
 const authorPath=dy?'/user/':'/user/profile/'
 const path=location.pathname.replace(/\/$/,'')
 if(location.origin!==base||(uid?path!==authorPath+uid:!(dy?path.startsWith('/search/'):path==='/search_result')))return {status:'empty',cards:[]}
 const visible=e=>!!e?.getClientRects().length
 const txt=e=>e?.innerText?.trim()||''
 const body=document.body?.innerText||''
 if(!dy&&/电脑设备登录超限|请重新登录|手机号登录|登录探索更多内容/.test(body)&&!document.querySelector('section.note-item'))return {status:'login',cards:[]}
 if(/登录后即可搜索|登录后查看搜索结果|请先登录|登录后查看更多|登录后继续浏览|登录后查看更多笔记|登录后推荐更懂你的笔记/.test(body)&&!document.querySelector('section.note-item,[data-e2e="search-card-video"],[data-e2e="user-post-list"]'))return {status:'login',cards:[]}
 if(/请完成验证|验证码中间页|请登录后查看|登录后即可搜索|登录后查看搜索结果|安全限制|当前网络存在风险|请完成下方验证|验证后继续/.test(document.title+body.slice(0,700))||/登录后即可搜索更多精彩视频|登录后即可查看搜索结果|登录后查看搜索内容|登录后查看完整搜索结果|登录后可查看|登录查看更多搜索结果/.test(body))return {status:'login',cards:[]}
 const number=s=>{
  const m=(s||'').replace(/[\s,，]/g,'').match(/^(?:获赞数|点赞数|点赞|喜欢|赞|播放量?|收藏)?(\d{1,12}(?:\.\d+)?)(万|亿|[kw])?\+?(?:次播放|次点赞|播放|赞|喜欢|收藏|次)?$/i)
  return m?Math.floor(Number(m[1])*({万:1e4,亿:1e8,w:1e4,k:1000}[m[2]?.toLowerCase()]||1)):null
 }
 const metric=(block,sel)=>{
  for(const el of block.querySelectorAll(sel)){
   if(!visible(el)||el.closest('a[href*="/user/"] .name'))continue
   for(const t of [txt(el),el.getAttribute('aria-label'),el.getAttribute('title')]){
    const n=number(t);if(n!=null)return n
   }
  }
  return null
 }
 // A count is a like only when an explicitly labelled element or a heart sits beside it.
 const heartLikes=block=>{
  for(const icon of block.querySelectorAll('svg')){
   if(!visible(icon)||icon.closest('a[href*="/user/"]'))continue
   const parent=icon.parentElement
   const val=number(txt(parent))??(parent.parentElement?.querySelectorAll('svg').length===1?number(txt(parent.parentElement)):null)
   if(val==null)continue
   if(/heart|digg|like|点赞|喜欢/i.test([icon.getAttribute('aria-label'),icon.getAttribute('class'),icon.querySelector('use')?.getAttribute('href'),icon.querySelector('title')?.textContent].join(' ')))return val
   // Two upper lobes, central notch and pointed base. Reject play, comment and star icons.
   for(const path of icon.querySelectorAll('path')){
    const box=path.getBBox(),len=path.getTotalLength()
    if(!len||box.width<1||box.height<1||box.width/box.height<.9||box.width/box.height>1.42)continue
    const shape=Array.from({length:100},(_,i)=>{
     const pt=path.getPointAtLength(len*i/100)
     return [(pt.x-box.x)/box.width,(pt.y-box.y)/box.height]
    })
    const inBand=(x,y,dx,dy)=>shape.some(([a,b])=>Math.abs(a-x)<dx&&Math.abs(b-y)<dy)
    if(inBand(.5,.97,.08,.055)&&inBand(.25,0,.11,.045)&&inBand(.75,0,.11,.045)&&inBand(.5,.13,.035,.087)&&!inBand(.5,0,.04,.047)&&!shape.some(([x,y])=>y>.86&&Math.abs(x-.5)>.22))return val
   }
  }
  return null
 }
 const root=uid?(document.querySelector(dy?'[data-e2e="user-post-list"],[data-e2e="user-post-container"]':'.user-page .feeds-container,.user-page .notes-container,.feeds-container')||document.querySelector('main,.user-page')||document):document
 const links=root.querySelectorAll(dy?'a[href*="/video/"],a[href*="modal_id="],[data-e2e="search-card-video"][data-aweme-id]':'section.note-item a[href]')
 const cards=[],seen=new Set()
 for(const a of links){
  if(!visible(a)||a.closest('aside,nav,[role="dialog"],[data-e2e*="recommend"]'))continue
  const u=new URL(a.href||location.href)
  if(u.origin!==base)continue
  let id=dy?(u.pathname.match(/^\/video\/(\d+)/)?.[1]||u.searchParams.get('modal_id')||a.getAttribute('data-aweme-id')):u.pathname.match(/^\/(?:explore|search_result|discovery\/item)\/([0-9a-f]{24})/i)?.[1]
  if(!dy&&uid&&u.pathname.startsWith(authorPath+uid+'/'))id=u.pathname.split('/')[4]
  if(!id||!(dy?/^\d{10,24}$/:/^[0-9a-f]{24}$/i).test(id)||seen.has(id))continue
  let block=dy?a.closest('[data-e2e="search-card-video"],[data-e2e="user-post-item"],li,[data-e2e="search-result-card"],[id^="waterfall_item_"]'):a.closest('section.note-item')
  if(dy&&!uid&&(!block||!block.querySelector('a[href*="/user/"]'))){
   let node=a.parentElement
   for(let i=0;node&&i<7;i++,node=node.parentElement){
    if(node.querySelectorAll('a[href*="/video/"],a[href*="modal_id="]').length>3)break
    if(node.querySelector('a[href*="/user/"]')){block=node;break}
   }
  }
  if(!block&&uid&&root!==document)block=a
  if(!block||uid&&block.closest('[class*="recommend"]'))continue
  const owners=[...block.querySelectorAll('a[href*="'+authorPath+'"]')].filter(x=>x.origin===base&&(dy?/^\/user\/[\w-]{10,150}\/?$/:/^\/user\/profile\/[a-f0-9]{24}\/?$/i).test(x.pathname))
  const owner=owners.find(el=>txt(el))||owners[0]
  if(!uid&&!owner&&!dy||new Set(owners.map(x=>x.pathname)).size>1||uid&&owner&&owner.pathname.replace(/\/$/,'')!==authorPath+uid)continue
  const lines=txt(a).split(/\n+/).map(x=>x.trim()).filter(Boolean)
  const posted=/^(?:刚刚|昨天|今天|前天|[\d.]+\s*(?:分钟|小时|天|周|月|年)前|\d{1,4}[-./年]\d{1,2}(?:[-./月]\d{1,2}日?)?)$/
  let last=lines.length-1
  if(posted.test(lines[last]))last--
  const byline=dy&&!uid&&!owner&&last>0?lines[last].match(/^@\s*(.{1,65})$/)?.[1]?.replace(/(?:\d+\s*(?:分钟|小时|天|周|月|年)前|刚刚|昨天)$/,'').trim():''
  const name=owner?(txt(owner.querySelector('.name'))||txt(owner)||owner.title||owner.querySelector('img')?.alt||'').split('\n')[0].replace(/^@/,'').slice(0,65):byline
  let from=lines.findIndex(x=>/^(?:\d+:)?\d{1,3}:\d\d$/.test(x))+1
  // Douyin video results put a heart count after duration in reading order.
  // Require the duration, caption and trailing byline to avoid article text.
  const overlay=byline&&from>0&&from+1<last&&from<=3?number(lines[from]):null
  if(from&&number(lines[from])!=null)from++
  const caption=byline?lines.slice(from,last-(lines[last-1]==='@'?1:0)).join(' '):''
  const title=caption||txt(block.querySelector(dy?'[data-e2e="video-desc"],[data-e2e="search-card-video-caption"],h2,h3':'.title,.footer .title'))||a.title||block.querySelector('img[alt]')?.alt||txt(a)
  if(!title||(!uid&&!name))continue
  const pic=block.querySelector('img')?.src||''
  const likes=metric(block,dy?'[data-e2e="search-card-like-count"],[data-e2e="like-count"],[data-e2e="video-like-count"],[data-e2e="user-post-like"],[data-e2e*="like-count"],[data-e2e="video-player-digg"],[data-e2e*="digg"],[aria-label*="点赞"],[aria-label*="喜欢"],[class*="like-count"],[class*="likeCount"]':'.like-wrapper .count,.like-wrapper,[aria-label*="点赞"]')??(dy?heartLikes(block):null)??overlay
  const views=metric(block,'[data-e2e="play-count"],[data-e2e="video-play-count"],[class*="play-count"],[aria-label*="播放量"]')
  const fav=metric(block,'[data-e2e="collect-count"],[aria-label*="收藏"]')
  seen.add(id)
  cards.push({work:base+(dy?'/video/':'/explore/')+id,profile:uid?base+authorPath+uid:owner?.href?.split('?')[0]||'',byline:!!byline,author:name,title:title.length>220?title.slice(0,130)+'…'+title.slice(-89):title,likes,views,fav,pinned:/(^|\n)置顶(\n|$)/.test(txt(block)),video:dy||!!block.querySelector('.play-icon,.video-icon,video,[class*="play-icon"],[class*="video-icon"],[aria-label="视频"],use[href*="play"]'),pic:pic.startsWith('https://')?pic.split('?')[0].slice(0,400):''})
  if(cards.length>=100)break
 }
 if(scroll&&cards.length){
  const tail=[...links].reverse().find(a=>visible(a)&&!a.closest('aside,nav'))
  if(tail)tail.scrollIntoView({block:'end',behavior:'instant'})
  let el=links[0]?.parentElement
  while(el&&el!==document.body&&!(el.scrollHeight>el.clientHeight+10&&/auto|scroll/.test(getComputedStyle(el).overflowY)))el=el.parentElement
  if(!el||el===document.body)el=document.scrollingElement
  el.scrollTo({top:el.scrollHeight,behavior:'instant'})
 }
 const diag=!uid?{works:links.length,authors:document.querySelectorAll('a[href*="/user/"]').length,blocks:document.querySelectorAll('section.note-item,[data-e2e*="search-card"],[id^="waterfall_item_"]').length,stats:cards.filter(c=>c.likes!=null).length}:{}
 return {status:cards.length?'ok':'empty',cards,diag}
}
async function readSearch(p,q,uid='',visible=false){
 const base=p==='dy'?'https://www.douyin.com':'https://www.xiaohongshu.com'
 const url=base+(uid?(p==='dy'?'/user/':'/user/profile/')+uid:p==='dy'?'/search/'+encodeURIComponent(q)+'?type=video':'/search_result?keyword='+encodeURIComponent(q))
 // Douyin defers rendering search results in inactive tabs. Give it its own
 // unfocused window so that the workspace and existing user tabs stay put.
 const matches=urlString=>{
  if(!urlString)return false
  const u=new URL(urlString)
  if(u.origin!==base)return false
  if(uid)return u.pathname.replace(/\/$/,'')===new URL(url).pathname
  if(p==='dy')return u.pathname===new URL(url).pathname&&u.searchParams.get('type')==='video'&&!u.searchParams.has('modal_id')
  return u.pathname==='/search_result'&&u.searchParams.get('keyword')===q
 }
 // Resume the requested search after the user has finished signing in.
 // Reused tabs stay open. Only the selected platform's search URL can match.
 const prior=!uid&&visible?(await chrome.tabs.query({url:base+(p==='dy'?'/search/*':'/search_result*')})).filter(t=>matches(t.url)).sort((a,b)=>(b.lastAccessed||0)-(a.lastAccessed||0))[0]:null
 const tab=prior||(await chrome.windows.create({url,focused:visible,width:1220,height:880,type:'normal'})).tabs[0]
 let close=!prior,idle=0,diag={}
 const cards=new Map()
 try{
  for(let i=0;i<24;i++){
   await new Promise(resolve=>setTimeout(resolve,950))
   const state=await chrome.tabs.get(tab.id)
   const inUse=!visible&&(await chrome.windows.get(tab.windowId)).focused
   if(inUse)close=false
   if(state.status!=='complete'&&i<5)continue
   if(!state.url?.startsWith(base+'/')){if(i<18)continue;close=false;return {status:'failed',cards:[]}}
   if(!matches(state.url)){
    if(i<7)continue
    close=false;return {status:'login',cards:[...cards.values()]}
   }
   const [{result}]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:cardsFromPage,args:[p,uid,!inUse]})
   if(result.status==='login'){
    if(i<10&&!/验证码|验证后继续|请完成验证/.test(state.title||''))continue
    close=false;return {status:'login',cards:[...cards.values()]}}
   diag=result.diag||{}
   if(result.status==='empty'&&visible&&i>=18&&!cards.size){close=false;break}
   if(inUse&&result.status!=='login'&&i>5&&!result.cards.length)break
   let count=cards.size
   for(const c of result.cards){
    const old=cards.get(c.work)
    if(old&&c.likes==null)c.likes=old.likes
    cards.set(c.work,c)
   }
   idle=cards.size>count?0:idle+1
   if(inUse&&cards.size||cards.size>=100||uid&&[...cards.values()].filter(x=>x.video&&!x.pinned).length>=30||idle>=(cards.size?5:12))break
  }
  return {status:cards.size?'ok':'empty',cards:[...cards.values()].slice(0,100),diag}
 }finally{
  if(close)try{const cur=await chrome.tabs.get(tab.id);if((visible||!(await chrome.windows.get(tab.windowId)).focused)&&matches(cur.url))await chrome.tabs.remove(tab.id)}catch{}
 }
}
