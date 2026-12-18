"""Selection via mouse and keyboard plus notes, ERD and dependency graph. Use isolated QA account."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
folder=Path(os.environ["ARCH_SHOTS"])
repo=os.environ["ARCH_TEST_REPO"]
base=os.environ.get("ARCH_BASE","http://127.0.0.1:3100")
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get("ARCH_BROWSER"),headless=True,args=["--no-proxy-server"])
    ctx=browser.new_context(viewport={"width":1366,"height":960},locale="vi-VN",reduced_motion="reduce")
    ctx.add_cookies([dict(name="session_token",value=os.environ["ARCH_TEST_TOKEN"],url=base)])
    ctx.add_init_script("localStorage.setItem('theme','dark');localStorage.setItem('preferred_locale','vi')")
    page=ctx.new_page()
    page.set_default_timeout(14000)
    page.on("pageerror",lambda exc:print("error",str(exc)[:120],flush=True))
    def shot(name):
        page.wait_for_timeout(350)
        page.screenshot(path=str(folder/(name+".png")),animations="disabled")
        print(name,page.evaluate("document.body.scrollWidth"),flush=True)
    def tab(t):
        page.locator('[data-tab="'+t+'"]').click()
    try:
        page.goto(base+"/repos/"+repo+"?tab=features")
        page.locator(".feature-row").filter(has_text="Kho học liệu").first.locator("[data-source]").click()
        code=page.locator("pre.source-text").first
        code.wait_for()
        page.wait_for_timeout(550)
        xy=code.locator('[data-line="21"]').evaluate("""el=>{
          const r=document.createRange();r.setStart(el.firstChild,14);r.setEnd(el.firstChild,47);
          const b=r.getBoundingClientRect();return [b.left,b.right,b.y+6]
        }""")
        a,b,y=xy
        page.mouse.move(a,y)
        page.mouse.down()
        page.mouse.move(b,y,steps=10)
        page.mouse.up()
        page.locator(".selection-tools").wait_for()
        selected=page.evaluate("getSelection().toString()")
        assert len(selected)>12
        shot("mouse")
        page.locator(".selection-tools button").nth(3).click()
        note=page.locator("dialog.note-dialog")
        assert note.locator("pre").text_content()==selected
        note.locator("textarea").fill("Ghi chú kiểm thử vùng chọn")
        note.locator(".primary-action").click()
        note.wait_for(state="hidden")
        tab("handoff")
        section=page.locator(".study section").filter(has_text="Ghi chú kiểm thử vùng chọn").first
        section.wait_for()
        assert section.locator("pre").text_content()==selected
        section.get_by_text("Sửa",exact=True).click()
        section=page.locator(".study section").filter(has=page.locator("textarea")).first
        section.locator("textarea").fill("Đã cập nhật ghi chú")
        section.get_by_text("Lưu",exact=True).click()
        page.get_by_text("Đã cập nhật ghi chú",exact=True).first.wait_for()
        with page.expect_download() as dl:
            page.locator(".study").get_by_text("Xuất Markdown").click()
        assert selected in dl.value.path().read_text(encoding="utf8")
        shot("note")
        page.locator(".study .ref").first.click()
        code.wait_for()
        page.wait_for_timeout(400)
        line=code.locator("[data-active=true]").first
        line.click(position={"x":132,"y":7})
        page.keyboard.down("Shift")
        for _ in range(8):
            page.keyboard.press("ArrowRight")
        page.keyboard.up("Shift")
        page.locator(".selection-tools").wait_for()
        selected=page.evaluate("getSelection().toString()")
        assert len(selected)==8
        shot("keyboard")
        page.locator(".selection-tools button").last.click()
        page.locator(".study pre").first.wait_for()
        assert page.locator(".study pre").first.text_content()==selected
        shot("range-impact")
        tab("graph")
        page.locator(".graph-scroll svg").wait_for()
        page.locator(".diagram-action").click()
        page.wait_for_function("!!document.fullscreenElement")
        page.locator('button[aria-label="Phóng to"]').click()
        shot("graph-full")
        page.evaluate("document.exitFullscreen()")
        tab("erd")
        page.locator("svg g[aria-label=users]").wait_for()
        page.locator(".diagram-action").click()
        page.wait_for_function("!!document.fullscreenElement")
        page.get_by_text("Căn vừa",exact=False).first.click()
        shot("erd-full")
        page.evaluate("document.exitFullscreen()")
        page.locator('input[placeholder*="tên bảng"]').fill("users")
        page.locator('svg g[aria-label=users] text').filter(has_text="username").first.click()
        code.wait_for()
        assert "username" in code.locator("[data-active=true]").first.text_content()
        shot("column")
    finally:
        shot("extra-last")
        browser.close()
