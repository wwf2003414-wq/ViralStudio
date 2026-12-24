let activeReview=null,connectionStatus='',connectionTick=0
function paintAgent(){
 const b=$('#agentLabel')
 if(!b)return
 const plain=agent.kind==='plain'
 const state=plain?'未启用':connectionStatus||'检测中'
 b.dataset.state=state
 b.textContent=(plain?'智能体':agentNames[agent.kind])+' · '+state
 b.title='智能体连接设置 · 搜索与视频解读'
}
async function checkCurrent(){
 const tick=++connectionTick
 connectionStatus=''
 paintAgent()
 if(agent.kind==='plain')return
 try{
  await post('/connector',agent)
  if(tick===connectionTick)connectionStatus='已连接'
 }catch(e){if(tick===connectionTick)connectionStatus='待连接'}
 paintAgent()
 if(activeReview&&$('#reviewBox'))renderReview()
}
const canDirect=()=>['codex','local'].includes(agent.kind)
const deepApi=(op,data)=>location.port==='18761'?pulse(op,data):post('/'+op,data)
function deepNotice(){
 return '<p class="agentInsight"><b>Agent 深度拆解 · '+esc(agentNames[agent.kind])+'</b><br>'+(canDirect()?'将分批提交抽帧、语音候选、时间码和声音测量值。'+(agent.kind==='codex'?'使用 Codex 云端账户额度。':'请确认模型支持图片。')+'原视频与原音频留在本机。':'请先连接 Codex 或支持图片的本机视觉智能体。')+'</p>'
}
async function deepSubmit(url,data,headers){
 if(!canDirect())throw Error('请先连接可读图的智能体。')
 const conf={...agent}
 const r=await (headers?api(url,data,headers):post(url,data))
 const ids=r.ids||[r.id]
 try{await deepApi('deep-watch',{ids,confirm:true,agent:conf})}
 catch(e){say('素材已提交，打开报告时会再次连接智能体。'+e.message)}
 return r
}
const reviewInPage=run=>run===activeReview&&report?.id===run.id&&$('#sheet')&&$('#reviewBox')
function attachReview(){
 const run=activeReview={id:report.id,result:null,running:true,status:'检查深度报告',kind:agent.kind}
 renderReview()
 pollReview(run,true)
}
async function pollReview(run,initial=false){
 try{
  const state=await deepApi('deep',{id:run.id})
  if(!reviewInPage(run))return
  run.running=!!state.running
  run.warning=state.warning||''
  run.kind=state.kind||agent.kind
  run.status=state.status||''
  run.progress=state.progress||0
  if(state.analysis?.version===3)run.result=state.analysis
  if(initial&&!run.result&&!run.running&&!run.warning&&canDirect())return startReview(run,false)
  renderReview()
  if(run.running)setTimeout(()=>{if(reviewInPage(run))pollReview(run)},1800)
 }catch(e){if(reviewInPage(run)){run.running=false;run.warning=e.message;renderReview()}}
}
async function startReview(run=activeReview,retry=true){
 if(!canDirect()||connectionStatus==='待连接')return connectDialog()
 if(!reviewInPage(run)||run.running)return
 Object.assign(run,{running:true,warning:'',progress:0,status:'连接视觉智能体',kind:agent.kind})
 renderReview()
 try{
  await deepApi('deep-start',{id:run.id,agent:{...agent},confirm:true,retry})
  await pollReview(run)
 }catch(e){if(reviewInPage(run)){run.running=false;run.warning=e.message;renderReview()}}
}
const stamp=t=>sec(t)+'.'+String(Math.floor((t+.000001)*100)%100).padStart(2,'0')
const spanTime=s=>stamp(s.start)+' – '+stamp(s.end)
const numShot=n=>String(n).padStart(2,'0')
function renderReview(){
 const run=activeReview
 if(!run||!reviewInPage(run))return
 const a=run.result,need=!canDirect()||connectionStatus==='待连接'
 const note=run.running?(run.status||'正在拆解')+(run.progress?' · '+run.progress+'%':''):a?agentNames[a.kind]+' · 深度拆解完成':need?'需要视觉智能体':'尚未生成完整报告'
 const action=need?'连接智能体':run.warning?'重试深度拆解':a?'重新拆解':'开始深度拆解'
 $('#reviewBox').innerHTML='<div class="row wrap"><div class="flex1"><strong>'+esc(note)+'</strong><p>'+ (a?esc(a.stages.length+' 个章节 · '+a.segments.length+' 段分镜 · '+a.frames+' 张取样画面'):'分批核对原片画面，再梳理全片结构和节奏。')+'</p></div>'+(run.running?'<progress value="'+(run.progress||1)+'" max="100"></progress>':'<button id="runReview" class="outline" onclick="startReview()">'+action+'</button>')+'</div>'+(run.warning?'<p class="warn">'+esc(run.warning)+(a?' 已保留上一次成功报告。':'')+'</p>':'')+(a?'<div class="agentInsight"><b>核心看点</b><p>'+esc(a.overview)+'</p></div>':'')
 if(!a){
  $('#structureSource').textContent='Agent'
  $('#structureRows').innerHTML='<p class="sub">'+(run.running?'分析完成后会在这里显示章节及时间码。':'请先完成深度拆解。')+'</p>'
  return
 }
 if(run.painted===a.created)return
 run.painted=a.created
 $('#structureSource').textContent='Agent · '+a.stages.length+' 章'
 $('#structureRows').innerHTML=a.stages.map(s=>'<button class="stage" data-s="'+s.start+'" data-e="'+s.end+'" onclick="seek('+s.start+')"><small>'+spanTime(s)+'</small><b>'+esc(s.label)+'</b><p>'+esc(s.action)+'</p><p>'+esc(s.purpose)+'</p></button>').join('')
 $('#rhythmMeta').textContent='约 '+report.spans.at(-1).cut+' 镜 · 平均 '+(report.duration/report.spans.at(-1).cut).toFixed(1)+' 秒'
 $('#rhythmInsight').innerHTML='<div class="agentInsight"><p>'+esc(a.rhythm)+'</p></div>'
 $('#exportActions').innerHTML=(a.cues.length?'<button class="outline" onclick="download(\'srt\')">导出字幕</button>':'')+'<button class="outline" onclick="download(\'md\')">Markdown ↓</button><button class="black" onclick="download(\'html\',this)">导出图文报告 ↓</button>'
 $('#deepTabs').hidden=$('#sheet').hidden=false
 showTab(tab)
}
const soundProof=r=>[r.music?'平台曲名 · '+r.music:'',r.sound?.rms!=null?'全片混音 RMS '+r.sound.rms+' dBFS · 峰值 '+r.sound.peak+' dBFS':''].filter(Boolean).join(' ｜ ')
const detailLines=s=>[['画面脚本',s.script],['画面文字',s.screen],['口播原文',s.cues.map(c=>c.text).join(' ')],['画面逻辑',s.logic],['剪辑做法',s.edit],['声音',s.sound],['混音测量',audioText(s.audio)]].filter(x=>x[1])
const deepList=(label,body,time)=>'<div class="deepLine">'+(time!=null?'<button class="chip" onclick="seek('+time+')">'+stamp(time)+'</button>':'')+'<div><b>'+esc(label)+'</b><p>'+esc(body)+'</p></div></div>'
function showTab(i){
 const a=activeReview?.result
 if(!a)return
 const labels=['分镜脚本',a.cues.length?'口播原文':'','关键词','制作思路','音乐与音量','画面逻辑']
 tab=labels[i]?i:0
 $('#deepTabs').innerHTML=labels.map((t,k)=>t?'<button class="'+(k===tab?'on':'')+'" onclick="showTab('+k+')">'+t+'</button>':'').join('')
 const lead=t=>t?'<div class="agentInsight"><p>'+esc(t)+'</p></div>':''
 let h=''
 if(tab===0)h=a.segments.map((s,j)=>'<article class="deepShot" data-s="'+s.start+'" data-e="'+s.end+'"><button class="deepFrame" onclick="seek('+s.start+')"><img src="'+path()+j+'.jpg" loading="lazy"><small>▶ '+spanTime(s)+'</small></button><div><h3>'+numShot(s.id)+'　'+esc(s.stage)+'</h3>'+detailLines(s).map(([k,v])=>'<div class="deepPair"><b>'+k+'</b><p>'+esc(v)+'</p></div>').join('')+'</div></article>').join('')
 if(tab===1)h='<div class="row"><small>语音识别候选经 Agent 筛选，原句可点击回听。</small><button class="outline" onclick="copyText()">复制全文</button></div>'+lead(a.speech)+a.cues.map(c=>'<button class="cue" data-s="'+c.start+'" data-e="'+c.end+'" onclick="seek('+c.start+')"><small>'+stamp(c.start)+'</small>'+esc(c.text)+'</button>').join('')
 if(tab===2)h=a.keywords.map(x=>deepList(x.term,x.why,a.segments[x.shot-1].start)).join('')
 if(tab===3)h=lead(a.production)+a.steps.map((x,k)=>deepList(numShot(k+1)+'　'+x.step,x.detail)).join('')
 if(tab===4)h=lead(a.sound)+deepList(soundProof(report)||'没有可核实的音轨信息','电平来自全片混音。音乐检出比例指可检测到音乐的时间占比。')+a.segments.filter(s=>s.audio||s.sound).map(s=>deepList(s.stage,[s.sound,audioText(s.audio)].filter(Boolean).join(' · '),s.start)).join('')
 if(tab===5)h=lead(a.visual)+a.segments.map(s=>deepList(s.stage,s.logic,s.start)).join('')
 $('#sheet').innerHTML=h
 sync()
}
async function copyText(){
 try{await navigator.clipboard.writeText(activeReview.result.cues.map(c=>c.text).join('\n'));say('已复制口播')}catch{say('请导出字幕')}
}

