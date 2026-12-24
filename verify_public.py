import time,sys
from concurrent.futures import ThreadPoolExecutor
import server,sources,public_web as w

def check(p,q):
    t=time.time()
    try:
        rows=sources.discover(p,q,'',server.find,server.score)
        print('RESULT',p,q,round(time.time()-t),len(rows),[(a['name'],a['match'],len(a.get('samples',[])),a.get('origin')) for a in rows[:12]],flush=True)
        print('SAMPLES',p,[(r['title'][:16],r.get('likes'),r.get('photo'),bool(w._posts.get((p,r['id']),[0,0,0])[2])) for a in rows for r in a.get('samples',[])],flush=True)
        a=next((x for x in rows if x.get('samples')),rows[0])
        r=sources.catalog(dict(q=q,focus='',name=a['name'],platform=p,uid=a['uid']),server.score,server.find)
        print('ACCOUNT',p,a['name'],len(r['items']),r['account']['notice'],round(time.time()-t),flush=True)
    except Exception as e:print(p,type(e).__name__,str(e)[:140],flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(2) as executor:
        for arg in sys.argv[1:]:executor.submit(check,*arg.split(':',1))
