"""Local visual regression capture. Use a test account and an isolated sample repository."""
import os, json
from pathlib import Path
from playwright.sync_api import sync_playwright

base = os.environ.get("ARCH_BASE", "http://127.0.0.1:3100")
repo = "/repos/" + os.environ["ARCH_TEST_REPO"]
folder = Path(os.environ["ARCH_SHOTS"])
folder.mkdir(exist_ok=True, parents=True)
tabs = "overview features architecture code graph erd discovery findings handoff".split()
errors = []
results = []

def record(page, name):
    page.wait_for_timeout(290)
    info=page.evaluate("""() => {
      const width=document.documentElement.clientWidth;
      const outside=[...document.querySelectorAll('main *')].filter(n=>{
        let b=n.getBoundingClientRect();
        return b.width>0 && (b.right>width+2 || b.left< -2) && n.closest('[hidden]')===null;
      }).map(n=>n.tagName+'.'+n.className).slice(0,5);
      return {width,scroll:document.body.scrollWidth,outside,theme:document.documentElement.className,
         heading:document.querySelector('main h1,main h2')?.textContent?.slice(0,80),
         active:document.querySelector('.jewel-sb-item[aria-current]')?.textContent,
         bg:getComputedStyle(document.body).backgroundColor, launcher:document.querySelectorAll('.chat-orb-trigger').length};
    }""")
    results.append(dict(page=name,**info))
    if info["scroll"]>info["width"]+2: print("overflow",name,info["outside"],flush=True)
    page.screenshot(path=str(folder/(name+".png")),animations="disabled")

with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get("ARCH_BROWSER") or None,headless=True,args=["--no-proxy-server"])
    for width in [390,768,1366,1920]:
        for theme in ["dark","light"]:
            prefix=f"{width}-{theme}-"
            ctx=browser.new_context(viewport={"width":width,"height":844 if width==390 else 970},locale="vi-VN",reduced_motion="reduce")
            ctx.add_init_script("localStorage.setItem('preferred_locale','vi');localStorage.setItem('theme','"+theme+"')")
            page=ctx.new_page()
            page.set_default_timeout(35000)
            page.on("pageerror",lambda err:errors.append([prefix,str(err)[:140]]))
            def visit(path,name):
                response=page.goto(base+path,wait_until="domcontentloaded")
                if not response.ok: errors.append([name,response.status])
                page.wait_for_selector("main",state="attached")
                page.wait_for_timeout(340)
                record(page,prefix+name)
            try:
                visit("/","home")
                page.locator(".chat-orb-trigger").click()
                record(page,prefix+"home-ask")
                page.keyboard.press("Escape")
                visit("/login","login")
                page.locator(".studio-switch button").click()
                record(page,prefix+"register")
                page.locator(".studio-switch button").click()
                page.locator(".login button.quiet").first.click()
                record(page,prefix+"forgot")
                ctx.add_cookies([dict(name="session_token",value=os.environ["ARCH_TEST_TOKEN"],url=base)])
                for path in ["library","profile","guide","about","support","docs"]:
                    visit("/"+path,path)
                page.goto(base+repo+"?tab=overview")
                page.locator(".study .stat-grid").first.wait_for(state="visible")
                for tab in tabs:
                    if tab!="overview":
                        page.locator(f'[data-tab="{tab}"]').click()
                        page.wait_for_timeout(420)
                        if tab=="code":
                            page.locator("#file-filter").fill(os.getenv("ARCH_FILE","AdminCatalogServlet.java"))
                            page.locator(".tree-folder button.file").first.click()
                            page.locator("pre.source-text").first.wait_for()
                            page.wait_for_timeout(250)
                    record(page,prefix+tab)
                page.locator(".chat-orb-trigger").click()
                record(page,prefix+"chat")
                page.locator('.chat-header-actions button').first.click()
                record(page,prefix+"chat-history")
                page.keyboard.press("Escape")
                page.locator('button[data-tab="report"]').first.evaluate("el=>el.click()")
                record(page,prefix+"report")
                page.locator("input[name=report-tpl]").last.check()
                page.locator(".modal-card .primary").last.click()
                page.locator(".modal-card iframe").first.wait_for()
                with page.expect_download() as dl:
                    page.locator(".modal-card button.primary").last.click()
                assert dl.value.path().read_bytes().startswith(b"%PDF")
                print(prefix,"pdf downloaded",flush=True)
            except Exception as e:
                errors.append([prefix,str(e)[:240]])
                print("check",prefix,str(e)[:170],flush=True)
            finally:
                ctx.close()
                (folder/"results.json").write_text(json.dumps(dict(errors=errors,results=results),ensure_ascii=False,indent=2),encoding="utf8")
    browser.close()
print("captures",len(results),"errors",len(errors),flush=True)
if errors or any(r["scroll"]>r["width"]+2 for r in results):
    raise SystemExit(1)
