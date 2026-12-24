"""Print only aggregate page observations about requested queue items."""
import site_media as media
from playwright.sync_api import sync_playwright
from urllib.parse import urlsplit
from engine import requests
if __name__=='__main__':
    entries=requests.get('http://127.0.0.1:18761/queue',headers={'X-Studio':'1'}).json()
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome',headless=True)
        for uid,vid in dict.fromkeys((r['uid'],r['vid']) for r in entries if r['platform']=='xhs' and r.get('error')):
            p=b.new_page(locale='zh-CN')
            try:
                link=media.original_link(p,'xhs',uid,vid)
                print(uid[:5],p.title()[:42],urlsplit(link).path,bool(urlsplit(link).query),flush=True)
                p.goto(link,wait_until='domcontentloaded',timeout=14000)
                p.wait_for_timeout(3000)
                d=p.evaluate(media.DETAIL,False)
                print(p.title()[:40],media.target('xhs',p.url,uid,vid),d.get('problem'),[uid in x for x in d.get('owners',[])],d.get('ready'),len(d.get('urls',[])),flush=True)
            except Exception as e:print(type(e).__name__)
            p.close()
        b.close()
