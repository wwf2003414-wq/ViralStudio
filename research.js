const agentNames={codex:'Codex',claude:'Claude Code',local:'本机 LLM',plain:'公开检索'}
let agent=JSON.parse(localStorage.getItem('studioConnectorV1')||'null')||{kind:'codex',port:'11434',model:''}
let clients={},research=null,view='accounts',resultFilter='all',matches=[],topicList=[]
let benchmark={}
function syncBenchmark(){
 $('#bench').value=benchmark.name||''
 $('#clearBench').hidden=!benchmark.name
 $('#benchInfo').textContent=benchmark.uid?platformNames[benchmark.platform]+' · 已锁定 ID · '+benchmark.titles.length+' 条样本':benchmark.name?'查找同名账号':''
}
function useBenchmark(){
 const {uid,name,platform}=current
 benchmark={uid,name,platform,titles:works.filter(v=>!v.photo&&!v.formatUnknown).slice(0,6).map(v=>v.title.slice(0,100))}

 syncBenchmark()
 $('#q').value=current.q||name
 $('#mode').value='content'
 $('#platform').value='all'
 info();go('home')
 say('已指定参考账号，点击「找对标」按这个样板重新搜索')
 $('#q').focus()
}
$('#bench').oninput=e=>{
 benchmark={name:e.target.value.trim()}

 $('#clearBench').hidden=!benchmark.name
 $('#benchInfo').textContent=benchmark.name?'查找同名账号':''
}
$('#clearBench').onclick=()=>{benchmark={};localStorage.removeItem('studioBenchmark');syncBenchmark()}
syncBenchmark()
function explainAccount(i){
 const a=candidates[i]
 if(!a?.breakdown)return
 dialog(a.name+' · 账号匹配 '+a.match+' / 100',`<p>${esc(a.identity||'内容候选')} · ${(a.allSamples||a.samples).length} 条搜索样本，其中 ${a.supported} 条有内容印证。匹配分用于选对标，不预测播放量或商业收益。</p>
 ${a.breakdown.map(d=>`<section class="weight"><div class="row"><strong>${esc(d.label)}</strong><b>${d.value} / ${d.cap}</b></div><progress max="${d.cap}" value="${d.value}"></progress><small>${esc(d.note)}</small></section>`).join('')}
 <h3>作品依据</h3>${(a.allSamples||a.samples).slice(0,3).map(v=>'<p>'+esc(v.title)+'<br><small>'+esc(v.basis+' · '+v.signal+'%　'+(v.review?'“'+v.review.quote+'” '+v.review.reason:evidence(v)))+'</small></p>').join('')}
 <p>指定账号与完全同名账号优先展示，不改分。没有参考样本和方向时，选题占 70 分。作品卡上的分数另按关键词和互动数据计算。</p>`)
}
function connectDialog(){
 dialog('智能体连接',`<p>工作台通过本机 ${esc(location.host)} 发起检索。同一连接可用于联网搜索、精选和视频拆解。拆解默认使用 Codex 或支持图片的本机视觉智能体。会分批提交视频抽帧、候选转写和声音测量数据。云端分析消耗账户额度。</p>
 <label>本机连接<select id="agentKind">${Object.entries(agentNames).map(([k,v])=>`<option value="${k}" ${agent.kind===k?'selected':''}>${v}${clients[k]===false?' · 未检测到':''}</option>`).join('')}</select></label>
 <div id="localPort"><label>本机服务端口<input id="agentPort" type="number" min="1024" max="65535" value="${esc(agent.port||11434)}"></label><div class="actions"><button class="chip" onclick="$('#agentPort').value=11434">Ollama · 11434</button><button class="chip" onclick="$('#agentPort').value=1234">LM Studio · 1234</button></div></div>
 <label id="agentModelWrap">模型名<input id="agentModel" value="${esc(agent.model)}" placeholder="留空使用客户端默认模型"></label>
 <p id="agentHelp"></p><div id="connState" role="status"></div>
 <div class="actions"><button class="outline" id="checkAgent">检测连接</button><button class="primary" id="saveAgent">保存并使用</button></div>`)
 const kind=$('#agentKind'),state=$('#connState'),model=$('#agentModel')
 function change(){
  const k=kind.value
  $('#localPort').hidden=k!=='local'
  $('#agentModelWrap').hidden=k==='plain'
  model.placeholder=k==='local'?'填写 /v1/models 列出的模型 ID':'留空使用客户端默认模型'
  $('#agentHelp').textContent=({local:'只连接 127.0.0.1 的 OpenAI 兼容 /v1 服务。视频报告需支持图片输入及结构化 JSON 的视觉模型。',plain:'保留公开检索。生成视频报告需要切换到视觉智能体。',codex:'复用本机 ChatGPT 登录。选题、方向和候选作品的公开文字交给 Codex 联网检索与复核，消耗账户用量。无需额外 API Key。',claude:'使用本机 Claude Code 的登录与额度。选题和候选作品的公开文字交给 Claude 处理，联网能力取决于账号和工具权限。'})[k]
  state.textContent=''
 }
 kind.onchange=()=>{model.value=kind.value===agent.kind?agent.model:'';change()}
 change()
 async function test(save){
  const conf={kind:kind.value,port:$('#agentPort').value,model:model.value.trim()}
  const btns=[$('#checkAgent'),$('#saveAgent')]
  btns.forEach(b=>b.disabled=true)
  state.textContent='正在检查本机连接…'
  try{
   const res=await post('/connector',conf)
   if(!modal.open||!state.isConnected||conf.kind!==kind.value)return
   state.textContent=res.message
   if(save){agent=conf;localStorage.setItem('studioConnectorV1',JSON.stringify(agent));modal.close();info();checkCurrent();say(res.message)}
  }catch(e){state.textContent=e.message}finally{btns.forEach(b=>b.disabled=false)}
 }
 $('#checkAgent').onclick=()=>test(false)
 $('#saveAgent').onclick=()=>test(true)
}

