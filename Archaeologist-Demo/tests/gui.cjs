// npm playwright + Chromium. Run from Archaeologist-Demo.
const {chromium}=require('playwright'),path=require('path'),assert=require('assert/strict'),fs=require('fs');
(async()=>{
const b=await chromium.launch({...process.env.BROWSER_BIN?{executablePath:path.resolve(process.env.BROWSER_BIN)}:{},args:['--disable-gpu']})
const p=await b.newPage({viewport:{width:1330,height:890}});let errors=[];p.on('pageerror',e=>{console.error(e);errors.push(e.message)});p.setDefaultTimeout(4000)
const click=s=>p.locator(s).first().click(),get=s=>p.evaluate(s),act=k=>click('[data-act='+k+']');
try{
 await p.goto(process.env.ARCH_URL||'file://'+path.resolve('Archaeologist-Bao-cao.html'));await get('document.fonts.ready');
 const inputs=fs.readFileSync('training/ktra.txt','utf8').trim().split(/\r?\n/).map(a=>a.split('|'));
 const match=await p.evaluate(rows=>rows.filter(([tag,s])=>predict(s).id===tag).length,inputs)
 assert.equal(match,await get('trained.eval.right'));console.log('JS model',match,inputs.length);
 await act('details');await act('dismiss');await click('#choose');await click('[data-do=store]');await p.waitForFunction(()=>mode==='store');
 console.log(await get('state.routes.map(r=>[r.method,r.url,r.tag.id,r.callers.length,r.linked.map(d=>d.name)])'))
 if(process.env.SHOTS)await p.screenshot({path:'../.studio/store.png'})
 assert.equal(await get('state.recognized'),3);
 assert.equal(await get('project.uiTotal'),6);
 await click('.feature:has-text("Đơn hàng")');
 if(process.env.SHOTS)await p.screenshot({path:'../.studio/place.png'})
 assert.equal(await get('current().method'),'POST')
 await act('graph');assert((await p.innerText('#app')).includes('index.html'))
 await click('.mapcenter [data-act=ref]');assert.equal(await get('selected.path'),'static/index.html')
 await click('.codetools [data-act=impact]');assert.equal(await get('affected(scopeRef).length'),1)
 await click('#app .topic');await click('.spotlight [data-act=ref]');await click('.codetools [data-act=ask]');
 await p.fill('#question','Giỏ trống xử lý thế nào?');await p.press('#question','Enter');await p.waitForFunction(()=>!replyWaiting)
 console.log(await p.innerText('#conversation'))
 if(process.env.MOCK){
   assert((await p.innerText('#conversation')).includes('Test reply'))
   await act('dismiss');await click('nav [data-value=overview]');await act('model');await act('summarize');await act('apply')
   assert(await get("project.overview.includes('Test reply')"));await act('restoreDesc');
 }else{
   assert((await p.innerText('#conversation')).includes('400'));await act('dismiss')
 }
 for(let sample of ['Bai-hoc-Java','Goc-sach','Lop-hoc']){
   await p.setInputFiles('#file',path.resolve('mau/'+sample+'.zip'))
   await p.waitForFunction(n=>mode==='zip'&&(project.name===n||(n==='Bai-hoc-Java'&&project.name==='src')),sample)
   if(sample==='Bai-hoc-Java'){assert.equal(await get('current().method'),'GET');assert((await get('current().view')).includes('lesson.jsp'));assert.equal(await get('current().tag.id'),'lessons')}
   if(sample==='Goc-sach')assert.equal(await get('project.uiTotal'),6)
   if(sample==='Lop-hoc')assert(await get('state.curated'))
   for(let width of [320,390,768,1366]){
     await p.setViewportSize({width,height:880})
     for(let key of ['overview','features','code','graph','impact','quality','notes']){
       await p.evaluate(k=>change(k),key);assert(await get('document.documentElement.scrollWidth<=innerWidth+1'),key+' overflow '+width)
     }
   }
 }
 assert.equal(errors.length,0)
 console.log('GUI PASS')
}finally{await b.close()}
})()
