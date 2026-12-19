from pathlib import Path
import os
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv("SCOPE_BROWSER"))
    for width in (390,1440):
        t=browser.new_page(viewport=dict(width=width,height=940))
        errors=[]
        t.on("pageerror",lambda e:errors.append(str(e)))
        t.goto(Path("evidence/index.html").resolve().as_uri())
        assert t.locator("tbody tr").count()==61
        assert t.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if width==1440:
            t.screenshot(path="reports/preview.png")
        t.locator("#domain").select_option("email")
        t.locator("#decision").select_option("REVIEW")
        assert t.locator("tbody tr").count()==3
        t.locator("#search").fill("target")
        assert t.locator("tbody tr").count()==1
        t.locator("summary").click()
        assert "members changed" in t.locator("tbody").inner_text()
        assert not errors,errors
        print(browser.version,width,"passed")
        t.close()
    browser.close()