async function selectBest(btn){
 const run=research,scope=resultFilter
 btn.disabled=true;btn.textContent='正在研读作品…'
 try{
  const cache=run.picks??={}
  if(!cache[scope]){
   const accounts=candidates.filter(a=>!a.reference||a.origin==='公开引用').slice(0,90).map(a=>({platform:a.platform,uid:a.uid,samples:a.samples.slice(0,2).map(v=>({id:v.id,title:v.title?.slice(0,230),description:v.description?.slice(0,100)}))}))
   const chosen=heatOnly||run.extra||run.library||!run.key?await pulse('picks',{q:run.request.q,focus:run.request.focus,agent:run.request.agent,accounts}):await post('/shortlist',{id:run.key,filter:scope})
   if(cache!==run.picks)return
   cache[scope]=chosen.picks
  }
  if(run!==research||scope!==resultFilter||!btn.isConnected)return
  view='picks'
  accountList('home')
 }catch(e){btn.disabled=false;btn.textContent='让 Agent 精选';say(e.message)}
}
function pickView(){
 const rows=research.picks?.[resultFilter]||[]
 const intro='<p class="sub">智能体根据公开标题、话题和正文精选。引文已与检索文本核对，标有「公开引用」的作者仍需原站核实。</p>'
 return intro+'<div class="accounts">'+rows.map((row,n)=>{
  const i=candidates.findIndex(a=>accountKey(a)===accountKey(row))
  if(i<0)return ''
  const a=candidates[i],v=a.samples.find(v=>v.id===row.vid)
  if(!v)return ''
  return '<article class="panel studyItem"><small>'+String(n+1).padStart(2,'0')+'　'+esc(platformNames[a.platform])+' · '+esc(a.name)+(a.reference?' · 公开引用':'')+'</small><h3>'+esc(v.title)+'</h3><small>“'+esc(row.evidence)+'”</small><p>'+esc(row.reason)+'</p><div class="row"><button class="outline" onclick="profile('+i+')">查看作者作品</button>'+(v.hasStream?'<button class="primary" onclick="preview(candidates['+i+'],candidates['+i+'].samples['+a.samples.indexOf(v)+'])">预览</button>':'')+'</div></article>'
 }).join('')+'</div>'
}

