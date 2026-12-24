"""Isolated browser and deterministic Agent contract tests, only synthetic inputs."""
from verify_director import *
from playwright.sync_api import sync_playwright
import re
from unittest.mock import patch
responses=[]
def answer(conf,prompt,schema,online=False,image=None):
    assert '错误识别ABC' not in prompt
    if image:
        assert image.exists()
        payload=json.loads(prompt.split('\n')[-1])
        return dict(shots=[dict(id=s['id'],stage='示范',script='图形出现',screen='示例文字',logic='解释视觉变化',edit='先画轮廓',sound='',keep=[1,2,100]) for s in payload['shots']]),False
    return dict(overview='颜色对照',rhythm='第2秒切换',speech='解说风格',visual='对齐线索',production='先描图',sound='',stages=[dict(first=1,label='开场',action='展示颜色',purpose='建立联系'),dict(first=2,label='对照',action='变化',purpose='揭示规律')],keywords=[dict(term='颜色',why='用于对比',shot=2)],steps=[dict(step='构图',detail='主体居中')]),False

def test():
    with tempfile.TemporaryDirectory(dir=server.ROOT/'checks') as tmp,patch.object(director.agent,'structured',answer),patch.object(director.agent,'status',lambda conf:'ready'):
        server.DATA=root=Path(tmp)
        key,d=fixture(root)
        http=server.ThreadingHTTPServer(('127.0.0.1',server.PORT),server.Handler)
        threading.Thread(target=http.serve_forever,daemon=True).start()
        with sync_playwright() as pw:
            b=pw.chromium.launch(channel='chrome',headless=True)
            page=b.new_page(viewport={'width':1300,'height':900})
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.route('**/*',lambda r:r.continue_() if r.request.url.startswith('http://'+server.HOST+'/') else r.abort())
            page.set_default_timeout(9500)
            page.goto('http://'+server.HOST+'/')
            def select():
                page.click('#history');page.click('.card .cover')
                page.wait_for_selector('.deepShot')
                assert page.locator('.deepShot').count()==3
                assert page.locator('.stage').count()==2
                assert '错误识别ABC' not in page.locator('body').inner_text()
            def export(ext):
                with page.expect_download() as dl:
                    page.locator('#exportActions button').filter(has_text={'md':'Markdown','html':'图文报告','srt':'导出字幕'}[ext]).click()
                return dl.value.path().read_text('utf8')
            select()
            assert '口播' not in page.locator('body').inner_text()
            assert '导出字幕' not in page.locator('#exportActions').inner_text()
            assert not page.locator('#flipReview').count()
            for ext in ('md','html'):
                raw=export(ext)
                assert '口播' not in raw and '错误识别' not in raw and '本机规则' not in raw and '示例文字' in raw
                if ext=='html':assert raw.count('data:image/jpeg;base64,')==3
            page.locator('.stage').last.click()
            assert '00:02' in page.locator('#clock').inner_text()
            print('PASS auto Agent, silent tabs, image report, Markdown and chapter seek')
            d['cues'].append(dict(start=2,end=3,text='这是绿色的示范'))
            d['sound']['frames']=[dict(start=2,end=3,voice=.8,db=-12)]
            (root/key/'report.json').write_text(json.dumps(d),'utf8')
            director.interpret(root/key,dict(kind='codex'))
            select()
            page.get_by_role('button',name='口播原文',exact=True).click()
            assert '这是绿色的示范' in page.locator('#sheet').inner_text()
            assert '发' not in page.locator('#sheet').inner_text()
            assert '00:00:02,000 --> 00:00:03,000' in export('srt')
            assert '这是绿色的示范' in export('md')
            assert not errors,errors
            print('PASS Agent-approved cues only, time-aligned subtitle export')
            page.get_by_role('button',name='＋ 导入视频').click()
            page.set_input_files('#file',str(root/key/'video.mp4'))
            page.click('#start')
            page.wait_for_selector('.deepShot',timeout=22000)
            files=list(root.glob('*/report.json'))
            assert len(files)==2,files
            imported=next(p for p in files if p.parent.name!=key)
            new=json.loads(imported.read_text('utf8'))
            assert new['version']==3 and all('ocr' not in x and 'logic' not in x for x in new['spans'])
            assert '口播' not in page.locator('body').inner_text()
            assert not errors,errors
            print('PASS new import, watcher, measurement-only preparation and automatic deep report')
            b.close()
        http.shutdown()
if __name__=='__main__':test()
