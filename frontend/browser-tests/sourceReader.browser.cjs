// Usage: node browser-tests/sourceReader.browser.cjs <disposable Edge CDP port>
const fs=require('fs'), path=require('path'), ts=require('typescript'), assert=require('node:assert/strict');
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE || 'playwright');
const read=f=>fs.readFileSync(path.join(__dirname,'..',f),'utf8');
async function run(){
  const browser=await chromium.connectOverCDP('http://127.0.0.1:'+Number(process.argv[2]));
  const p=await browser.newPage();
  p.setDefaultTimeout(2500);
  p.on('pageerror',console.error);
  try {
    await p.setContent('<div id="root"></div>');
    await p.addStyleTag({content:read('app/styles/interface.css')+':root{--mono:monospace}.reader pre.source-text{height:260px;overflow:auto}'});
    const sources={};
    for(const key of ['react','react/jsx-runtime','scheduler','react-dom','react-dom/client']){
      sources[key]=read('node_modules/'+key.split('/')[0]+'/cjs/'+key.replace('/','-')+'.production.js');
    }
    sources.reader=ts.transpileModule(read('app/components/SourceReader.tsx'),{compilerOptions:{
      target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX}}).outputText;
    await p.evaluate(s=>{
      const cache={'../../lib/api':{}};
      function load(key){
        if(cache[key])return cache[key];
        const mod={exports:{}};
        Function('require','module','exports',s[key])(load,mod,mod.exports);
        return cache[key]=mod.exports;
      }
      window.sent=[];
      addEventListener('archaeologist:ask',e=>sent.push(e.detail.selected));
      const content=Array.from({length:300},(_,i)=>'const n = '+i+';').join('\n');
      load('react-dom/client').createRoot(document.querySelector('#root')).render(
        load('react').createElement(load('reader').default,{location:{},repoId:'demo',
          file:{content,path:'demo.ts',commit_sha:'a'.repeat(40)}}));
    },sources);
    const tools=p.locator('.selection-tools'), reader=p.locator('.source-text');
    const point=n=>p.locator('[data-line="'+n+'"]').evaluate(el=>{
      const r=document.createRange();
      r.setStart(el.firstChild,2);r.setEnd(el.firstChild,3);
      const b=r.getBoundingClientRect();
      return [b.left+1,b.top+6];
    });
    async function scroll(y){
      await reader.evaluate((el,y)=>{el.scrollTop=y},y);
      await p.waitForTimeout(100);
    }
    await p.mouse.move(...await point(4));
    await p.mouse.down();
    await p.mouse.move(...await point(6),{steps:5});
    await p.mouse.up();
    await tools.waitFor();
    await scroll(40);
    assert(await tools.isVisible());
    await scroll(700);
    assert(!await tools.isVisible());
    await scroll(0);
    await tools.getByText('Hỏi Archie').click();
    const a=await p.evaluate(()=>sent[0]);
    assert.deepEqual([a.line_start,a.line_end,a.selected_text,a.commit_sha],[4,6,'nst n = 3;\nconst n = 4;\nco','a'.repeat(40)]);
    await scroll(25);
    assert(!await tools.isVisible());
    await p.mouse.click(...await point(5));
    await p.keyboard.press('Home');
    await p.keyboard.press('Shift+End');
    await tools.waitFor();
    await p.keyboard.press('Alt+Enter');
    assert.equal(await p.evaluate(()=>sent[1].selected_text),'const n = 4;');
    await p.keyboard.press('ArrowRight');
    await p.waitForTimeout(100);
    await p.keyboard.press('Alt+Enter');
    assert.equal(await p.evaluate(()=>sent.length),2);
    console.log('PASS mouse, scroll, SHA, keyboard and collapsed selection');
  } finally {await p.close();await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1});
