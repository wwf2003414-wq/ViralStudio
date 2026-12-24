"""Transparent, sample-based account relevance. Identity is separate from similarity."""
import re,unicodedata
from collections import Counter
from functools import lru_cache
from engine import terms

def norm(s):
    return re.sub(r'[\s@＠]+','',unicodedata.normalize('NFKC',str(s or '')).casefold())

@lru_cache(maxsize=4096)
def tokens(s):
    return tuple(dict.fromkeys(w for w in terms(s) if w not in ('作者','分享','喜欢','推荐','平台','博主','内容','小红书','抖音','作品','评论','关注','热门','记录','分享给','生活','日常')))

def name_type(name,want):
    key=norm(want)
    if key and norm(name)==key:return '参考同名'
    if len(key)>=3 and key in norm(name):return '昵称包含'
    return ''

def identity(a,q,ref):
    handle=norm(a.get('handle'))
    names={norm(a.get('name')),handle}-{''}
    if ref.get('uid') and ref.get('platform')==a['platform']:
        if a['uid']==ref['uid']:return '指定账号'
        if norm(ref.get('name')) in names:return ''
    if norm(ref.get('name')) in names:return '参考同名'
    if norm(q) in names:return '原词同名'
    if name_type(a.get('name'),ref.get('name'))=='昵称包含':return '昵称包含'
    return ''

def reference_words(rows,ref):
    if not ref.get('name'):return []
    owners={}
    for a,v in rows:
        if identity(a,'',ref) in ('指定账号','参考同名'):
            owners.setdefault((a['platform'],a['uid']),[]).append(v['title'][:120])
    texts=ref.get('titles') or (next(iter(owners.values()))[:8] if len(owners)==1 else [])
    counts=Counter(w for t in texts for w in tokens(t) if w not in norm(ref['name']))
    return [w for w,n in counts.most_common(12)]

def body(v):
    return ' '.join([v['title'],v.get('description','')[:500],v.get('shortTitle',''),v.get('longTitle',''),*v.get('topics',[]),*v.get('tags',[])]).casefold()

def relevance(v,q):
    hits=v['evidence']
    flags={e['kind'] for e in hits}
    direct={e['term'] for e in hits if e['kind']=='直接'}
    overlap=len(direct.intersection(tokens(q)))/max(1,len(tokens(q)))
    if v.get('review'):return 1,'Agent 引文复核'
    if q.casefold().lstrip('#') in direct:return .94,'完整选题'
    if overlap>=.67:return .85,'主要词命中'
    if '语义' in flags:return .76,'关联选题'
    if '直接' in flags:return .38+.36*overlap,'部分原词'
    if '拓展' in flags:return min(.68,.38+.1*len({e['term'] for e in hits if e['kind']=='拓展'})),'相关词'
    return 0,'仅站内推荐'

def assess(a,samples,q,focus,ref,words):
    a['identity']=identity(a,q,ref)
    focus_words=list(tokens(focus)) or ([focus.casefold()] if focus else [])
    for v in samples:
        text=body(v)
        matches=[w for w in words if w in text]
        focused=[w for w in focus_words if w in text]
        strength,why=relevance(v,q)
        v['signal']=round(100*strength)
        v['basis']=why
        v['similar']=matches
        v['direction']=focused
    samples.sort(key=lambda v:(v['signal'],len(v['similar'])+len(v['direction']),len(v.get('routes',{})),v['score']),reverse=True)
    good=[v for v in samples if v['signal']>=45]
    best=samples[:3]
    parts=[]
    def add(label,value,cap,note):
        parts.append(dict(label=label,value=min(cap,round(value)),cap=cap,note=note))
    custom=bool(words or focus_words)
    cap=50 if custom else 70
    add('选题相关',sum(v['signal'] for v in best)*cap/100/len(best),cap,'前 %d 条样本均值 · '%len(best)+'、'.join(v['basis'] for v in best))
    if custom:
        for label,field,pool in [('参考作品相似','similar',words),('我的方向','direction',focus_words)]:
            if not pool:continue
            cap=10 if words and focus_words else 20
            hits=list(dict.fromkeys(w for v in samples for w in v[field]))
            add(label,cap*len(hits)/min(4,len(pool)),cap,'重合词 · '+('、'.join(hits[:5]) or '暂无')+'（最多按 4 个词计算）')
    add('多条内容印证',min(len(good),3)*5,15,'有 %d 条作品获得至少 45%% 的内容匹配，最多计 3 条'%len(good))
    routes={k for v in good for k in v.get('routes',{})}
    add('不同检索词印证',5*min(2,max(0,len(routes)-1)),10,'相关作品来自 %d 种搜法，第一种不额外加分'%len(routes))
    rank=min((n for v in samples for n in v.get('routes',{}).values()),default=0)
    add('原站位置',5 if 1<=rank<=3 else 3 if 4<=rank<=10 else 1 if rank else 0,5,'最佳返回位置为第 %d 条'%rank if rank else '无原站位置信息')
    a['breakdown']=parts
    a['match']=a['priority']=sum(r['value'] for r in parts)
    a['supported']=len(good)
    a['anchorWords']=words
    a['samples']=samples

def order(a):
    return ({'指定账号':4,'参考同名':3,'原词同名':2,'昵称包含':1}.get(a.get('identity'),0),a.get('match') or 0,a.get('supported',0),a.get('top') or 0)
