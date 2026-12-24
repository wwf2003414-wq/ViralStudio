"""Generated fixture media and isolated browser routes. No previous user files."""
import tempfile,sys,os,re,threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.argv.append('--test')
os.environ['STUDIO_PORT']='18788'
import server,site_session,site_media as media,content_agent as agent,explore,public_web as web
from engine import run,ROOT
from playwright.sync_api import sync_playwright

def rank_test():
    rows=[]
    for i,name in enumerate(['另一作者','交易员库','换个名字','只有热度']):
        for j in range(3 if i==2 else 1):
            title=['交易复盘','盈亏日记','交易复盘 如何做好仓位管理','带货直播'][i]
            v=web.row('BV%010d'%(i*3+j),title)
            explore.record_route(v,'交易复盘',1 if i!=1 else 40)
            rows.append((dict(platform='bili',uid=str(100+i),name=name),v))
    result=agent.group(rows,'交易复盘','',['盈亏'],server.score,benchmark=dict(name='交易员库'))
    assert [a['name'] for a in result]==['交易员库','换个名字','另一作者','只有热度']
    assert result[-1]['match']<=5
    assert all(sum(x['value'] for x in a['breakdown'])==a['match'] and sum(x['cap'] for x in a['breakdown'])==100 for a in result)
    assert result[0]['identity']=='参考同名' and result[0]['match']<result[1]['match']
    print('PASS identity, weighted sum, repeated support, rank-only weak result')
    return result

class API:
    def __init__(self,b):self.b=b;self.calls=0
    def get(self,url,headers,**kw):
        assert media.allowed(self.p,url)
        self.calls+=1
        start,end=map(int,re.findall(r'\d+',headers['Range']))
        end=min(len(self.b)-1,end)
        return SimpleNamespace(status=206,headers={'content-type':'video/mp4','content-range':f'bytes {start}-{end}/{len(self.b)}'},body=lambda:self.b[start:end+1],dispose=lambda:None)

def test(b,folder):
    clip=folder/'generated.mp4'
    run(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=240x180:d=1','-f','lavfi','-i','sine=frequency=400:duration=1','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',clip])
    video=clip.read_bytes()
    media.BLOCK=1024
    for p in ['dy','xhs']:
        dy=p=='dy'
        uid='MSabcdefghijklmnop' if dy else '1'*24
        vid='7134567890123456777' if dy else '2'*24
        page=b.new_page()
        api=API(video);api.p=p
        link='https://example.'+('douyinvod.com' if dy else 'xhscdn.com')+'/demo.mp4'
        owner='/user/'+uid if dy else '/user/profile/'+uid
        html='<div class="author" data-e2e="user-info"><a href="'+owner+'">测试</a></div><video width="240" height="180" muted autoplay src="'+link+'"></video>'
        html+='<div class="comments-container"><div class="author"><a href="/user/profile/'+'6'*24+'">测试评论者</a></div></div>'
        def intercept(r):
            u=r.request.url
            if u==link:r.fulfill(body=video,content_type='video/mp4')
            elif u.endswith(owner):r.fulfill(body=f'<section class="note-item"><a href="/explore/{vid}?demo=1">作品</a></section>',content_type='text/html')
            else:r.fulfill(body=html,content_type='text/html')
        page.route('**/*',intercept)
        class Wrapper:
            request=api
            def __getattr__(self,attr):return getattr(page,attr)
            def close(self):pass
        session=SimpleNamespace(p=p,ctx=SimpleNamespace(new_page=Wrapper))
        media.download(session,uid,vid,folder,lambda *args:None)
        assert api.calls>1 and (folder/'input.bin').read_bytes()==video
        count=api.calls
        html=html.replace(uid,'3'*24)
        try:media.download(session,uid,vid,folder,lambda *args:None)
        except media.MediaError as e:assert '不一致' in str(e),e
        else:raise AssertionError('wrong owner')
        assert count==api.calls
        assert not media.allowed(p,'https://evil.invalid/demo.mp4')
        page.close()
        print('PASS',p,'selected media, range transfer, audio+video, reject other owner')

def ui(b,result):
    http=server.ThreadingHTTPServer(('127.0.0.1',server.PORT),server.Handler)
    threading.Thread(target=http.serve_forever,daemon=True).start()
    agent.check=lambda *args:('codex','')
    agent.research=lambda data,*args:dict(q='交易复盘',accounts=result,stats={},terms=[],leads=[],warnings=[],queries=[],benchmark=data.get('benchmark'))
    page=b.new_page(viewport={'width':1140,'height':840})
    page.set_default_timeout(6500)
    page.route('**/*',lambda r:r.continue_() if r.request.url.startswith('http://'+server.HOST+'/') else r.abort())
    page.goto('http://'+server.HOST+'/')
    page.fill('#bench','交易员库')
    page.fill('#q','交易复盘')
    page.click('#form .primary')
    page.get_by_text('全部候选 4 位').click()
    page.locator('.basisRow button').first.click()
    assert '参考作品相似' in page.locator('dialog').inner_text()
    page.locator('dialog .close').click()
    key='9'*32
    server.jobs[key]={'error':'模拟失败'}
    server.batch_jobs[key]=dict(platform='xhs',author='测试',uid='a'*24,id=key,title='本次测试样本',vid='b'*24,provider='public')
    site_session.sessions['xhs'].set_state('ready','ready')
    page.reload()
    page.click('#queue')
    page.get_by_text('用已连接原站重试 1 条').wait_for()
    with tempfile.TemporaryDirectory(dir=ROOT/'checks') as d,patch.object(server,'DATA',Path(d)),patch.object(server.pool,'submit') as submit:
        page.get_by_text('用已连接原站重试 1 条').click()
        page.locator('progress').wait_for()
        assert list(server.batch_jobs)==[key] and submit.call_count==1
    print('PASS ranking UI and same ID retry')
    page.close();http.shutdown()

if __name__=='__main__':
    result=rank_test()
    with tempfile.TemporaryDirectory(dir=ROOT/'checks') as directory,sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome',headless=True)
        test(b,Path(directory))
        ui(b,result)
        b.close()