function connectorInfo(){
 let p=$('#platform').value
 if(p==='all')$('#mode').value='content'
 $('#mode').disabled=p==='all'
 paintAgent()
 $('#benchLine').hidden=$('#mode').value!=='content'
 if($('#mode').value==='content'){
  $('#statusText').textContent=(provider(p)==='hub'?'TikHub 按次计费 · ':'')+({plain:'仅检索公开作品',local:'本机扩词 · 公开检索',codex:'联网搜索 · 使用账户额度',claude:'智能搜索 · 使用账户额度'})[agent.kind]
  $('#q').placeholder='输入想找的内容或感觉，如 下班后看了能松口气，少说教'
 }
}
async function runResearch(id,more=false){
 const prior=more?research:null
 const request=more?{...prior.request,previous:prior.key,provider:'public',payBoth:false}:{...params,agent:{...agent},benchmark:{...benchmark}}
 research={request,stage:'正在连接 '+agentNames[agent.kind],done:false,result:null}
 const run=research
 if(!more){heatOnly=true;strictEvent=false;eventStyle=false;heatLibrary(run)}else{run.library=prior.library;run.extra=prior.extra}
 view='accounts';if(!more){resultFilter='all';candidates=[]}else{research.result=prior.result}
 content.innerHTML=researchHeader()
 if(!more&&request.provider!=='hub'&&!request.browser&&['all','dy','xhs'].includes(request.platform)&&request.q.length<=45&&request.q.length>=2)autoNative(run)
 try{
  const {id:key}=await post('/research',request)
  let prev=''
  run.key=key;run.picks={}
  while(research===run&&!run.done){
   const r=await api('/research/'+key)
   if(research!==run)return
   if(!r.result&&prior)r.result=prior.result
   Object.assign(run,r)
   const next=JSON.stringify(r)
   if(next!==prev){
    prev=next
    refreshHeat()
   }
   if(!r.done)await new Promise(done=>setTimeout(done,1500))
  }
 }catch(e){if(research===run){if(prior){research=prior;results=prior.result.accounts.map(a=>({...a,q:request.q,focus:request.focus}));say(e.message)}run.done=true;run.stage=e.message;if(active==='home'&&!$('#search').hidden)accountList('home')}}
}
function researchHeader(){
 const {result:r,stage,done,request}=research
 const topics=new Map()
 matches=[]
 candidates.forEach((a,i)=>(a.samples||[]).forEach(v=>{
   matches.push({i,v})
   const words=new Set([...(v.topics||[]),...(v.tags||[]),...(v.evidence||[]).filter(e=>e.kind!=='语义').map(e=>e.term)])
   words.forEach(t=>{if(t&&t!==request.q&&t.length>1&&t.length<=20)topics.set(t,(topics.get(t)||0)+1)})
 }))
 matches.sort((a,b)=>heatOnly?heatRank(b.v)-heatRank(a.v):(a.v.review?.rank??99)-(b.v.review?.rank??99)||(candidates[b.i].priority||0)-(candidates[a.i].priority||0)||b.v.score-a.v.score)
 topicList=[...topics].sort((a,b)=>b[1]-a[1]).slice(0,25)
 const groupButtons=[['all','全部'],...Object.entries(platformNames).filter(([k])=>(request.platform==='all'&&(!research.chromeOnly||isHub(k)))||k===request.platform),['verified','已核实'],['ready','可预览']].map(([k,label])=>{
  const n=results.filter(a=>includesAccount(a,k)).length
  return '<button class="chip '+(resultFilter===k?'filterOn':'')+'" onclick="filterResults(\''+k+'\')">'+label+' '+n+'</button>'
 }).join('')
 const pick=done&&!research.scanning&&candidates.some(a=>!a.reference||a.origin==='公开引用')&&request.agent.kind!=='plain'?'<button class="agentPick" onclick="selectBest(this)" title="将本次搜索的公开作品文字交给当前智能体评估">'+(research.picks?.[resultFilter]?'查看 Agent 精选':'让 Agent 精选')+'</button>':''
 const more=done&&!research.scanning&&r&&(r.page||1)<6?'<button class="outline" onclick="runResearch(serial,true)" title="保留现有结果，接着检索不同角度和下一页，使用智能体额度，不自动加购数据">＋ 继续深挖</button>':''
 const tabs=[['accounts','对标候选',candidates.length],['works','相关作品',matches.length],['topics','选题词',topicList.length],['leads','待核验',scopedLeads().length]]
 return `<section class="study"><div class="row wrap"><h2>${esc(request.q)} <small>${esc(research.chromeOnly&&request.platform==='all'?'抖音 + 小红书':platformNames[request.platform]||'全网')}</small></h2><small class="studyState ${done?'':'busy'}">${research.chromeOnly?'本机扩展':esc(agentNames[request.agent.kind])} · ${esc(stage)}${r?.cached?' · 近期缓存':r?.web?' · 已联网':r?.analyzed?' · 已扩词':''}</small></div>
 ${r?.terms.length?'<div class="chips">'+r.terms.slice(0,8).map((t,i)=>`<button class="chip" onclick="quick(research.result.terms[${i}])">${esc(t)}</button>`).join('')+'</div>':''}
 ${heatHeader(research)}
 ${research.chromeOnly?'<small>Chrome 原站读取'+(research.library?.length?' · 合并 24 小时内核实的同题公开作品':'')+'</small>':sourcePanel(r,request)}
 <div class="actions studyTabs">${tabs.map(([k,t,n])=>`<button class="${view===k?'black':'outline'}" onclick="view='${k}';accountList('home')">${t} ${n}</button>`).join('')}${pick}${more}</div>${results.length&&view!=='leads'?'<div class="actions groupFilters">'+groupButtons+'</div>':''}</section>`
}
function includesAccount(a,k){return k==='all'||(k==='verified'&&!a.reference&&!a.pending)||(k==='ready'?withVideo(a):a.platform===k)}
function filterResults(k){if(view==='picks'||view==='leads')view='accounts';resultFilter=k;accountList('home')}
function otherViews(){
 const r=research.result
 if(view==='picks')return pickView()
 if(view==='works')return '<div class="accounts">'+matches.map(({i,v},j)=>`<article class="panel studyItem"><small>${esc(platformNames[candidates[i].platform])} · ${esc(candidates[i].name)}${candidates[i].reference?' · '+esc(candidates[i].origin):''}</small>
 <h3>${esc(v.title)}</h3><strong>${esc(heatData(v))}</strong><p>${esc(evidence(v))}</p><div class="row"><button class="outline" onclick="profile(${i})">查看作者作品</button>${v.hasStream?`<button class="primary" onclick="preview(candidates[${i}],matches[${j}].v)">预览</button>`:''}</div></article>`).join('')+'</div>'
 if(view==='topics')return '<p class="sub">按已验证作品中的出现次数排序，点击可继续搜索。</p><div class="chips">'+topicList.map(([t,n],i)=>`<button class="chip" onclick="quick(topicList[${i}][0])">${esc(t)} · ${n}</button>`).join('')+'</div>'
 if(view==='leads')return '<p class="sub">以下标题来自索引或智能体，作者或原文尚未核实，暂不计入对标评分。</p><div class="accounts">'+scopedLeads().map((v,i)=>`<article class="studyItem panel"><small>${esc(platformNames[v.platform])} · ${esc(v.domain)}</small><h3>${esc(v.title||v.id)}</h3><button class="outline" onclick="verifyLead(${r.leads.indexOf(v)},this)">重新核验</button></article>`).join('')+'</div>'
 return ''
}
const evidence=v=>(v?.evidence||[]).slice(0,3).map(e=>e.field+' · '+e.term).join('　')

