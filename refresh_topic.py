"""Recheck links discovered in the explicit topic search. No local media."""
import json,time,sys
import public_web as web
from engine import ROOT
def refresh(ids):
    f=ROOT/'topic-hits.json'
    out=[row for row in json.loads(f.read_text('utf8')) if 0<=time.time()-row[1].get('observed',0)<86400] if f.exists() else []
    ids=[n for n in dict.fromkeys(ids) if n.isdecimal() and 10<=len(n)<=24 and all(v['id']!=n for a,v in out)]
    for i in range(0,len(ids),1):
        for vid,(a,v,url) in web.details('dy',ids[i:i+1]).items():
            print(a['name'][:18],v.get('likes'),v['title'][:16],flush=True)
            v['source']='https://www.douyin.com/video/'+vid
            v['observed']=int(time.time())
            v['description']=v.get('description','')[:600]
            v['hasStream']=bool(url)
            out.append([a,v])
        if out:
            tmp=ROOT/'topic-hits.tmp'
            tmp.write_text(json.dumps(out,ensure_ascii=False),'utf8')
            tmp.replace(ROOT/'topic-hits.json')
        if i>=6 and not out:break
    print('total',len(out))
if __name__=='__main__':refresh(sys.argv[1:])