function reportSections(a,r){
 const part=(title,body,rows=[])=>({title,body,rows})
 const all=[part('核心看点',a.overview),part('脚本结构','',a.stages.map(x=>[spanTime(x)+'　'+x.label,x.action+'\n'+x.purpose])),
  part('全片节奏',a.rhythm),part('画面逻辑',a.visual),
  part('分镜脚本','',a.segments.map((s,i)=>[numShot(s.id)+'　'+spanTime(s)+'　'+s.stage,detailLines(s).filter(x=>x[0]!=='口播原文'),i]))]
 if(a.cues.length)all.push(part('口播原文',a.speech,a.cues.map(c=>[stamp(c.start),c.text])))
 all.push(part('关键词','',a.keywords.map(k=>[k.term+'　'+stamp(a.segments[k.shot-1].start),k.why])))
 if(a.sound||soundProof(r))all.push(part('音乐与音量',[a.sound,soundProof(r),'电平为混音测量，音乐检出率为时间占比。'].filter(Boolean).join('\n')))
 all.push(part('制作思路与复拍步骤',a.production,a.steps.map((x,i)=>[numShot(i+1)+'　'+x.step,x.detail])))
 return all
}
const docTitle=(a,r)=>[r.author,stamp(r.duration),a.stages.length+' 章',a.segments.length+' 段',a.frames+' 张取样画面',agentNames[a.kind]].filter(Boolean).join('　·　')
function mdText(t){return esc(t).replace(/([\\#*_~\x60[\]|>])/g,'\\$1').replace(/\r?\n/g,'  \n')}
function markdown(a,r){
 const lines=['# '+mdText(r.title),mdText(docTitle(a,r))]
 for(const [i,part] of reportSections(a,r).entries()){
  lines.push('## '+numShot(i+1)+'　'+part.title)
  if(part.body)lines.push(mdText(part.body))
  for(const [head,body] of part.rows){
   if(Array.isArray(body))lines.push('### '+mdText(head),body.map(([k,v])=>'**'+k+'**　'+mdText(v)).join('  \n'))
   else lines.push('**'+mdText(head)+'**  \n'+mdText(body))
  }
 }
 return lines.join('\n\n')
}
function subtitles(cues){
 const ts=t=>new Date(Math.round(t*1000)).toISOString().slice(11,23).replace('.',',')
 return cues.map((c,i)=>[i+1,ts(c.start)+' --> '+ts(c.end),c.text].join('\n')).join('\n\n')+'\n'
}
async function dataImage(url){
 const res=await fetch(url)
 if(!res.ok)throw Error('有分镜图未读取完成，请重试导出。')
 const blob=await res.blob()
 if(!blob.type.startsWith('image/'))throw Error('分镜图格式异常。')
 return new Promise((ok,fail)=>{const f=new FileReader();f.onload=()=>ok(f.result);f.onerror=fail;f.readAsDataURL(blob)})
}
async function offlineReport(a,r,button){
 const sections=reportSections(a,r),pics=[]
 for(let i=0;i<a.segments.length;i+=6){
  if(button)button.textContent='打包分镜 '+Math.min(i+6,a.segments.length)+' / '+a.segments.length
  pics.push(...await Promise.all(a.segments.slice(i,i+6).map((_,j)=>dataImage('/data/'+r.id+'/'+(i+j)+'.jpg'))))
 }
 const css='*{box-sizing:border-box}html{scroll-behavior:smooth}body{font:16px/1.75 system-ui,"Microsoft YaHei",sans-serif;color:#222824;background:#faf9f6;max-width:960px;margin:auto;padding:4vw;overflow-wrap:anywhere}header{border-top:5px solid #e85532;padding:26px 0}small,h2 span{color:#b84325;font-weight:bold;letter-spacing:.08em}h1{font-size:clamp(24px,4vw,40px);line-height:1.3;margin:.5em 0}h2{padding-top:26px;border-top:1px solid #bbb8ae}h3{font-size:16px;margin:0 0 6px}nav{display:flex;gap:6px;flex-wrap:wrap}a{color:#245b48;text-decoration:none;padding:4px 10px;border:1px solid #d4ded6;border-radius:7px;font-size:14px}article{padding:15px 0;border-bottom:1px solid #e6e4dc;break-inside:avoid}p{white-space:pre-line;margin:4px 0 9px}section>p{padding:16px;background:#eef4ef;border-left:3px solid #368266}.shot{display:grid;grid-template-columns:26% 1fr;gap:22px}img{width:100%;max-height:320px;object-fit:contain;background:#202422;border-radius:8px}b{color:#27604a;font-size:14px}footer{font-size:12px;margin-top:28px;color:#686d68}@media screen and (max-width:580px){.shot{display:block}}@media print{body{padding:0;background:white;font-size:11pt}nav{display:none}h2,h3{break-after:avoid}@page{margin:16mm}}'
 return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'"><title>'+esc(r.title)+'</title><style>'+css+'</style><body><header><small>逐帧　/　视频深度拆解</small><h1>'+esc(r.title)+'</h1>'+esc(docTitle(a,r))+'</header><nav>'+sections.map((p,i)=>'<a href="#p'+i+'">'+p.title+'</a>').join('')+'</nav>'+
 sections.map((p,i)=>'<section id="p'+i+'"><h2><span>'+numShot(i+1)+'</span>　'+p.title+'</h2>'+(p.body?'<p>'+esc(p.body)+'</p>':'')+p.rows.map(([head,body,j])=>'<article'+(j!=null?' class="shot"><img alt="第 '+(j+1)+' 段" src="'+pics[j]+'">':'>')+'<div><h3>'+esc(head)+'</h3>'+(Array.isArray(body)?body.map(([k,v])=>'<p><b>'+k+'</b>　'+esc(v)+'</p>').join(''):'<p>'+esc(body)+'</p>')+'</div></article>').join('')+'</section>').join('')+
 '<footer>按原片取样分析，时间码可回原片核对。'+(a.cues.length?'语音原文来自自动识别与智能体筛选，可能存在错字。':'')+'复拍步骤为创作建议。</footer></body></html>'
}
async function download(ext,btn){
 const a=activeReview?.result,r=report
 if(!a||ext==='srt'&&!a.cues.length)return
 if(btn)btn.disabled=true
 try{
  const text=ext==='srt'?subtitles(a.cues):ext==='md'?markdown(a,r):await offlineReport(a,r,btn)
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([text],{type:(ext==='html'?'text/html':ext==='md'?'text/markdown':'text/plain')+';charset=utf-8'}))
  link.download=r.title.replace(/[\\/:*?"<>|]/g,'_').slice(0,98)+' · '+(ext==='srt'?'口播':'深度拆解')+'.'+ext
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000)
 }catch(e){say(e.message||'导出失败，请重试。')}finally{if(btn){btn.disabled=false;btn.textContent='导出图文报告 ↓'}}
}