function scopedLeads(){
 return (research?.result?.leads||[]).filter(r=>resultFilter==='all'||r.platform===resultFilter)
}
function sourcePanel(r,request){
 if(!r)return ''
 const lines=Object.entries(r.stats||{}).map(([k,t])=>'<div><b>'+esc(platformNames[k])+'</b>　'+t.verified+' 已核实 · '+t.citations+' 待核实 · '+t.pending+' 作品线索<br><small>'+esc(t.sources.join('、')||'本轮未取得可用数据')+'</small></div>')
 const confirmed=r.accounts.filter(a=>!a.reference).length,refs=r.accounts.filter(a=>a.origin==='公开引用').length
 const visible=r.accounts.length-confirmed-refs
 return '<div class="coverage"><div class="row wrap"><strong>基础检索 '+confirmed+' 位作者　<small>公开引用 '+refs+' · Agent 线索 '+visible+'</small></strong><small>第 '+(r.page||1)+' 轮 · '+(r.queries?.length||0)+' 个检索式</small></div>'+
 (r.benchmark?.name?'<p>参考账号 · '+esc(r.benchmark.name)+'　'+(r.accounts.some(a=>a.identity==='指定账号')?'已锁定账号 ID':r.accounts.some(a=>a.identity==='参考同名')?'已找到同名候选，请在主页核实身份':r.benchmark.titles?.length?'按已指定的公开标题找相似内容':'本轮暂未核实同名账号')+'</p>':'')+
 (r.intents?.length?'<p>'+esc(r.intents[0])+'</p>':'')+
 (r.angles?.length?'<div class="chips"><small>换个角度搜</small>'+r.angles.map((s,i)=>'<button class="chip" onclick="quick(research.result.angles['+i+'])">'+esc(s)+'</button>').join('')+'</div>':'')+
 (r.reviewed?'<p>Agent 已根据作品原文推荐 '+r.reviewed+' 条，理由显示在卡片上。</p>':'')+
 Object.entries(r.native||{}).filter(([,terms])=>terms.length).map(([k,terms])=>'<p>'+esc(platformNames[k])+' 站内检索　'+esc(terms.join(' / '))+'</p>').join('')+
 '<details><summary>搜索来源与范围'+(r.warnings.length?' · 部分来源未返回结果':'')+'</summary><div class="sourceGrid">'+lines.join('')+'</div>'+
 (r.queries?.length?'<p>已查询　'+esc(r.queries.join(' / '))+'</p>':'')+
 (r.warnings.length?'<p class="warn">'+esc(r.warnings.join(' · '))+'</p>':'')+
 '<button class="outline" onclick="settings()">管理浏览器与数据源</button></details></div>'
}
function referenceProfile(index){
 const a=candidates[index]
 layout(back);$('#search').hidden=true;$('#topics').hidden=true
 content.innerHTML='<button class="faint" onclick="go(back)">← 返回搜索结果</button><div class="panel profile"><div class="actions">'+avatar(a)+'<div><h2>'+esc(a.name)+'</h2><small>'+esc(platformNames[a.platform])+' · '+esc(a.origin)+'</small></div></div><p class="sub">原站未确认账号 ID。同名引用暂时合并，仅作为候选。核实作者后可查看原站作品、确认对标并选片。</p></div><h2>相关内容</h2><div class="accounts">'+a.samples.map((v,j)=>'<article class="panel studyItem"><small>'+esc(v.originSite)+'</small><h3>'+esc(v.title)+'</h3><p>'+esc(v.semantic||evidence(v))+'</p><small class="srcText">'+esc(v.source||v.id)+'</small><button class="outline" onclick="resolveReference('+index+','+j+',this)">核实原帖和作者</button></article>').join('')+'</div>'
}
async function resolveReference(index,j,b){
 const a=candidates[index],v=a.samples[j]
 b.disabled=true;b.textContent='正在核验…'
 try{
  const q=(a.platform==='dy'?'https://www.douyin.com/video/':'https://www.xiaohongshu.com/explore/')+v.id
  const [actual]=await post('/accounts',{platform:a.platform,q,provider:'public'})
  if(!b.isConnected)return
  const old=results.find(x=>accountKey(x)===accountKey(actual))
  const merged=old||{...actual,q:a.q,focus:a.focus,match:null}
  if(old&&!old.samples.some(x=>x.id===v.id))old.samples.push(...actual.samples)
  if(!old)results.unshift(merged)
  a.samples.splice(j,1)
  if(!a.samples.length)results=results.filter(x=>x!==a)
  candidates[index]=merged
  profile(index)
 }catch(e){b.disabled=false;b.textContent='再次核验';say(e.message)}
}

