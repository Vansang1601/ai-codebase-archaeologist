"""Browser regression against a real indexed archive and local inference."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

folder=Path(os.environ["ARCH_SHOTS"])
repo=os.environ["ARCH_TEST_REPO"]
base=os.environ.get("ARCH_BASE","http://127.0.0.1:3100")
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get("ARCH_BROWSER"),headless=True,args=["--no-proxy-server"])
    ctx=browser.new_context(viewport={"width":1366,"height":900},locale="vi-VN",reduced_motion="reduce")
    ctx.add_cookies([dict(name="session_token",value=os.environ["ARCH_TEST_TOKEN"],url=base)])
    ctx.add_init_script("localStorage.setItem('theme','light');localStorage.setItem('preferred_locale','vi')")
    page=ctx.new_page()
    page.set_default_timeout(13000)
    page.on("pageerror",lambda e:print("page error",str(e)[:150],flush=True))
    page.on("response",lambda r:print(r.url.split("?")[0],r.status,flush=True) if r.status>=400 else None)
    sent=[]
    page.on("request",lambda r:sent.append(r.post_data_json) if r.url.endswith("/api/chat") else None)
    def shot(name):
        page.wait_for_timeout(350)
        page.screenshot(path=str(folder/(name+".png")),animations="disabled")
        print(name,page.evaluate("document.body.scrollWidth"),flush=True)
    def tab(t):
        page.locator('[data-tab="'+t+'"]').click()
    try:
        if os.environ.get("ARCH_UPLOAD"):
            page.goto(base+"/")
            page.wait_for_timeout(700)
            page.locator("#upload").set_input_files(os.environ["ARCH_UPLOAD"])
            page.locator('form[data-source="zip"] button').first.click()
            page.wait_for_url("**/repos/**",timeout=120000)
            repo=page.url.split("/repos/")[1].split("?")[0]
            print("indexed",repo,flush=True)
            page.locator(".feature-row").first.wait_for(timeout=180000)
        else:
            page.goto(base+"/repos/"+repo+"?tab=overview")
        page.locator(".feature-row").first.wait_for()
        shot("overview")
        tab("features")
        page.locator(".feature-row").filter(has_text=os.environ.get("ARCH_FEATURE","Kho học liệu")).first.locator("[data-detail]").click()
        shot("detail")
        page.locator("[data-source]").first.click()
        code=page.locator("pre.source-text").first
        code.wait_for()
        shot("reader")
        left=code.locator("[data-active=true]").first
        chosen=left.evaluate("""el=>{
          const r=document.createRange(),s=window.getSelection();
          r.setStart(el.firstChild,3);r.setEnd(el.nextElementSibling.firstChild,Math.min(86,el.nextElementSibling.firstChild.length-1));
          s.removeAllRanges();s.addRange(r);return r.toString()
        }""")
        page.locator(".selection-tools").wait_for()
        shot("tools")
        assert not sent
        page.locator(".selection-tools button").first.click()
        page.locator(".chat-attachment pre").wait_for()
        shot("attachment")
        assert page.locator(".chat-attachment pre").text_content()==chosen
        assert page.evaluate("document.activeElement.tagName")== "TEXTAREA"
        assert not sent
        field=page.locator(".chat-composer textarea")
        assert field.input_value()==""
        previous=page.locator(".answer-origin").count()
        field.fill("Đoạn mã này làm gì? Dẫn chứng từ đoạn mã.")
        field.press("Shift+Enter")
        assert not sent
        field.press("Enter")
        page.wait_for_timeout(700)
        assert sent[-1]["project_id"]==repo and sent[-1]["selection"]["selected_text"]==chosen
        print("verified payload",sent[-1]["selection"]["line_start"],sent[-1]["selection"]["line_end"],flush=True)
        page.wait_for_function("n=>document.querySelectorAll('.answer-origin').length>n",arg=previous,timeout=210000)
        page.wait_for_timeout(300)
        shot("answer")
        print(page.locator(".answer-origin").last.inner_text(),flush=True)
        cite=page.locator(".chat-cite-row").last.locator("button").first
        cite.click()
        page.locator("pre.source-text [data-active=true]").first.wait_for()
        shot("cited")
        tab("discovery")
        page.locator(".study h1").wait_for()
        shot("impact")
        tab("report")
        page.locator(".modal-card .primary").last.click()
        page.locator(".modal-card iframe").wait_for(timeout=30000)
        shot("preview")
        with page.expect_download() as download:
            page.locator(".modal-card button.primary").last.click()
        pdf=download.value.path().read_bytes()
        assert pdf.startswith(b"%PDF")
        (folder/"workflow.pdf").write_bytes(pdf)
        print("downloaded",len(pdf),flush=True)
    finally:
        shot("last")
        browser.close()
