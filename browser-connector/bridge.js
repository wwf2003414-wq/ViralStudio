const btn=document.getElementById('link'), state=document.getElementById('state')
let active=false,waiting=false
btn.disabled=false;btn.textContent='启用本次连接'
btn.onclick=e=>{
 if(!e.isTrusted)return
 active=!active
 btn.textContent=active?'停止连接':'启用本次连接'
 state.textContent=active?'已连接，等待工作台检索':'连接已停止'
 if(active)poll()
}
const headers={'X-Studio':'1'}
async function relay(path,body={}){
 const res=await fetch('http://127.0.0.1:18762/'+path,{method:'POST',headers,body:JSON.stringify(body)})
 return res.json()
}
async function poll(){
 if(!active||waiting)return
 waiting=true
 try{
  const scan=await relay('next').catch(()=>({}))
  const task=scan.id?scan:await (await fetch('/bridge/next',{headers,cache:'no-store'})).json()
  if(task.id&&active){
   const name=task.platform==='dy'?'抖音':'小红书'
   state.textContent='正在读取'+name+(task.vid?'原作品署名':task.uid?'作者主页':(' · '+task.q))+'…'
   await chrome.runtime.sendMessage(task).then(async r=>{
    if(!active)return
    if(scan.id)await relay('reply',{id:task.id,...r})
    else await fetch('/bridge/reply',{method:'POST',headers,body:JSON.stringify({id:task.id,...r})})
    state.textContent=name+' · '+(task.vid&&r.profile?'已核对作品作者':({login:'请在平台完成登录或验证后重搜',empty:'没有可识别的卡片',failed:'页面读取失败'}[r.status]||('读取 '+r.cards.length+' 条作品，等待下次搜索')))
    if(r.diag?.works!=null&&r.status!=='login')state.textContent+=' · 作品链接 '+r.diag.works+' / 作者链接 '+r.diag.authors+' / 卡片 '+r.diag.blocks+' / 可见点赞 '+r.diag.stats
   }).catch(()=>{state.textContent='未能连接扩展，请重新打开此页'})
  }
 }catch(e){state.textContent='等待工作台服务恢复…'}
 finally{waiting=false}
}
setInterval(poll,1300)
setInterval(()=>{if(active&&waiting)relay('ping').catch(()=>{})},4000)