async function verifyLead(i,b){
 const run=research,v=run.result.leads[i]
 b.disabled=true
 try{
  const link=(v.platform==='dy'?'https://www.douyin.com/video/':'https://www.xiaohongshu.com/explore/')+v.id
  const [a]=await post('/accounts',{platform:v.platform,q:link,provider:'public'})
  if(research!==run||!b.isConnected)return
  a.q=run.request.q;a.focus=run.request.focus
  const old=results.find(x=>accountKey(x)===accountKey(a))
  if(old)old.samples.push(...a.samples)
  else results.push({...a,match:null})
  run.result.leads.splice(i,1);view='accounts';accountList('home')
 }catch(e){say(e.message)}finally{b.disabled=false}
}
async function preview(a,v){
 dialog(v.title,'<p id="playInfo">正在获取播放地址…</p>')
 const el=$('#playInfo')
 try{
  const r=await post('/preview',{platform:a.platform,provider:a.provider,uid:a.uid,id:v.id})
  if(!el.isConnected||!modal.open)return
  const video=document.createElement('video')
  video.controls=true;video.playsInline=true;video.style.cssText='width:100%;max-height:64vh;background:#111;margin-top:16px'
  video.onerror=()=>{el.textContent='播放地址已失效或当前网络无法播放。'}
  el.textContent='';el.before(video);video.src=r.url
  modal.addEventListener('close',()=>{video.pause();video.removeAttribute('src');video.load()},{once:true})
 }catch(e){el.textContent=e.message}
}

