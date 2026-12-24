"""Per-platform interactive sessions. Only read visible result cards after user confirmation."""
import time, threading, contextlib
from concurrent.futures import ThreadPoolExecutor,TimeoutError
from urllib.parse import urlsplit,quote
from engine import ROOT
import companion,rda

HOME={'xhs':'https://www.xiaohongshu.com/explore','dy':'https://www.douyin.com/'}
source=(ROOT/'browser-connector'/'worker.js').read_text(encoding='utf8')
CARD_JS='('+source[source.index('function cardsFromPage('):source.index('async function readSearch')].strip()+')'

def url_for(p,q):
    query=quote(q[:100],safe='')
    if p=='dy':return 'https://www.douyin.com/search/'+query+'?type=video'
    return 'https://www.xiaohongshu.com/search_result?keyword='+query

def origin_ok(p,url):
    try:
        u=urlsplit(url)
        return u.scheme=='https' and u.netloc==urlsplit(HOME[p]).netloc
    except ValueError:return False

def read_result(p,page,q):
    page.goto(url_for(p,q),wait_until='commit',timeout=13000)
    best={};refs={};scrolls=0;alternate=False
    seen_at=0
    for attempt in range(24):
        page.wait_for_timeout(650)
        if not origin_ok(p,page.url):
            return [],{},'页面已跳转，请在原站窗口完成验证。'
        try:out=page.evaluate(CARD_JS,p)
        except Exception:continue
        if out['status']=='login':
            return [],{},'平台仍要求登录或验证，请在原站窗口完成后重试。'
        if not origin_ok(p,page.url):break
        rows,links=companion.read_cards(p,out)
        refs.update(links)
        before=len(best)
        for a,v in rows:best[v['id']]=(a,v)
        if len(best)>before:seen_at=time.monotonic()
        if len(best)>=48 or (best and time.monotonic()-seen_at>3):break
        if attempt==10 and not best and p=='dy' and not alternate:
            alternate=True
            page.goto(url_for(p,q).split('?')[0],wait_until='commit',timeout=13000)
        if best and scrolls<9:
            rda.scroll(page,p);scrolls+=1
    rows=list(best.values())[:48]
    for a,v in rows:a['origin']='原站搜索页'
    return rows,refs,'' if rows else '没有读到能确认作者的作品。请检查原站窗口或更换验证词。'

