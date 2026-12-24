let siteStates={},siteTimer,siteSeq=0
const siteKeys=['dy','xhs']
function sitePanel(){
 const phrase=$('#q').value.trim()
 dialog('登录原站',`<p>打开独立的 Chrome 窗口，在抖音和小红书官网自行登录。启用后，RDA 会在这些窗口中搜索、读取你点开的作者主页，并下载你选定且允许保存的作品。无需向工作台提供密码或 Cookie。</p>
 <label>验证用的搜索词<input maxlength="100" id="siteQuery" value="${esc(phrase&&!phrase.includes('://')?phrase.slice(0,100):'摄影')}"></label>
 <div class="siteRows">${siteKeys.map(p=>`<section class="siteRow" id="site-${p}"></section>`).join('')}</div>
 <div id="siteError" class="warn" role="alert"></div>
 <p>登录后点「验证并启用」，会在原站用上面的词试搜。请保留窗口，最小化即可。所有窗口关闭或本机服务重启后，连接失效。</p>
 <div class="actions"><button class="outline" id="openSites" onclick="openSites()">打开两个原站</button><button class="primary" id="searchSites" disabled onclick="startSites()">用已连接原站搜索</button></div>`)
 paintSites()
 refreshSites()
}
function paintSites(){
 const ready=siteKeys.filter(p=>siteStates[p]?.status==='ready')
 const btn=$('#siteButton')
 btn.textContent=ready.length?ready.length===2?'原站可用 · 2/2':platformNames[ready[0]]+' · 站内可用':'登录原站'
 btn.classList.toggle('sitesReady',!!ready.length)
 if(!modal.open||!$('#siteQuery'))return
 for(const p of siteKeys){
  const s=siteStates[p]||{status:'off',message:'未连接'}
  const busy=['opening','checking','closing','searching'].includes(s.status)
  const opened=['waiting','ready'].includes(s.status)
  const row=$('#site-'+p)
  const label=platformNames[p]
  const html=`<div class="row"><strong>${label}</strong><small class="${s.status==='ready'?'sitesReady':''}">${esc(s.message)}</small></div>
  <div class="actions"><button class="outline" onclick="siteOp('${p}','open')" ${busy?'disabled':''}>${opened?'显示原站':'打开'+label+'登录'}</button>
  ${opened?`<button class="black" onclick="siteOp('${p}','check')">${s.status==='ready'?'重新验证':'验证并启用'}</button><button class="faint" onclick="siteOp('${p}','close')">断开</button>`:''}</div>`
  if(row.dataset.state!==html){row.innerHTML=html;row.dataset.state=html}
 }
 $('#openSites').disabled=siteKeys.every(p=>!['off','error'].includes(siteStates[p]?.status||'off'))
 $('#searchSites').disabled=!ready.length
}
async function refreshSites(){
 const seq=++siteSeq
 clearTimeout(siteTimer)
 try{
  const status=await api('/site-session')
  if(seq!==siteSeq)return
  const changed=siteKeys.some(p=>siteStates[p]?.status!==status[p]?.status)
  siteStates=status;paintSites()
  if(changed&&active==='queue')showQueue()
 }catch(e){if($('#siteError'))$('#siteError').textContent=e.message}
 if(seq===siteSeq&&(modal.open&&$('#siteQuery')||siteKeys.some(p=>!['off','error'].includes(siteStates[p]?.status||'off')))){
  siteTimer=setTimeout(refreshSites,modal.open&&$('#siteQuery')?1700:15000)
 }
}
async function siteOp(p,op){
 const q=$('#siteQuery').value.trim()
 if(op==='check'&&!q){$('#siteError').textContent='请先输入一个验证用的搜索词。';return}
 $('#siteError').textContent=''
 try{
  siteStates[p]=await post('/site-session',{platform:p,op,q})
  paintSites()
 }catch(e){if($('#siteError'))$('#siteError').textContent=e.message}
 refreshSites()
}
async function openSites(){
 const unopened=siteKeys.filter(p=>['off','error'].includes(siteStates[p]?.status||'off'))
 await Promise.all(unopened.map(p=>siteOp(p,'open')))
}
function startSites(){
 const q=$('#siteQuery').value.trim()
 if(!q){$('#siteError').textContent='请填写想搜索的选题。';return}
 const ready=siteKeys.filter(p=>siteStates[p]?.status==='ready')
 if(!ready.length)return
 modal.close()
 $('#platform').value=ready.length===2?'all':ready[0]
 $('#mode').value='content';$('#q').value=q;info()
 $('#form').requestSubmit()
}
refreshSites()
