"""Use this upgrade's search metadata, local fixtures only. Does not query old videos."""
import sys,os,json,threading
from unittest.mock import patch
os.environ['STUDIO_PORT']='18774'
sys.argv.append('--test')
import server,content_agent as a,explore,companion
from playwright.sync_api import sync_playwright

def test():
    with patch.object(explore,'public_refs',return_value={}),patch.object(explore,'index_refs',return_value=({},'360 搜索要求验证码')),patch.object(explore.src,'hub_works',side_effect=AssertionError('paid service')):
        calls=[]
        def find(q,f,order,p,page=1):
            calls.append((p,q,page))
            i=len(calls)
            return {'items':[dict(id='BV%010d'%i,uid=str(i),title='美股财报解读',tags=[],author='作者'+str(i),views=112,fav=1)]}
        def ai(conf,p,*args):
            return dict(intent='分析财报',related=['纳斯达克'],queries=['上市公司财报','投资者业绩','自由现金流','美股分析'],works=[]),True
        with patch.object(explore,'plan',ai):
            query=dict(q='美股',platform='bili',agent=dict(kind='codex'))
            r=explore.research(query,find,server.score,lambda *a:None)
            assert len(r['accounts'])>=5
            a.RUNS['local']=dict(done=True,result=r)
            more=explore.research(dict(query,previous='local'),find,server.score,lambda *a:None)
            assert more['page']==2 and len(more['accounts'])>len(r['accounts'])
    rows,_=companion.read_cards('xhs',dict(cards=[dict(work='https://www.xiaohongshu.com/explore/'+'d'*24,profile='https://www.xiaohongshu.com/user/profile/'+'e'*24,title='每日复盘',author='测试'),dict(work='https://invalid.invalid/explore/'+'d'*24,title='模拟')]))
    assert len(rows)==1 and rows[0][1]['formatUnknown']
    assert not companion.online()
    print('OK local: expansion, paging, public-only mode, validated browser card')
def ui():
    example=json.loads((server.ROOT/'checks'/'discovery-results.json').read_text('utf8'))
    def replay(data,find,score,update):
        return {**example,'page':2 if data.get('previous') else 1}
    a.research=replay
    http=server.ThreadingHTTPServer(('127.0.0.1',server.PORT),server.Handler)
    threading.Thread(target=http.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True)
        p=browser.new_page(viewport={'width':1320,'height':930})
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.route('**/*',lambda r:r.continue_() if r.request.url.startswith('http://'+server.HOST+'/') else r.abort())
        p.set_default_timeout(6500)
        p.goto('http://'+server.HOST+'/')
        p.get_by_text('数据源设置',exact=True).click()
        p.wait_for_selector('#bridgeState')
        assert not p.is_checked('#optPaid') and not p.is_checked('#browserSearch')
        p.click('dialog .close')
        p.fill('#q','美股');p.fill('#focus','财报解读');p.click('#form button')
        p.wait_for_selector('.account')
        p.screenshot(path='checks/discovery-panel.png')
        assert p.locator('.account').count()==len(example['accounts'])
        p.locator('.groupFilters button').filter(has_text='小红书').click()
        print('XHS cards',p.locator('.account').count())
        p.locator('.account').first.click()
        assert p.locator('.studyItem').count()>0
        assert p.locator('#submitJobs').count()==0
        p.get_by_text('← 返回搜索结果').click()
        p.locator('.groupFilters button').filter(has_text='抖音').click()
        print('dy cards',p.locator('.account').count())
        p.get_by_text('＋ 继续深挖').click()
        p.get_by_text('第 2 轮',exact=False).first.wait_for()
        assert not errors,errors
        print('PASS')
        browser.close()
    http.shutdown()
if __name__=='__main__':test();ui()