class Session:
    def __init__(self,p):
        self.p=p
        self.executor=ThreadPoolExecutor(1,thread_name_prefix='studio-'+p)
        self.lock=threading.Lock()
        self.pw=self.browser=self.ctx=self.login=self.result=None
        self.state=dict(status='off',count=0,message='未连接')
        self.cache=None
        self.ready=False
    def set_state(self,status,message,count=0):
        with self.lock:self.state=dict(status=status,count=count,message=message)
    def dispatch(self,op,q=''):
        with self.lock:
            current=self.state['status']
            if op=='status':return self.state.copy()
            if op not in ('open','check','close'):raise ValueError('未知连接操作。')
            if current in ('opening','checking','closing','searching') and op!='close':return self.state.copy()
            if op=='check' and current in ('off','error'):raise ValueError('请先打开对应原站。')
            if op=='check' and not q.strip():raise ValueError('请输入用于检查原站的关键词。')
            phase={'open':'opening','check':'checking','close':'closing'}[op]
            self.state=dict(status=phase,message={'open':'正在打开原站…','check':'正在核对搜索卡片…','close':'正在断开…'}[op],count=0)
            if op in ('check','close'):self.ready=False
            self.executor.submit(self.perform,op,q.strip()[:100])
            return self.state.copy()
    def stop(self):
        self.cache=None;self.ready=False
        if self.browser:
            with contextlib.suppress(Exception):self.browser.close()
        if self.pw:
            with contextlib.suppress(Exception):self.pw.stop()
        self.pw=self.browser=self.ctx=self.login=self.result=None
        self.set_state('off','未连接')
    def closed(self,instance):
        if instance is self.browser:
            self.ready=False;self.cache=None
            self.set_state('off','窗口已关闭')
    def pump(self):
        if self.browser is None:return
        try:
            pages=self.ctx.pages
            if pages:pages[0].wait_for_timeout(5)
            if not self.browser.is_connected() or not self.ctx.pages:self.stop()
        except Exception:
            if not self.browser or not self.browser.is_connected():self.stop()
    def perform(self,op,q):
        if op=='close':return self.stop()
        try:
            self.pump()
            if op=='open':
                if not self.browser:
                    from playwright.sync_api import sync_playwright
                    self.pw=sync_playwright().start()
                    self.browser=self.pw.chromium.launch(channel='chrome',headless=False,args=['--mute-audio'])
                    self.browser.on('disconnected',self.closed)
                    self.ctx=self.browser.new_context(locale='zh-CN',accept_downloads=False,no_viewport=True)
                if not self.login or self.login.is_closed() or not origin_ok(self.p,self.login.url):
                    self.login=self.ctx.new_page()
                    self.login.goto(HOME[self.p],wait_until='commit',timeout=18000)
                self.login.bring_to_front()
                self.set_state('ready' if self.ready else 'waiting','已启用站内检索' if self.ready else '在原站完成登录，再回来验证。')
                return
            if not self.browser:raise ValueError('原站窗口已关闭，请重新打开。')
            if op=='check':self.check(q,initial=True)
        except Exception:
            if op=='open' or not self.browser:
                self.stop()
                self.set_state('error','原站窗口未能打开，请检查 Chrome 或网络后重试。')
            else:self.set_state('waiting','未能读取搜索页，请检查原站窗口后重试。')
    def check(self,q,initial=False):
        import copy
        if not self.result or self.result.is_closed() or not origin_ok(self.p,self.result.url):
            self.result=self.ctx.new_page()
        rows,refs,msg=read_result(self.p,self.result,q)
        self.cache=None
        if rows:
            self.ready=True
            self.cache=(q,time.monotonic(),copy.deepcopy((rows,refs,msg)))
            self.set_state('ready','站内检索可用 · 读取到 %d 条作品'%len(rows),len(rows))
        else:
            self.ready=not initial and msg.startswith('没有读到')
            self.set_state('ready' if self.ready else 'waiting',msg)
        return rows,refs,msg
    def download(self,uid,vid,path,report):
        import site_media,importlib
        def worker():
            self.pump()
            if not self.ready:raise site_media.MediaError('请先登录原站并验证，再重试下载。')
            # Downloads are serialized by the server queue. Refresh this adapter
            # between jobs so selector updates do not require discarding login.
            importlib.reload(site_media)
            return site_media.download(self,uid,vid,path,report)
        # The worker alone owns the browser and job file. Do not detach a running download.
        return self.executor.submit(worker).result()
    def profile(self,uid):
        def worker():
            self.pump()
            if not self.ready:raise ValueError('请重新连接原站。')
            page=self.ctx.new_page()
            try:return rda.read_profile(self.p,page,uid)
            finally:
                with contextlib.suppress(Exception):page.close()
        task=self.executor.submit(worker)
        try:return task.result(timeout=52)
        except TimeoutError:
            task.cancel()
            raise ValueError('原站读取超时，请稍后刷新主页。')
    def search(self,q):
        def worker():
            import copy
            self.pump()
            if not self.ready:return [],{},'请先在工作台验证原站。'
            if self.cache and self.cache[0]==q and time.monotonic()-self.cache[1]<90:
                return copy.deepcopy(self.cache[2])
            self.set_state('searching','正在检索站内作品…')
            try:return self.check(q)
            except Exception:
                self.ready=False
                self.set_state('waiting','请在原站检查登录或网络后重试。')
                return [],{},'站内搜索暂不可用，请检查原站窗口。'
        try:return self.executor.submit(worker).result(timeout=42)
        except TimeoutError:return [],{},'站内检索仍在进行，请稍后再试。'

sessions={p:Session(p) for p in HOME}
def status():
    for s in sessions.values():
        if s.state['status'] in ('waiting','ready'):
            with contextlib.suppress(TimeoutError):s.executor.submit(s.pump).result(timeout=.25)
    return {p:s.dispatch('status') for p,s in sessions.items()}
def request(data):
    p=data.get('platform')
    if p not in HOME:raise ValueError('原站只支持抖音和小红书。')
    return sessions[p].dispatch(data.get('op'),str(data.get('q','')))
def active(p):return p in sessions and sessions[p].ready
def search(p,q):return sessions[p].search(q)
