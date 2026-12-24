const platformNames={yt:'YouTube',bili:'哔哩哔哩',dy:'抖音',xhs:'小红书'}
const savedAccounts=JSON.parse(localStorage.getItem('studioAccounts')||'{}')
const accountKey=a=>a.platform+':'+a.uid
const isHub=p=>p==='dy'||p==='xhs'
let catalogSource=''
let candidates=[],results=[],params={},current=null,works=[],selected=new Set(),nextCursor='',section='videos',back='home',sortKey='default',filter='',connected=false
const post=(path,data)=>api(path,JSON.stringify(data))
let paid=false,browserSearch=false,bothPaid=false
let onlyVideo=false,pageNumber=1
const withVideo=a=>a.samples?.some(v=>v.hasStream)
const provider=p=>(isHub(p)||(p==='all'&&bothPaid))&&paid&&connected?'hub':'public'
function info(){
 const p=inputs().platform
 $('#statusText').textContent=provider(p)==='hub'?'TikHub · 按调用计费':isHub(p)?'公开检索 · 无需密钥':'按公开作品发现账号'
 $('#q').placeholder=isHub(p)?'输入选题、账号名或完整主页、作品链接':'输入账号名称、赛道或选题关键词'
 $('#q').maxLength=isHub(p)||p==='all'?250:100
 connectorInfo()
}
$('#platform').onchange=info
$('#mode').onchange=info
info()
checkCurrent()
api('/settings').then(x=>{connected=x.configured;clients=x.clients||{};info()}).catch(()=>say('无法连接数据源服务'))
function settings(){
 dialog('数据源设置',`<button class="outline" onclick="modal.close();sitePanel()">登录抖音或小红书原站</button><h3 style="margin-top:18px">内容检索</h3><p>Agent 会在公开网络寻找作品，结合平台检索和公开文章，按作品归并作者。抖音和小红书还会查询 360 索引。小红书检索可参考公开转载频道和行业日报，检索词会发往公开网络。原站、公开引用和待核验线索分开标记。</p>
 <label class="check"><input type="checkbox" id="browserSearch" ${browserSearch?'checked':''}> 使用已安装的浏览器连接扩展（备选）</label>
 <p id="bridgeState">正在检查浏览器连接…</p>
 <details><summary>备选 · 连接你常用的 Chrome 或 Edge</summary>
 <p>在扩展管理页打开开发者模式，选择「加载已解压的扩展程序」，选下面的文件夹。点击扩展图标，按「启用本次连接」，保持连接页打开。平台需要登录时，请在对应浏览器的官方网站完成。</p><input readonly style="width:100%" id="bridgePath" onclick="this.select()" value="C:&#92;Users&#92;admin&#92;Documents&#92;ChatGPT&#92;myself&#92;ViralStudio&#92;browser-connector"><p>仅在你勾选后，用后台标签读取这次查询的作品卡片，不读取 Cookie。连接仅对本页生效。</p></details>
 <details ${paid?'open':''}><summary>可选 · TikHub 付费接口</summary>
 <p>勾选后单平台搜索调用一次，主页和下载可能产生额外费用。按次计费，需主动勾选，刷新页面后恢复公开检索。密钥仅保留在本机服务内存中。</p>
 <label>API 密钥<input type="password" id="secret" autocomplete="off" placeholder="粘贴 TikHub API Key"></label>
 <label class="check"><input id="optPaid" type="checkbox" ${paid?'checked':''}> 本页启用付费接口</label><label class="check"><input type="checkbox" id="bothPaid" ${bothPaid?'checked':''}> 全网搜索也调用抖音和小红书接口，每次各 1 次</label></details>
 <div class="warn" id="seterr"></div><div class="actions"><button class="primary" onclick="configure(false)">保存设置</button>${connected?'<button class="outline" onclick="configure(true)">清除密钥</button>':''}</div>`)
 const state=$('#bridgeState')
 api('/bridge/state').then(x=>state.textContent=x.online?'浏览器已连接 · 搜索时可读取官方结果页':'浏览器未连接 · 可按下方说明启用').catch(()=>state.textContent='连接状态暂不可用')
}
async function configure(remove){
 try{
 let key=$('#secret').value.trim()
 if(!remove&&$('#optPaid').checked&&!connected&&!key)throw Error('请取消付费选项使用公开检索，或配置可选接口。')
 if(key||remove)connected=(await post('/settings',{key:remove?'':key})).configured
 paid=!remove&&connected&&$('#optPaid').checked
 bothPaid=paid&&$('#bothPaid').checked
 browserSearch=$('#browserSearch').checked
 $('#secret').value='';modal.close();info();say('已更新本机设置')
 }catch(e){$('#seterr').textContent=e.message}
}
const searchAction=()=>params.provider==='hub'?'<button class="outline" onclick="settings()">数据源设置</button>':'<button class="primary" type="submit" form="form">重新检索</button>'
$('#form').onsubmit=async e=>{
 e.preventDefault()
 params=inputs()
 if(!params.q)return
 onlyVideo=false;pageNumber=1
 searched=true;results=[];layout('home');const id=serial
 research=null
 const direct=/https?:\/\//i.test(params.q)
 if(direct&&params.platform==='all'){
  if(/douyin\.com/i.test(params.q))params.platform='dy'
  else if(/xiaohongshu\.com|xhslink\./i.test(params.q))params.platform='xhs'
  else return empty('请选择平台','可输入抖音或小红书的公开链接。')
 }
 params.provider=provider(params.platform)
 params.payBoth=bothPaid;params.browser=browserSearch
 if($('#mode').value==='content'&&!direct)return runResearch(id)
 empty('正在查找「'+params.q+'」',isHub(params.platform)&&params.provider==='public'?'读取公开页面，核验作品作者。通常需要几秒到几十秒。':'获取账号和匹配作品…')
 try{
 const r=await post('/accounts',params)
 if(id!==serial)return
 results=r.map(a=>({...a,q:params.q.startsWith('https://')?a.name:params.q,focus:params.focus}))
 accountList('home')
 }catch(e){if(id===serial)empty('未能读取账号',e.message+(e.message.includes('公开索引暂时受限')?' 相同查询会暂停约 1 分钟。':''),searchAction())}
}
function avatar(a){
 return `<span class="avatar">${esc(a.name.slice(0,1))}${a.avatar?'<img referrerpolicy="no-referrer" src="'+esc(a.avatar)+'" onerror="this.remove()">':''}</span>`
}
async function moreAccounts(){
 const serialBefore=serial,button=$('#moreAccounts')
 button.disabled=true;button.textContent='正在核对新作品…'
 try{
  const r=await post('/accounts',{...params,page:pageNumber+1})
  if(serialBefore!==serial)return
  pageNumber++
  let n=results.length
  for(const item of r){
   let old=results.find(x=>x.uid===item.uid)
   if(!old)results.push({...item,q:params.q,focus:params.focus})
   else if(item.samples){
    old.samples=[...new Map([...(old.samples||[]),...item.samples].map(v=>[v.id,v])).values()].sort((a,b)=>Number(b.hasStream)-Number(a.hasStream))
   }
  }
  results.sort((a,b)=>Number(!!withVideo(b))-Number(!!withVideo(a))||b.match-a.match)
  accountList('home')
  say(results.length===n?'已合并重复账号，暂未发现新账号':'新增 '+(results.length-n)+' 个账号')
 }catch(e){if(serialBefore===serial)say(e.message)}
 finally{button.disabled=false;button.textContent='继续查找'}
}
function accountList(name){
 back=name
 candidates=name==='home'?results:Object.values(savedAccounts)
 const smart=name==='home'&&research
 if(smart)candidates=results.filter(a=>includesAccount(a,resultFilter))
 const intro=smart?researchHeader():''
 if(smart&&view!=='accounts'){content.innerHTML=intro+otherViews();return}
 if(smart&&!candidates.length){
  content.innerHTML=intro+(research.scanning?'<p class="sub">正在读取原站结果，达标视频会陆续显示。</p>':research.done?'<div class="box"><h2>'+(heatOnly?'当前范围没有达标视频':'暂无可核实的相关账号')+'</h2><p>'+(heatOnly?'可以补搜更多关键词，或点「全部候选」查看低于门槛和缺少数据的作品。':'可查看待核验线索、调整选题或直接输入作品链接。')+'</p>'+searchAction()+'</div>':'<p class="sub">先展示已核实的作品，智能体会继续查找相关选题和来源。</p>');return
 }
 if(!candidates.length){
  if(name==='saved')return empty('还没有对标账号','在账号主页确认对标后，就能从这里继续选片。',`<button class="black" onclick="go('home')">查找账号</button>`)
  if(searched&&params.q)return empty('没有找到可用的公开账号','请尝试更具体的关键词或账号名称。',searchAction())
  return
 }
 const web=!smart&&name==='home'&&isHub(params.platform)&&params.provider==='public'
 const count=candidates.filter(withVideo).length
 if(!count)onlyVideo=false
 const queryLabel=params.q?.startsWith('https://')?'公开链接':params.q
 const tools=web?`<div class="actions"><button class="chip" onclick="onlyVideo=false;accountList('home')">全部 ${results.length}</button><button class="chip ${onlyVideo?'accent':''}" ${count?'':'disabled'} onclick="onlyVideo=true;accountList('home')">有公开视频 ${count}</button>${pageNumber<5&&!params.q.startsWith('https://')?'<button id="moreAccounts" class="outline" onclick="moreAccounts()">继续查找</button>':''}</div>`:''
 content.innerHTML=(smart?intro+'<p class="sub">'+(heatOnly?'仅展示有单条热度依据的相关视频。活动同题优先，同组按达标倍数排序。':'全部候选含低赞和数据缺失的作品。点击匹配分可看依据。')+'</p>':`<div class="row wrap"><h2>${name==='saved'?'对标账号':esc(queryLabel)+' · 相关账号'} <small>${candidates.length} 个</small></h2>${tools}</div><p class="sub" style="margin-top:10px">${web?'公开索引与访客可见内容 · 已找到视频源的账号排在前面。':''}匹配度按账号、简介和搜索样本的关键词覆盖率计算。</p>`)+`<div class="accounts">${candidates.map((a,i)=>{
 if(web&&onlyVideo&&!withVideo(a))return ''
 const v=a.samples?.[0]
 return `<article class="account panel ${a.identity?'exactBench':''}"><button class="accountMain" onclick="profile(${i})"><div class="actions">${avatar(a)}<div class="flex1"><h3>${esc(a.name)}</h3><small>${platformNames[a.platform]} · ${a.cached?'检索受限，显示缓存 · ':''}${a.pending?'按作品署名归组 · 点击核验主页':esc(a.handle||a.uid)}</small></div><b class="accent">${a.breakdown?esc(a.identity||''):a.reference?esc(a.origin):a.match==null?esc(a.identity||'已核实'):a.match+(smart?' 分':'%')}</b></div>
  ${smart&&v?'<div class="heatProof"><b>'+esc(heatData(v))+'</b><small>'+esc((heatOnly?v.tier===-1?'同活动 · 其他题材':v.tier===1?'相邻选题':eventQuery(params.q)?'活动同题':'达标视频':heatTest(v)?'热度达标':'未达标或待核实')+(v.observed?' · '+new Date(v.observed*1000).toLocaleDateString()+' 采集':''))+'</small></div>':''}
 <div class="example">${v?.pic?'<img src="'+esc(v.pic)+'" referrerpolicy="no-referrer" onerror="this.remove()">':''}<div><small>${v?(v.reference?'来源 · '+esc(v.originSite):v.formatUnknown?'匹配作品':v.photo?'匹配图文':'匹配视频')+(v.views!=null?' · '+fmt(v.views)+' 播放':v.likes!=null?' · '+fmt(v.likes)+' 赞':''):a.followers!=null?fmt(a.followers)+' 粉丝':esc(a.origin||'账号简介')}</small><p>${esc(v?.title||a.bio||'查看公开作品')}</p></div></div>
 <div class="row"><small>${esc(evidence(v)||a.hits?.slice(0,4).join(' · ')||a.origin||'平台推荐')}</small><strong>${a.reference?'查看引用':withVideo(a)?'看视频列表':'查看主页'} →</strong></div></button>
 ${a.breakdown?`<div class="row basisRow"><small>${a.supported} / ${(a.allSamples||a.samples).length} 条内容印证</small><button class="score" onclick="explainAccount(${i})">匹配 ${a.match} 分 ⓘ</button></div>`:''}</article>`
 }).join('')}</div>`
}
async function profile(index){
 if(candidates[index]?.reference)return referenceProfile(index)
 current={...candidates[index]};catalogSource='';current.provider=current.provider==='hub'?provider(current.platform):'public';works=[];selected.clear();nextCursor='';filter='';sortKey='default';section='videos'
 if(current.pending){
  const a=current,id=serial
  empty('正在核实 '+a.name+' 的主页','按作品链接读取作者身份…',`<button class="outline" onclick="go(back)">返回账号列表</button>`)
  try{
   const who=await pulse('resolve',{vid:a.samples[0].id})
   if(current!==a||serial!==id)return
   Object.assign(a,who)
   if(a.samples.length>1){a.samples=[a.samples[0]];delete a.allSamples}
  }catch(e){
   if(current!==a||serial!==id)return
   works=a.samples;section='matches';a.notice=e.message;catalogSource='原站署名 · 未核对主页';drawProfile();return
  }
 }
 await loadPage(false)
}
async function loadPage(more,kind=section){
 const a=current
 if(a.pending&&kind==='videos')return profile(candidates.findIndex(x=>x.uid===a.uid))
 if(!more){catalogSource='';sortKey='default';works=[];nextCursor='';section=kind;selected.clear();filter=''}
 layout(back);$('#search').hidden=true;$('#topics').hidden=true
 if(kind==='matches'||kind==='hotSamples'){
  works=kind==='matches'?[...(a.allSamples||a.samples||[])]:a.samples.filter(heatTest)
  current.notice='';catalogSource=kind==='matches'?'本次搜索样本':'本次达标样本';drawProfile();return
 }
 let id=serial
 empty('正在读取 '+a.name+' 的主页','正在读取作者近期视频，不按搜索词筛选…',`<button class="outline" onclick="go(back)">返回账号列表</button>`)
 let warning=''
 try{
  const data=await profileSource({platform:a.platform,uid:a.uid,name:a.name,q:a.q,focus:a.focus,cursor:nextCursor,kind,provider:a.provider})
  if(id!==serial)return
  warning=data.account?.notice||''
  for(const [k,x] of Object.entries(data.account||{}))if(x!=null&&x!==''&&x!=='未命名账号')a[k]=x
  const seen=new Set(works.map(v=>v.id))
  catalogSource=data.catalogSource||'主页目录'
  const enriched=new Map((a.samples||[]).filter(v=>v.hasStream).map(v=>[v.id,v]))
  for(const v of data.items)if(!seen.has(v.id)){works.push(enriched.get(v.id)||v);seen.add(v.id)}
  nextCursor=data.cursor||''
 }catch(e){
  if(id!==serial)return
  warning=e.message
  if(!works.length&&a.samples?.length)warning+=' 可切换到「搜索命中」查看样本。'
 }
 if(!works.length&&kind==='videos'&&a.samples?.some(heatTest)){
  section='hotSamples';works=a.samples.filter(heatTest);catalogSource='本次达标样本'
  warning='暂未取得主页视频，先展示搜索中达到门槛的作品。点「近期视频」可重新读取主页。'+warning
 }
 current.notice=warning;drawProfile()
}
function pin(){
 const k=accountKey(current)
 if(savedAccounts[k]){delete savedAccounts[k];selected.clear()}
 else savedAccounts[k]={...current,notice:''}
 localStorage.setItem('studioAccounts',JSON.stringify(savedAccounts));drawProfile()
}
function drawProfile(){
 const a=current,p=a.platform,ready=!!savedAccounts[accountKey(a)]
 const plays=works.map(v=>v.views).filter(x=>x!=null).sort((x,y)=>x-y),n=plays.length
 const median=n?Math.round((plays[(n-1)>>1]+plays[n>>1])/2):null
 const photos=works.filter(v=>v.photo).length
 const stats=[['粉丝',a.followers],['平台作品数',a.total],[section==='hotSamples'||section==='matches'?'样本视频':'已加载视频',works.filter(v=>!v.photo&&!v.formatUnknown).length],['图文笔记',photos||null],['播放中位数',median],['最高播放',plays.at(-1)]].filter(s=>s[1]!=null)
 const kind=(k,t)=>`<button class="${section===k?'black':'outline'}" onclick="loadPage(false,'${k}')">${t}</button>`
 content.innerHTML=`<button class="faint" onclick="go(back)">← 返回账号列表</button>
 <div class="panel profile"><div class="row wrap"><div class="actions flex1">${avatar(a)}<div class="flex1"><h2>${esc(a.name)}</h2><small>${platformNames[p]} · ${esc(a.handle||a.uid)}</small></div></div><button ${a.pending?'disabled':''} class="${ready?'outline':'primary'}" onclick="pin()">${ready?'✓ 已设对标 · 移除':'＋ 确认为对标账号'}</button></div>
 <div class="actions benchTools"><button class="chip" ${a.pending?'disabled':''} onclick="useBenchmark()">用此账号找相似作者</button><small>按账号 ID 指定，下次检索将使用最多 6 条当前公开标题</small></div>
 <p class="bio" onclick="this.classList.toggle('full')" title="点击展开或收起简介">${esc((a.bio||'').trim())}</p><div class="stats">${stats.map(([l,x])=>'<div><small>'+l+'</small><b>'+fmt(x)+'</b></div>').join('')}</div></div>
 <div class="row wrap"><h2>作品概览 <small>${esc(catalogSource)}</small></h2><div class="actions">${kind('videos',p==='yt'?'近期常规视频':'近期视频')}${p==='yt'?kind('shorts','Shorts'):p==='dy'&&a.provider==='hub'?kind('hot','热门'):''}${a.samples?.some(heatTest)?kind('hotSamples','达标样本 '+a.samples.filter(heatTest).length):''}${a.samples?.length?kind('matches','搜索命中 '+(a.allSamples||a.samples).length):''}${isHub(p)&&a.provider!=='hub'?'<button class="outline" onclick="openScan()">Chrome 连接</button>':''}<button class="outline" onclick="loadPage(false)">刷新</button></div></div>
 <p class="sub">${section==='hotSamples'?'仅显示本次搜索达到热度门槛的视频。':section==='matches'?'仅显示搜索发现的作品。':section==='hot'?'原站热门顺序。':'按主页顺序读取，首批最多 30 条，覆盖不同选题。'}${works.some(v=>v.fromBrowser&&!v.hasStream)?' 原站卡片可见，下载时会在已连接原站核实作者和可用视频文件。':''}</p>
 ${a.notice?'<p class="warn">'+esc(a.notice)+'</p>':''}
 <div class="tools row wrap"><div class="actions"><input placeholder="筛选已加载的作品" value="${esc(filter)}" oninput="filter=this.value;drawWorks()"><select id="sort" onchange="sortKey=this.value;drawWorks()"><option value="default">${section==='matches'?'搜索顺序':'原始顺序'}</option><option value="score">综合分</option><option value="views">播放量</option><option value="likes">点赞量</option></select></div><small>${ready?'勾选后可批量下载，最多 20 条':'确认对标后即可勾选作品'}</small></div>
 <div class="grid" id="works"></div>${nextCursor?'<div class="center"><button class="outline" onclick="loadPage(true)">加载更多作品</button></div>':''}
 ${ready?`<div class="dock row wrap"><div class="actions"><button onclick="pickAll()">选择当前结果</button><button onclick="selected.clear();drawWorks()">清空</button><strong id="count"></strong></div><button class="primary" id="submitJobs" onclick="confirmJobs()">下载并拆解 →</button></div>`:''}`
 $('#sort').value=sortKey;drawWorks()
}
function listed(){
 const list=works.map((x,i)=>[x,i]).filter(([x])=>[x.title,x.longTitle,x.shortTitle,x.description,...(x.tags||[]),...(x.topics||[])].join(' ').toLowerCase().includes(filter.toLowerCase()))
 if(sortKey!=='default')list.sort((a,b)=>(b[0][sortKey]||0)-(a[0][sortKey]||0))
 return list
}
function drawWorks(){
 const ready=savedAccounts[accountKey(current)]
 $('#works').innerHTML=listed().map(([v,i])=>{
 const stats=[[v.views,'播放'],[v.likes,'赞'],[v.fav,'收藏']].filter(x=>x[0]!=null).map(([x,l])=>fmt(x)+' '+l)
 const disabled=v.secs>1800||v.photo||v.formatUnknown||v.hasStream===false
 return `<article class="card ${selected.has(i)?'picked':''}"><button class="cover" onclick="${ready&&!disabled?'pick':'explain'}(${i})"><span class="fallbackTitle">${esc(v.title.slice(0,34))}</span>${v.pic?'<img loading="lazy" referrerpolicy="no-referrer" src="'+esc(v.pic)+'" onerror="this.remove()">':''}<small>${esc(v.formatUnknown?'待核验':v.photo?'图文':v.duration||v.date||'视频')}</small></button>
 <div class="info">${heatTest(v)?'<b class="accent">热度达标</b> ':''}${v.hasStream||v.fromBrowser&&!v.formatUnknown&&!v.photo?`<button class="chip" onclick="preview(current,works[${i}])">▶ ${v.hasStream?'预览视频':'尝试预览'}</button>`:''}<button onclick="explain(${i})"><h3>${esc(v.title)}</h3></button><div class="meta">${esc(stats.join(' · ')||v.date||'互动数据未公开')}</div>
 <div class="row"><button class="score" onclick="explain(${i})"><b>${v.score}</b> 分 ⓘ</button>${disabled?(v.photo?'<small>图文笔记</small>':v.formatUnknown?'<small>未确认作品类型</small>':v.hasStream===false?'<small>暂无播放源</small>':'<small>超过 30 分钟</small>'):ready?`<label class="check"><input type="checkbox" onchange="pick(${i})" ${selected.has(i)?'checked':''}>选择</label>`:'<small>待确认账号</small>'}</div></div></article>`
 }).join('')||'<p class="sub">暂无匹配的视频。</p>'
 if($('#count')){$('#count').textContent='已选 '+selected.size+' 条';$('#submitJobs').disabled=!selected.size}
}
function pick(i){
 if(selected.has(i))selected.delete(i)
 else if(selected.size<20)selected.add(i)
 else say('每批最多 20 条')
 drawWorks()
}
function pickAll(){for(const [v,i] of listed())if(!v.photo&&!v.formatUnknown&&v.hasStream!==false&&!(v.secs>1800)&&selected.size<20)selected.add(i);drawWorks()}
function explain(i){
 let v=works[i]
 dialog(v.title,`<p>${esc([v.date,v.duration,v.music].filter(Boolean).join(' · '))}</p>
 <h2 class="accent">${v.score} 分</h2><p>关键词与方向 ${v.rel}/55　${v.rankBy==='likes'?'点赞':'播放'}分位 ${v.reach}/${v.reachMax} ${v.reachMax===25?'　收藏率分位 '+v.save+'/20':''}</p>
 <p>作品内容命中　${esc([...v.hits,...v.fit].join('、')||'无')}<br>关键词占 ${v.goals.length?'35 分，个人方向占 20':'55'} 分。热度与本页同行作品比较，缺失数据不计分。</p>
 ${(v.evidence||[]).slice(0,4).map(e=>'<p>'+esc(e.field+' · '+e.snippet)+'</p>').join('')}
 <div class="chips">${[...new Set([...(v.topics||[]),...v.tags])].map(t=>'<span class="chip">'+esc(t)+'</span>').join('')}</div>`)
}
function confirmJobs(){
 const n=selected.size
 if(!n)return
 if(!canDirect())return connectDialog()
 dialog('下载并拆解 '+n+' 条视频',`<p>${esc(current.name)} · 保存到本机工作台。按队列逐条下载并分析，单条上限 30 分钟、650 MB。请确认有权处理所选作品。${current.provider==='hub'?'解析视频可能产生 TikHub 接口费用。':''}</p>${deepNotice()}<div class="warn" id="joberr"></div><button class="primary" id="runJobs" onclick="submitJobs()">开始处理</button>`)
}
async function submitJobs(){
 $('#runJobs').disabled=true
 try{
  await deepSubmit('/queue',{provider:current.provider,platform:current.platform,uid:current.uid,author:current.name,focus:[current.q,current.focus].join(' '),model:'',videos:[...selected].map(i=>({id:works[i].id,title:works[i].title}))})
  modal.close();selected.clear();go('queue')
 }catch(e){$('#joberr').textContent=e.message;$('#runJobs').disabled=false}
}
let pending=[]
const retryable=v=>v.error&&isHub(v.platform)&&v.provider!=='hub'
const connectedRetry=v=>retryable(v)&&siteStates[v.platform]?.status==='ready'
async function retryConnected(){
 const rows=pending.filter(connectedRetry)
 if(!rows.length)return sitePanel()
 try{
  for(const v of rows)await deepSubmit('/queue',{...v,provider:'public',model:'',videos:[{id:v.vid,title:v.title}]})
  go('queue')
 }catch(e){say(e.message)}
}
async function showQueue(){
 const id=serial
 try{
 const data=await api('/queue')
 const finished=data.filter(x=>x.progress===100&&!x.error)
 if(finished.length){
  const states=await deepApi('deep-status',{ids:finished.map(x=>x.id)}).catch(()=>({}))
  for(const v of finished){
   const s=states[v.id]
   v.status=s?.warning||s?.status||'素材就绪 · 打开查看或生成报告'
   if(s?.running)v.progress=Math.min(99,s.progress||1)
   if(s?.warning)v.reviewFailed=true
  }
 }
 for(const v of data)if(v.progress<100&&/本地转写|识别画面与屏幕文字/.test(v.status))v.status='准备素材与时间码'
 if(id!==serial)return
 const grouped=new Map()
 for(const row of data.reverse()){
  const k=isHub(row.platform)?accountKey(row)+':'+row.vid:row.id
  const first=grouped.get(k)
  if(first){
   const best=first.error&&!row.error?row:first
   best.copies=(first.copies||1)+1
   grouped.set(k,best)
  }else grouped.set(k,row)
 }
 pending=[...grouped.values()]
 if(!pending.length)return empty('队列为空','在对标账号的作品页勾选视频，即可批量下载和拆解。',`<button class="black" onclick="go('saved')">对标账号</button>`)
 const can=pending.filter(connectedRetry).length
 content.innerHTML='<div class="row"><h2>下载队列</h2><small>Agent 深度拆解 · 完成后保存在我的拆解</small></div>'+(pending.some(retryable)?'<div class="actions"><button class="outline" onclick="sitePanel()">原站连接</button>'+(can?'<button class="primary" onclick="retryConnected()">用已连接原站重试 '+can+' 条</button>':'<small>连接原站后可批量重试。请确认有权保存和处理所选作品。</small>')+'</div>':'')+pending.map((v,i)=>`<div class="row panel task wrap"><div class="flex1"><h3>${esc(v.title)}</h3><small>${esc(platformNames[v.platform])} · ${esc(v.author)}${v.copies?' · 合并 '+v.copies+' 条记录':''}　${esc(v.error==='作品当前未公开返回作者与播放信息，下载未开始。'?'旧版访客通道未获取作者和播放信息':v.error||v.status)} ${v.error?'':v.progress+'%'}</small></div>
 ${v.error?`<button class="outline" onclick="retry(${i})">${retryable(v)?connectedRetry(v)?'原站重试':'连接后重试':'重试'}</button>`:v.progress===100?`<button class="black" onclick="openReport('${v.id}')">${v.reviewFailed?'检查并重试':'查看拆解'}</button>`:`<progress value="${v.progress}" max="100"></progress>`}</div>`).join('')
 if(pending.some(x=>!x.error&&x.progress<100))setTimeout(()=>{if(id===serial)showQueue()},1500)
 }catch(e){if(id===serial)empty('读取队列失败',e.message)}
}
async function retry(i){
 let v=pending[i]
 if(retryable(v)&&!connectedRetry(v))return sitePanel()
 try{await deepSubmit('/queue',{...v,provider:retryable(v)?'public':provider(v.platform),videos:[{id:v.vid,title:v.title}],model:''});go('queue')}catch(e){say(e.message)}
}
function windowDownload(){
 const a=document.createElement('a')
 a.download=report.title.replace(/[\\/:*?"<>|]/g,'_')+'.mp4';a.href=path()+'video.mp4';a.click()
}
function audioText(m){return m?'平均 '+m.db+' dBFS · 峰值 '+m.peak+' dBFS · 音乐检出 '+m.music+'%':''}
function soundSummary(r){
 const s=r.sound
 return '平台曲名　'+(r.music||'无可靠署名')+(!s?.frames?.length?' · 无声音分类数据':' ｜ 全片 RMS '+s.rms+' dBFS · 峰值 '+s.peak+' dBFS · 音乐检出约 '+Math.round(100*s.frames.filter(f=>f.label.includes('音乐')).length/s.frames.length)+'%')
}
// Analysis tabs are rendered from the validated Agent report.
