"""Read-only probe for the current topic. Print counts only."""
import site_session as site
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome',headless=True)
    page=b.new_page(locale='zh-CN')
    page.goto(site.url_for('dy','vibe知识大赏成语'),wait_until='domcontentloaded',timeout=16000)
    page.wait_for_timeout(4200)
    print(page.title()[:36],page.evaluate("""()=>({text:document.body.innerText.slice(0,170),users:document.querySelectorAll('a[href*="/user/"]').length,works:document.querySelectorAll('a[href*="/video/"]').length,cards:document.querySelectorAll('[data-e2e*=search-card]').length})"""))
    b.close()
