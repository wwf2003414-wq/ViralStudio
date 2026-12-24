import sys,time,subprocess,os,requests
sys.path.insert(0,'packages')
from playwright.sync_api import sync_playwright
server=subprocess.Popen([sys.executable,'server.py','--test'],env={**os.environ,'STUDIO_PORT':'18769'})
base='http://127.0.0.1:18769'
try:
 time.sleep(1.5)
 with sync_playwright() as run:
  browser=run.chromium.launch(channel='chrome',headless=True)
  p=browser.new_page(viewport={'width':1350,'height':850})
  p.set_default_timeout(60000)
  p.on('pageerror',lambda e:print('ERROR',e,flush=True))
  p.goto(base)
  p.locator('#platform').select_option('yt')
  p.fill('#q','Snowflakes Particles Royalty Free HD Video Footage CC0')
  p.click('#form button')
  p.wait_for_function("document.querySelector('.account')||document.body.innerText.includes('未能读取')")
  print(p.inner_text('#content')[:240],flush=True)
  idx=p.evaluate("candidates.findIndex(a=>a.uid==='UCtRq0_0Q3wPS_tsJwyo9L-w')")
  assert idx>=0
  p.locator('.account').nth(idx).click()
  p.locator('.profile').wait_for()
  print(p.inner_text('#content')[:250],flush=True)
  p.click('.profile button')
  p.locator('.tools input').fill('Snowflakes Particles Royalty Free')
  p.wait_for_timeout(700)
  p.screenshot(path='checks/profile.png')
  i=p.evaluate("listed().findIndex(([v])=>v.id==='vEtPeZD0ka0')")
  assert i>=0
  p.locator('#works input').nth(i).check()
  assert p.evaluate("Array.from(selected).map(i=>works[i].id)") == ['vEtPeZD0ka0']
  p.click('#submitJobs')
  p.click('#runJobs')
  p.locator('.task').first.wait_for()
  for _ in range(100):
   tasks=requests.get(base+'/queue',headers={'X-Studio':'1'}).json()
   if tasks and (tasks[-1].get('error') or tasks[-1].get('progress')==100):break
   time.sleep(1)
  print(tasks,flush=True)
  if tasks[-1].get('progress')==100:
   p.locator('.task .black').first.click()
   p.locator('#player').wait_for()
   p.locator('.tabs button').nth(5).click()
   print(p.inner_text('#sheet')[:220])
  assert len(p.context.pages)==1 and p.url.rstrip('/')==base
  browser.close()
finally:
 server.terminate()
 server.wait()
