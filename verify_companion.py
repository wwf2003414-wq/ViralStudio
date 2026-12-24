"""Test connector markup against simulated public cards, no real browser profiles."""
import sys,os,threading,time
os.environ['STUDIO_PORT']='18776'
sys.argv.append('--test')
import server,companion,requests
from playwright.sync_api import sync_playwright
from concurrent.futures import ThreadPoolExecutor
key='a'*24
examples={
    'dy':('https://www.douyin.com/search/sample?type=video',
    '<li><a href="/video/1234567890123456">广告设计</a><a href="/user/MSabcdefghijkl">样例作者</a></li>'),
    'xhs':('https://www.xiaohongshu.com/search_result?keyword=sample',
    f'<section class="note-item"><a class="cover" href="/search_result/{key}?temporary=redacted">设计</a><span class="title">广告设计</span><a href="/user/profile/{key}?temporary=redacted">样例作者</a></section>')}
http=server.ThreadingHTTPServer(('127.0.0.1',server.PORT),server.Handler)
threading.Thread(target=http.serve_forever,daemon=True).start()
base='http://'+server.HOST+'/bridge'
hdr={'X-Studio':'1'}
assert requests.get(base+'/next').status_code==403
assert requests.get(base+'/next',headers=hdr).json()=={}
js=(server.ROOT/'browser-connector'/'worker.js').read_text('utf8')
js=js[js.index('function cardsFromPage'):js.index('async function readSearch')]
with sync_playwright() as pw,ThreadPoolExecutor(1) as pool:
    b=pw.chromium.launch(channel='chrome',headless=True)
    for k,(url,body) in examples.items():
        tab=b.new_page()
        tab.route('**/*',lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=body))
        tab.goto(url)
        result=tab.evaluate('('+js+')',k)
        assert len(result['cards'])==1 and 'temporary' not in str(result)
        job=pool.submit(companion.search,k,'设计')
        for _ in range(10):
            task=requests.get(base+'/next',headers=hdr).json()
            if task:break
            time.sleep(.03)
        assert task['platform']==k
        assert requests.post(base+'/reply',headers=hdr,json=dict(result,id=task['id'])).json()['ok']
        rows,refs,msg=job.result()
        assert len(rows)==1 and rows[0][0]['name']=='样例作者' and not msg
        print(k,'PASS')
        tab.close()
    b.close()
http.shutdown()
