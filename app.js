const $=s=>document.querySelector(s),content=$('#content'),modal=$('#modal'),esc=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const sec=n=>Math.floor(n/60).toString().padStart(2,'0')+':'+Math.floor(n%60).toString().padStart(2,'0')
const fmt=n=>n==null?'未知':n>=1e4?+(n/1e4).toFixed(1)+'万':n.toLocaleString()
let items=[],suggest=[],active='home',report=null,order='score',searched=false,serial=0,theme=0,timer,job=null,selection,cache=JSON.parse(localStorage.getItem('zframe1')||'{}')
function say(s){let t=$('#toast');t.textContent=s;t.hidden=false;clearTimeout(timer);timer=setTimeout(()=>t.hidden=true,3000)}
async function api(path,body,headers={}){
 const res=await fetch(path,{method:body==null?'GET':'POST',body,headers:{'X-Studio':'1',...headers}})
 if(!res.ok&&res.status!==400)throw Error('无法连接工作台，请检查本地服务。')
 const obj=await res.json();if(obj.error)throw Error(obj.error);return obj
}
function dialog(title,inside){modal.innerHTML='<div class="row"><h3 class="flex1">'+esc(title)+'</h3><button class="close" aria-label="关闭" onclick="modal.close()">×</button></div>'+inside;modal.showModal()}
modal.onclick=e=>{if(e.target===modal&&e.clientX<modal.getBoundingClientRect().left)modal.close()}
const arts=[
'<path fill="#ff9c44" d="M110 180 202 40 295 180Z"/><circle cx="216" cy="110" r="68" fill="#ff6336"/><g transform="rotate(13 205 111)"><rect x="137" y="69" width="143" height="96" rx="14" fill="#252622"/><path fill="#252622" d="M169 76l7-22h56l9 22"/><circle cx="208" cy="114" r="46" fill="#fff1cc"/><circle cx="208" cy="114" r="36" fill="#202421"/><circle cx="203" cy="108" r="22" fill="#525049"/><circle cx="193" cy="101" r="9" fill="white"/><rect x="148" y="78" width="15" height="7" fill="#ff7146"/></g><path fill="#fff" d="m260 18 4 13 14 5-14 4-4 14-4-14-14-4 14-5z"/>',
'<circle cx="226" cy="69" r="39" fill="#ffeff1"/><path fill="#709f8a" d="m27 180 123-109 47 53 64-85 57 57v95Z"/><path d="m120 97 30-26 28 32-25-12-7 9-6-10zm113-21 28-37 29 29-26-9-8 15-5-9Z" fill="white"/><path fill="#20554d" d="M20 180q120-99 200-47L305 85v95Z"/><path fill="#ffedac" d="M167 180q-65-21 13-39t-20-24q115-5 43 25-48 19 43 38Z"/><path fill="#123e36" d="m259 77-26 56h14l-24 42h75l-24-42h14Z"/>',
'<g transform="rotate(-18 205 108)"><rect x="147" y="13" width="116" height="189" rx="20" fill="#262431"/><rect x="155" y="21" width="100" height="173" rx="15" fill="#8970ed"/><path fill="#d9d2ff" d="M155 129q98-130 100-50v99H155Z"/><rect x="189" y="26" width="32" height="7" rx="4" fill="#24222f"/><path d="m219 55-49 65h31l-14 46 55-76h-32Z" fill="#ffec77"/></g><path d="m122 88 6 17 17 6-17 6-6 17-6-17-17-6 17-6Z" fill="white"/>',
'<circle cx="214" cy="123" r="92" fill="#e58845"/><circle cx="214" cy="116" r="91" fill="#fff9e2"/><circle cx="214" cy="116" r="72" fill="#fb623d"/><path d="M156 113Q137 77 184 71T229 89Q282 98 251 137T191 158Q152 157 156 113" fill="#fff8e7"/><circle cx="208" cy="114" r="31" fill="#ffbb21"/><path d="M189 104q7-11 17-10" fill="none" stroke="white" stroke-width="6" stroke-linecap="round"/><path d="M232 20q34-20 41-4-16 34-41 4M177 160q-33-41-44-19 22 36 44 19" fill="#2a7255"/>'
]
function fresh(){
 const data=theme++%2?[['人像构图','手机人像摄影'],['户外运动','新手徒步装备'],['效率工具','办公效率工具'],['生活方式','一人食晚餐']]:[['摄影教学','城市摄影'],['旅行记录','小众旅行目的地'],['数码测评','手机续航实测'],['美食制作','十分钟早餐']]
 $('#themes').innerHTML=data.map(([name,q],i)=>`<button class="theme" style="--bg:${['#ffe1c5','#d3e9d9','#e3dcff','#ffebae'][i]}" onclick="quick('${q}')"><div>${name}<small>${q}</small></div><svg viewBox="0 0 284 180" preserveAspectRatio="xMaxYMax slice">${arts[i]}</svg><i>↗</i></button>`).join('')
}
fresh()
$('#home').classList.add('on')
function quick(q){$('#q').value=q;$('#form').requestSubmit()}
const inputs=()=>({q:$('#q').value.trim(),focus:$('#focus').value.trim(),platform:$('#platform').value,order:'totalrank'})
function layout(name){
 active=name;serial++;window.scrollTo(0,0)
 document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.id===name))
 $('#search').hidden=name!=='home';$('#topics').hidden=name!=='home'||searched
 $('#search').classList.toggle('compact',searched)
 content.innerHTML=''
}
function empty(title,desc,action=''){content.innerHTML=`<div class="box"><h2>${esc(title)}</h2><p>${esc(desc)}</p><div class="actions">${action}</div></div>`}
async function go(name){
 layout(name)
 if(name==='home'||name==='saved'){return accountList(name)}
 if(name==='queue')return showQueue()
 if(job){progress(job)}
 else{
  let id=serial
  try{let videos=await api('/history');if(id!==serial)return
   if(!videos.length)return empty('还没有拆解记录','导入视频后，分镜、口播和节奏分析会保存在本机。','<button class="primary" onclick="upload()">导入视频</button>')
   content.innerHTML='<h2>我的拆解 · '+videos.length+'</h2><p class="sub">点击单条视频查看报告。未生成新版报告的作品将由当前视觉智能体拆解，云端连接会使用账户额度。</p><div class="grid">'+videos.map(v=>`<article class="card"><button class="cover" onclick="openReport('${v.id}')"><img src="/data/${v.id}/0.jpg"><small>${sec(v.duration)}</small></button><div class="info"><button onclick="openReport('${v.id}')"><h3>${esc(v.title)}</h3></button><div class="meta">${(v.author?esc(v.author)+' · ':'')+new Date(v.created*1000).toLocaleString()}</div></div></article>`).join('')+'</div>'
  }catch(e){empty('读取失败',e.message)}
 }
}
function upload(i){
 selection=i==null?null:items[i]
 const v=selection
 dialog('导入视频',`<p>${v?esc(v.title):'只处理本次选择的视频。支持 MP4、MOV、WebM、MKV 和 AVI，最长 30 分钟，最大 650 MB。'}</p>
 <label>选择本机视频<input type="file" id="file" accept="video/*,.mkv,.avi"></label>
 <label>或粘贴公开链接<input id="link" placeholder="抖音、小红书、YouTube 或哔哩哔哩" value="${esc(v?.source||'')}"></label>
 <label>关注的关键词<input id="focus2" placeholder="如 开箱 价格 对比" value="${esc(v?[...v.keywords,...v.goals].join(' '):[inputs().q,inputs().focus].join(' ').trim())}"></label>
 <p class="sub">请只导入有权处理的素材。视频和报告保存在本工作台。</p>${deepNotice()}
 <div class="warn" id="err"></div><div class="actions"><button class="primary" id="start" onclick="start()">开始拆解</button><button class="outline" onclick="modal.close()">取消</button></div>`)
}
function videoId(url){
 try{
 const u=new URL(url),h=u.hostname
 let id=''
 if(/(^|\.)bilibili\.com$/.test(h))id=u.pathname.match(/\/video\/(BV[\w]{10})/)?.[1]||''
 if(/(^|\.)youtube\.com$/.test(h))id=u.searchParams.get('v')||u.pathname.match(/^\/(?:shorts|embed|live)\/([\w-]{11})/)?.[1]||''
 if(h==='youtu.be')id=u.pathname.slice(1,12)
 return /^(BV[\w]{10}|[\w-]{11})$/.test(id)?id:''
 }catch{return ''}
}
async function start(){
 if(!canDirect())return connectDialog()
 if(job){$('#err').textContent='已有任务在处理，请稍后再试。';return}
 const file=$('#file').files[0],vid=file?'':videoId($('#link').value.trim())
 if(!file&&!vid){
  const url=$('#link').value.trim()
  const p=/https?:\/\/(?:[a-z0-9-]+\.)?(?:douyin|iesdouyin)\.com\//i.test(url)?'dy':/https?:\/\/(?:[a-z0-9-]+\.)?(?:xiaohongshu\.com|xhslink\.(?:com|cn))\//i.test(url)?'xhs':''
  if(!p){$('#err').textContent='请选择文件或填写支持平台的视频链接。';return}
  const btn=$('#start'),err=$('#err')
  btn.disabled=true;btn.textContent='核实公开作品…'
  try{
   await deepSubmit('/share',{url,platform:p,focus:$('#focus2').value,model:''})
   if(btn.isConnected){modal.close();go('queue')}
  }catch(ex){err.textContent=ex.message;btn.disabled=false;btn.textContent='重新导入'}
  return
 }
 if(file?.size>650*1024*1024){$('#err').textContent='视频超过 650 MB。';return}
 let title=selection?.title||file?.name||vid
 const e=encodeURIComponent,head={'X-Video':vid,'X-Title':e(title),'X-Focus':e($('#focus2').value),'X-Model':e('')}
 $('#start').disabled=true;$('#start').textContent='正在导入…'
 try{
 const r=await deepSubmit('/analyze',file||'',head)
 modal.close();job={id:r.id,title};go('history')
 }catch(ex){$('#err').textContent=ex.message;$('#start').disabled=false;$('#start').textContent='重新导入'}
}
async function progress(task){
 const id=serial
 try{
 while(id===serial){
 const r=await api('/status/'+task.id)
 if(id!==serial)return
 if(r.progress===100){job=null;return openReport(task.id)}
 empty(task.title,'准备原片与时间码 · '+r.progress+'%','<progress max="100" value="'+r.progress+'"></progress>')
 await new Promise(resolve=>setTimeout(resolve,1000))
 }
 }catch(e){job=null;if(id===serial)empty('没有完成拆解',e.message,'<button class="primary" onclick="upload()">重新导入</button>')}
}
function path(){return '/data/'+report.id+'/'}
let tab=0
async function openReport(key){
 layout('history');const id=serial
 try{const data=await api('/data/'+key+'/report.json');if(id!==serial)return;report=data}
 catch(e){return empty('未找到报告',e.message)}
 let r=report;tab=0
 content.innerHTML=`<div class="row wrap"><div class="flex1"><button class="faint" onclick="go('history')">← 我的拆解</button><h2>${esc(r.title)}</h2><div class="sub">${esc(r.author||'视频拆解')} · <button onclick="windowDownload()">保存视频 ↓</button></div></div>
 <div id="exportActions" class="actions"></div></div>
 <section id="reviewBox" class="reviewBox" aria-live="polite"></section>
 <div class="viewer"><video id="player" controls playsinline preload="metadata" src="${path()}video.mp4"></video>
 <section class="panel side"><div class="row"><h3>脚本结构</h3><small id="structureSource"></small></div><div class="scrolly"><div id="structureRows"></div></div></section></div>
 <div class="panel"><div class="row"><h3>全片节奏　<small id="clock">00:00 / ${sec(r.duration)}</small></h3><span class="sub" id="rhythmMeta"></span></div>
 <div class="track" id="track" title="点击或拖动定位原片"><div class="strip">${r.spans.map((s,i)=>`<img loading="lazy" src="${path()+i}.jpg" style="width:${(s.end-s.start)*100/r.duration}%">`).join('')}</div><canvas width="1500" height="68"></canvas><i id="head"></i></div>
 <div class="row"><small>00:00</small><small>画面取样 · ${r.wave.length?'音量波形':'无波形'} · 点击定位</small><small>${sec(r.duration)}</small></div><div id="rhythmInsight"></div></div>
 <div class="tabs" id="deepTabs" hidden></div><div id="sheet" class="panel" hidden></div>`
 const ctx=$('canvas').getContext('2d'),w=1500/r.wave.length
 ctx.fillStyle='#ec6447';r.wave.forEach((v,i)=>ctx.fillRect(i*w,34-31*v,w*.72,Math.max(2,v*62)))
 const track=$('#track')
 function move(e){const b=track.getBoundingClientRect();seek(Math.max(0,Math.min(1,(e.clientX-b.left)/b.width))*r.duration)}
 track.onpointerdown=e=>{track.setPointerCapture(e.pointerId);move(e)}
 track.onpointermove=e=>{if(track.hasPointerCapture(e.pointerId))move(e)}
 $('#player').ontimeupdate=sync
 attachReview()
}
function sync(){
 const v=$('#player');if(!v)return
 let t=v.currentTime
 $('#head').style.left=t*100/report.duration+'%'
 $('#clock').textContent=sec(t)+' / '+sec(report.duration)
 document.querySelectorAll('[data-s]').forEach(el=>{
 let on=+el.dataset.s<=t&&+el.dataset.e>t
 if(on&&!el.classList.contains('active')&&el.classList.contains('stage'))el.parentElement.scrollTop=el.offsetTop-el.parentElement.offsetTop
 el.classList.toggle('active',on)
 })
}
function seek(n){$('#player').currentTime=n;sync()}
// Report rendering and export live in director.js.