const heatDefault={likes:10000,views:500000,rule:'either'}
let heat={...heatDefault,...JSON.parse(localStorage.getItem('studioHeat')||'{}')},heatOnly=true,strictEvent=false
let plugReady=false,scanTerms=[],eventStyle=false
const pulseURL='http://127.0.0.1:18762/'
async function pulse(op,data={}){
 const r=await fetch(pulseURL+op,{method:'POST',headers:{'X-Studio':'1'},body:JSON.stringify(data)})
 if(!r.ok)throw Error('扩展连接服务未就绪')
 const d=await r.json()
 if(d.error)throw Error(d.error)
 return d
}
function heatText(){
 const a=fmt(heat.likes)+' 赞',b=fmt(heat.views)+' 播放'
 return heat.rule==='likes'?a:heat.rule==='views'?b:a+(heat.rule==='both'?' 且 ':' 或 ')+b
}
function heatTest(v){
 if(v.reference||v.photo||v.formatUnknown||v.live)return false
 const l=v.likes!=null&&v.likes>=heat.likes,b=v.views!=null&&v.views>=heat.views
 return heat.rule==='both'?l&&b:heat.rule==='likes'?l:heat.rule==='views'?b:l||b
}
function heatRank(v){
 const l=(v.likes||0)/heat.likes,b=(v.views||0)/heat.views
 return heat.rule==='both'?Math.min(l,b):heat.rule==='likes'?l:heat.rule==='views'?b:Math.max(l,b)
}
function heatData(v){return [v.likes!=null?fmt(v.likes)+' 赞':'',v.views!=null?fmt(v.views)+' 播放':''].filter(Boolean).join(' · ')||'未取得单条互动数'}
function eventQuery(q){return /(?:vibe|web)?\s*知识大赏/i.test(q||'')}
function topicTier(v,q){
 const t=[v.title,v.longTitle,v.shortTitle,v.description,...(v.topics||[]),...(v.tags||[])].join(' ').replace(/\s/g,'').toLowerCase()
 if(eventQuery(q)){
  const term=q.replace(/#|(?:vibe|web)?\s*知识大赏/ig,'').trim().toLowerCase()
  if(term&&!t.includes(term)&&!(term.includes('成语')&&t.includes('成语')))return /(?:vibe|web)知识大赏/.test(t)?-1:0
  return /(?:vibe|web)知识大赏/.test(t)?2:term?1:0
 }
 if(v.review||v.semantic||v.signal>=45||v.hits?.length||t.includes(q.replace(/\s/g,'').toLowerCase()))return 2
 return 0
}
function heatSelect(rows,run){
 const out=[],stats={all:0,passed:0,style:0,unknown:0,low:0,off:0,exact:0},q=run.request.q
 for(const a of rows){
  const arr=[]
  for(const v of a.samples||[]){
   stats.all++
   const tier=topicTier(v,q)
   if(v.reference||v.photo||v.formatUnknown||v.live||v.likes==null&&v.views==null||v.likes==null&&['likes','both'].includes(heat.rule)||v.views==null&&['views','both'].includes(heat.rule)){stats.unknown++;continue}
   if(!heatTest(v)){stats.low++;continue}
   if(!tier){stats.off++;continue}
   if(tier<0)stats.style++;else stats.passed++
   if(tier===2)stats.exact++
   if(eventQuery(q)&&(eventStyle?tier>=0:tier<0))continue
   if(strictEvent&&eventQuery(q)&&tier===1)continue
   arr.push({...v,tier})
  }
  arr.sort((a,b)=>b.tier-a.tier||heatRank(b)-heatRank(a))
  if(arr.length)out.push({...a,samples:arr,allSamples:a.samples})
 }
 out.sort((a,b)=>b.samples[0].tier-a.samples[0].tier||heatRank(b.samples[0])-heatRank(a.samples[0])||(b.match||0)-(a.match||0))
 run.heatStats=stats
 return out
}
function refreshHeat(){
 const run=research
 if(!run)return
 const by=new Map(),q=run.request.q
 const groups=[...(run.result?.accounts||[]),...(run.library||[]),...(run.extra||[])]
 const known=new Map()
 for(const a of groups)if(!a.pending&&!a.reference)for(const v of a.samples||[])known.set(a.platform+':'+v.id,a)
 for(let a of groups){
  if(a.pending){
   const verified=a.samples.map(v=>known.get(a.platform+':'+v.id)).filter(Boolean)
   if(verified.length&&verified.every(x=>x.uid===verified[0].uid))a={...a,uid:verified[0].uid,pending:false,name:verified[0].name}
  }
  const k=accountKey(a)
  if(!by.has(k))by.set(k,{...a,q,focus:run.request.focus,samples:[]})
  const item=by.get(k)
  if((a.supported||0)>(item.supported||0))for(const field of ['match','supported','breakdown','priority','hits'])item[field]=a[field]
  for(const v of a.samples||[]){
   const existing=item.samples.find(x=>x.id===v.id)
   if(!existing)item.samples.push({...v})
   else{
    for(const field of ['likes','views','fav','pic','duration','source','observed'])if(v[field]!=null&&v[field]!==''&&(!existing.observed||!v.observed||v.observed>=existing.observed))existing[field]=v[field]
    if(v.fromBrowser&&!v.formatUnknown)existing.formatUnknown=false
    if(v.title?.length>existing.title?.length)existing.title=v.title
    if(v.hasStream)existing.hasStream=true
   }
  }
 }
 const all=[...by.values()]
 const hits=heatSelect(all,run)
 run.total=all.length;run.hot=hits.length
 results=heatOnly?hits:all
 if(active==='home'&&!$('#search').hidden)accountList('home')
}
function changeHeat(mode){
 if(research)research.picks={}
 if(mode==='style'){eventStyle=!eventStyle;strictEvent=false;heatOnly=true}
 else if(mode==='strict'){strictEvent=!strictEvent;eventStyle=false;heatOnly=true}
 else{heatOnly=mode==='hot';eventStyle=false;strictEvent=false}
 view='accounts';resultFilter='all';refreshHeat()
}
function editHeat(){
 dialog('爆款筛选条件','<p>只用单条视频公开数据。账号总获赞、粉丝数、匹配分都不算。缺失的指标不能满足该项条件。</p><label>至少点赞<input id="minLikes" type="number" min="1" value="'+heat.likes+'"></label><label>至少播放<input id="minViews" type="number" min="1" value="'+heat.views+'"></label><label>达标方式<select id="heatRule"><option value="either">满足任意一项</option><option value="both">两项都满足</option><option value="likes">仅看点赞</option><option value="views">仅看播放</option></select></label><p>默认按 1 万赞或 50 万播放筛选，可随选题调整。热度与相关性单独展示。</p><button class="primary" id="saveHeat">应用并只看达标视频</button>')
 $('#heatRule').value=heat.rule
 $('#saveHeat').onclick=()=>{
  const likes=Number($('#minLikes').value),views=Number($('#minViews').value)
  if(![likes,views].every(n=>Number.isSafeInteger(n)&&n>=1&&n<=1e11))return say('请填入正整数')
  heat={likes,views,rule:$('#heatRule').value}
  localStorage.setItem('studioHeat',JSON.stringify(heat));modal.close();syncHeatLabel()
  if(research)changeHeat('hot')
 }
}
function syncHeatLabel(){
 $('#heatOpen').textContent='爆款门槛 · '+heatText()
 $('#plugOpen').textContent=plugReady?'Chrome 已连接 · 多词搜索':'Chrome 多词搜索'
}
function heatHeader(run){
 const s=run.heatStats||{all:0,unknown:0,low:0,off:0,exact:0,passed:0}
 const evt=eventQuery(run.request.q)
 const native=run.result?.stats?.dy?.sources?.some(s=>s.includes('原站检索')||s.includes('浏览器搜索页'))
 const dy=['dy','all'].includes(run.request.platform)
 const info=run.scanInfo||''
 return '<div class="heatBar"><div class="actions"><button class="'+(heatOnly?'black':'outline')+'" onclick="changeHeat(\'hot\')">只看达标 '+(run.hot||0)+' 位</button><button class="'+(!heatOnly?'black':'outline')+'" onclick="changeHeat(\'raw\')">全部候选 '+(run.total||0)+' 位</button><button class="chip" onclick="editHeat()">门槛 ≥ '+heatText()+' ⚙</button>'+(evt&&heatOnly?'<button class="chip '+(strictEvent?'filterOn':'')+'" onclick="changeHeat(\'strict\')">活动内同题 '+s.exact+' 条</button><button class="chip '+(eventStyle?'filterOn':'')+'" onclick="changeHeat(\'style\')">同活动其他题材 '+(s.style||0)+' 条</button>':'')+'</div><p>共 '+s.all+' 条样本　·　'+s.passed+' 条相关且达标'+(s.style?'　·　另有 '+s.style+' 条同活动其他题材达标':'')+'　·　'+s.low+' 条未达门槛　·　'+s.unknown+' 条缺数据或类型待核实'+(s.off?'　·　'+s.off+' 条相关性不足':'')+'</p>'+
 (dy&&!native&&!run.scanDy&&!plugReady&&!run.scanning&&siteStates.dy?.status!=='ready'?'<p class="warn">抖音站内未接通，当前仅有公开来源。<button onclick="openScan()">连接 Chrome 补搜</button></p>':'')+
 (info?'<p>'+esc(info)+'</p>':'')+'<div class="actions"><button class="outline" onclick="openScan()">勾选关键词补搜</button><small>按单条热度筛选，匹配分单列</small></div></div>'
}
async function probePlug(){
 try{plugReady=(await pulse('state')).online}catch{plugReady=false}
 syncHeatLabel();return plugReady
}
function suggestScan(q,run){
 let words=[q]
 if(eventQuery(q)){
  const topic=q.replace(/#|(?:vibe|web)?\s*知识大赏/ig,'').trim()
  if(topic)words.push(topic+' vibe知识大赏',topic+'冷知识',topic+'故事',topic,'#vibe知识大赏 #'+topic,'vibe知识大赏')
 }
 if(q.includes('成语'))words.push('成语故事','成语冷知识','成语典故','成语新解','成语动画','猜成语挑战')
 if(run?.request.q===q)words.push(...(run.result?.angles||[]),...(run.result?.terms||[]))
 return [...new Set(words.filter(x=>typeof x==='string').map(x=>x.trim()).filter(x=>x.length>1&&x.length<=45))].slice(0,18)
}
function openScan(){
 const q=$('#q').value.trim(),p=$('#platform').value
 scanTerms=suggestScan(q,research)
 dialog('Chrome 多词搜索','<p id="plugStatus">正在检查扩展…</p><details id="plugHelp"><summary>安装并连接 Chrome 扩展</summary><p>在常用 Chrome 的扩展程序管理页开启开发者模式，选择「加载已解压的扩展程序」，选下方文件夹。已装旧版请点重新加载。点击扩展图标并启用本次连接，保留连接页。在该 Chrome 正常登录所需平台。</p><input style="width:100%" readonly onclick="this.select()" value="C:&#92;Users&#92;admin&#92;Documents&#92;ChatGPT&#92;myself&#92;ViralStudio&#92;browser-connector"><button class="outline" id="plugRecheck">检查连接</button></details><div class="actions"><label class="check"><input id="scanDy" type="checkbox" '+(p!=='xhs'?'checked':'')+'>抖音</label><label class="check"><input id="scanXhs" type="checkbox" '+(['all','xhs'].includes(p)?'checked':'')+'>小红书</label></div><p>勾选最多 8 个词，每词每站最多读取 100 张可见卡片，按作品去重。遇到验证将暂停该站。</p><div id="scanList" class="scanList">'+scanTerms.map((x,i)=>'<label class="check"><input type="checkbox" '+(i<4?'checked':'')+' value="'+esc(x)+'">'+esc(x)+'</label>').join('')+'</div><label>补充关键词，每行一个<textarea id="moreScan" rows="2"></textarea></label><label class="check"><input type="checkbox" id="scanVisible">前台加载原站窗口</label><small>后台没有结果时可选。Chrome 会显示独立搜索窗口，读取后自动关闭。登录或空白页会保留。</small><p id="scanErr" class="warn"></p><button class="primary" id="goScan" disabled>开始站内补搜</button>')
 const check=async()=>{
  const online=await probePlug()
  if(!$('#plugStatus'))return
  $('#plugStatus').textContent=online?'Chrome 扩展已连接 · 使用所选平台当前登录。检索会打开独立后台窗口，工作台保持原页。':'未连接 · 请按下方说明启用扩展'
  $('#plugHelp').open=!online
  $('#goScan').disabled=!online
 }
 $('#plugRecheck').onclick=check
 $('#goScan').onclick=async()=>{
  const platforms=['scanDy','scanXhs'].filter(id=>$('#'+id).checked).map(id=>id==='scanDy'?'dy':'xhs')
  const terms=[...new Set([...Array.from(document.querySelectorAll('#scanList input:checked'),x=>x.value),...$('#moreScan').value.split(/\n/)].map(x=>x.trim()).filter(Boolean))]
  if(!platforms.length||!terms.length||terms.length>8||terms.some(x=>x.length<2||x.length>45))return $('#scanErr').textContent='选平台和 1 到 8 个检索词，每词 2 到 45 个字。'
  if(!q)$('#q').value=terms[0]
  $('#goScan').disabled=true
  try{
   const topic=q||terms[0],platform=platforms.length>1?'all':platforms[0]
   const base={q:topic,platform,focus:$('#focus').value.trim(),benchmark:{...benchmark},agent:{...agent}}
   const {id}=await pulse('start',{...base,platforms,terms,visible:$('#scanVisible').checked})
   modal.close()
   if(!research||research.request.q!==topic||research.request.platform!=='all'&&research.request.platform!==platform){
    params=base;layout('home');searched=true;$('#topics').hidden=true
    research={request:base,picks:{},done:true,chromeOnly:true,stage:'Chrome 原站检索',result:{accounts:[],terms,queries:terms,warnings:[],leads:[],stats:{},page:6}}
    heatLibrary(research)
   }
   const run=research
   view='accounts';resultFilter='all';heatOnly=true;eventStyle=false;strictEvent=false
   await followScan(run,id,terms,platforms)
  }catch(e){if($('#scanErr')&&modal.open){$('#scanErr').textContent=e.message;$('#goScan').disabled=false}else say(e.message)}
 }
 check()
}
async function autoNative(run){
 if(!await probePlug()||run!==research||run.scanId)return
 const {q,platform,focus,benchmark}=run.request
 const platforms=platform==='all'?['dy','xhs']:[platform]
 const terms=[q]
 try{
  const {id}=await pulse('start',{q,platforms,terms,focus,benchmark})
  if(run===research&&!run.scanId)await followScan(run,id,terms,platforms)
 }catch(e){if(run===research){run.scanInfo=e.message;refreshHeat()}}
}
async function followScan(run,id,terms,platforms){
 const previous=run.extra||[]
 try{
   run.scanning=true;run.picks={};run.scanId=id
   run.scanInfo='已提交 '+terms.length+' 个词，正在等原站返回…'
   refreshHeat()
   while(run===research&&run.scanId===id){
    const r=await pulse('result',{id})
    if(run!==research||run.scanId!==id)return
    const changed=run.lastCount!==r.done.length||r.finished||run.lastScan!==id
    run.lastCount=r.done.length;run.lastScan=id
    run.scanning=!r.finished
    run.extra=[...previous,...r.accounts]
    run.scanDy=run.scanDy||r.done.some(([p,q,n])=>p==='dy'&&n>0)
    run.scanInfo=(r.finished?(r.warnings.length?'站内补搜结束，部分未获取':'站内补搜完成'):'站内补搜中')+' · '+r.done.length+'/'+(terms.length*platforms.length)+'　'+r.done.map(([p,q,n])=>platformNames[p]+' '+q+' '+n+' 条').join(' / ')+' '+r.warnings.join(' ')
    if(changed)refreshHeat()
    if(r.finished)break
    await new Promise(done=>setTimeout(done,1400))
   }
 }catch(e){
  if(run===research&&run.scanId===id){run.scanning=false;run.scanInfo=e.message;refreshHeat()}
 }
}
async function profileSource(data){
 let notice=''
 if(isHub(data.platform)&&data.provider!=='hub'&&!data.cursor&&await probePlug()){
  try{return await pulse('profile',data)}catch(e){notice=e.message+'。'}
 }
 const result=await post('/profile',data)
 if(notice)result.account.notice=notice+(result.account.notice||'')
 return result
}
function heatLibrary(run){
 if(!['all','dy'].includes(run.request.platform)||!run.request.q.trim())return
 pulse('library',{q:run.request.q,focus:run.request.focus}).then(rows=>{
  if(run===research&&rows.length){run.library=rows;refreshHeat()}
 }).catch(()=>{})
}

probePlug()
