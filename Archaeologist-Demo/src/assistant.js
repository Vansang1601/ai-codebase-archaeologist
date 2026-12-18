const llm={ready:false,name:'',label:'Archie cục bộ',busy:false};
const served=location.protocol==='http:'&&location.hostname==='127.0.0.1';
let activeAsk=0,replyWaiting=false;
function keyFor(r){return r.path+':'+r.lo+':'+r.hi}
function evidence(q,sel,summary=false){
 const out=[],added=new Set();
 function addRef(r){
   if(!r||!lines(r.path).length||added.has(keyFor(r)))return;
   added.add(keyFor(r));out.push(focusRef(r))
 }
 addRef(sel);
 let tokens=tokenize(q).filter(x=>!x.includes('_')&&!['cua','voi','nhu','the','nao','cho','toi','trong','duoc','gi','tai','sao','nay','doan','khi','hay','nhung','khoa','chuc','nang','cac','dong','ma'].includes(x));
 const score=t=>tokens.reduce((n,k)=>n+(clean(t).includes(k)?Math.min(8,k.length):0),0);
 let want=predict(q).id;
 const mapped=sel?affected(sel):[];
 let routes=state.routes.map(r=>({r,score:score(r.title+' '+r.url+' '+useCase(r).title)+(mapped.includes(r)?180:0)+(want!=='?'&&r.tag?.id===want?50:0)})).sort((a,b)=>b.score-a.score);
 const primary=routes.filter(x=>summary||x.score>0).slice(0,5);
 if(summary){
    let readme=project.source.find(f=>/(^|\/)readme.md$/i.test(f));
    if(readme)addRef(mkRef(readme,1,Math.min(6,lines(readme).length)));
    let seen=new Set();
    for(let g of state.groups){if(out.length>=6)break;let r=g.items.find(x=>x.callers?.length||x.view)||g.items[0];if(r){addRef(r.refs[0]);seen.add(r.url)}}
    for(let t of project.pages||[])if(out.length<5)addRef(mkRef(t.path,t.line||1));
 }else{
   if(primary.length) addRef(primary[0].r.refs[0]);
   if(tokens.length){
     let best=[];
     for(let path of project.source){
       let top=0,loc=0;
       for(let [j,l] of lines(path).entries()){let n=score(l.slice(0,1200));if(n>top){top=n;loc=j}}
       if(top)best.push({top,r:mkRef(path,Math.max(1,loc),Math.min(lines(path).length,loc+2))});
     }
     best.sort((a,b)=>b.top-a.top).slice(0,2).forEach(x=>addRef(x.r));
   }
   if(primary.length)primary[0].r.refs.slice(1).forEach(addRef);
   primary.slice(1).forEach(o=>addRef(o.r.refs[0]));
 }
 return out.slice(0,7)
}
function localAnswer(q,ref){
 const result=lookup(q,ref);
 if(project.demo)return result;
 if(state.curated&&result.refs.length&&!result.message.includes('chưa thể'))return result;
 const check=clean(q),refs=evidence(q,ref,/tong quan|muc dich|du an nay/.test(check));
 if(/tong quan|muc dich|du an nay/.test(check)&&!ref)return {q,ref,message:project.overview,refs:refs.slice(0,4)};
 if(/ngon ngu|cong nghe|frontend|backend|framework/.test(check)&&!ref){
   const rows=project.tech.filter(t=>t.group<3&&t.key!=='Bảng'&&(!/frontend/.test(check)||t.group===0)&&(!/backend/.test(check)||t.group===1));
   return {q,ref,message:rows.map(t=>GROUPS[t.group]+' · '+t.key+' — '+t.value).join('\n')||'Chưa đủ căn cứ.',refs:rows.slice(0,6).map(t=>mkRef(t.items[0].path,t.items[0].line||1))}
 }
 if(/tac dong|anh huong|kiem thu/.test(check)&&ref)return result;
 if(!refs.length)return {q,ref,refs:[],message:'Chưa tìm được đoạn mã phù hợp. Thử tên hàm, bảng hoặc đường dẫn.'};
 const hits=affected(refs[0]);
 let describe=hits.length===1?hits[0]:null;
 const raw=refs[0].text||'';
 const parts=[];
 if(describe)parts.push(describe.method+' '+describe.url+' · '+describe.description);
 else if(hits.length>1)parts.push(hits.length+' tuyến có liên kết tại đây, gồm '+hits.slice(0,3).map(a=>a.url).join(', ')+'.');
 let tables=[...new Set([...raw.matchAll(/\b(?:FROM|JOIN|INTO|UPDATE)\s+(\w+)/ig)].map(m=>m[1]).filter(x=>state.tables.some(t=>t.name===x)))];
 if(tables.length&&!describe)parts.push('Bảng được nhắc đến trong truy vấn gồm '+pretty(tables)+'.');
 if(!describe)for(let m of raw.matchAll(/HTTPException\((\d+),\s*["']([^"']+)["']/g))parts.push('Có nhánh trả HTTP '+m[1]+' với thông báo “'+m[2]+'”.');
 if(!parts.length)parts.push('Đây là các đoạn trùng từ khóa. Mở từng dẫn chứng để kiểm tra hoặc kết nối mô hình để giải thích sâu hơn.');
 return {q,ref,refs:refs.slice(0,5),message:parts.join('\n')};
}
function showStatus(){
 let btn=document.querySelector('.airow [data-act="model"]');if(btn){btn.innerHTML=ic('MessageCircle')+esc(llm.label);btn.classList.toggle('ready',llm.ready)}
}
async function probe(){
 llm.ready=false;
 if(served)try{
   let data=await (await fetch('/model',{cache:'no-store',signal:AbortSignal.timeout(4000)})).json();
   if(data.name){llm.ready=true;llm.name=data.name;llm.label='LLM đã kết nối'}
 }catch{}
 if(!llm.ready){llm.name='';llm.label='Archie cục bộ'}
 showStatus()
}
function modelPanel(){
 const ready=llm.ready;
 panelOpen('Archie · Mô hình',textInfo(ready?'Đang kết nối máy chủ trên máy này. Tên máy chủ trả về là '+llm.name+'.':'Đang dùng tìm kiếm và quy tắc cục bộ. Chưa kết nối mô hình sinh văn bản.')+
   note('Bộ phân loại nghiệp vụ chạy độc lập. Khi có LLM, chỉ các đoạn mã truy xuất được gửi đến máy chủ trên máy này sau khi bạn nhấn Gửi hoặc tạo tóm tắt. Dùng kho đã loại bỏ bí mật.')+
   (ready?act('summarize','Viết lại tổng quan có dẫn chứng','FileText','solid'):textInfo('Muốn dùng Qwen, giải nén bộ demo và mở 2-QWEN.cmd trên máy có trọng số. Nếu đã chạy máy chủ, mở bằng 1-CHAY-WEB.cmd.'))+
   '<div class="btnrow" style="margin-top:16px">'+act('archie','Mở Archie','MessageCircle')+(served?act('probe','Kết nối lại','RefreshCw'):'')+'</div>')
}
async function askModel(question,refs,task){
 const evidence=refs.map(r=>({path:r.path,lo:r.lo,hi:r.hi,text:(r.text||'').slice(0,750)}));
 const res=await fetch('/ask',{method:'POST',headers:{'Content-Type':'application/json','X-Archie':'local'},body:JSON.stringify({question,evidence,task}),signal:AbortSignal.timeout(100000)});
 if(!res.ok)throw Error('llm');
 let out=await res.json();if(!out.ids?.length)throw Error('refs');
 return {message:out.answer,refs:out.ids.map(i=>refs[i-1]),model:out.name}
}
function waiting(){
 if(!$('#conversation'))return;
 let submit=$('#askForm button[type=submit]');
 if(submit)submit.disabled=replyWaiting;
 if(replyWaiting)$('#conversation').insertAdjacentHTML('beforeend',empty('Archie đang đối chiếu các đoạn mã…'));
 $('#conversation').scrollTop=$('#conversation').scrollHeight
}
async function submitQuestion(q){
 if(replyWaiting)return;
 const id=++activeAsk,r=contextRef,draft=localAnswer(q,r),history=historyChat;
 qText='';$('#question').value='';
 if(!llm.ready||project.demo){history.push(draft);messages();return}
 const refs=evidence(q,r,/tong quan|muc dich|du an nay/.test(clean(q)));
 if(!refs.length){history.push(draft);messages();return}
 const answer={q,ref:r,refs:[],message:'Đang đọc dẫn chứng…',model:llm.name};
 history.push(answer);replyWaiting=true;messages();
 try{Object.assign(answer,await askModel(q,refs,'chat'))}
 catch{Object.assign(answer,draft,{model:'',message:'LLM không phản hồi hoặc dẫn chứng chưa hợp lệ. Kết quả cục bộ\n'+draft.message})}
 if(id===activeAsk){replyWaiting=false;if($('#conversation'))messages()}
}
async function summarize(){
 if(llm.busy||!llm.ready||project.demo)return;
 let refs=evidence('',null,true),p=project;
 if(!refs.length){panelOpen('Chưa đủ dữ liệu',textInfo('Chưa có README, tuyến hoặc màn hình để tóm tắt.'));return}
 llm.busy=true;panelOpen('Tóm tắt dự án',textInfo('Đang đọc các dẫn chứng đã chọn…'));
 const el=$('#sheetname');
 try{
   let out=await askModel('Dự án phục vụ ai và hỗ trợ công việc gì?',refs,'summary');
   if(!sheet.open||p!==project||$('#sheetname')!==el)return;
   p.proposed=out;
   panelOpen('Kiểm tra mô tả do AI viết',textInfo(out.message)+note('Đã kiểm tra mã dẫn chứng. Bạn cần đối chiếu nội dung trước khi áp dụng.')+out.refs.map(r=>extract(r)).join('')+act('apply','Dùng mô tả này','Check','solid'))
 }catch{if(sheet.open&&p===project&&$('#sheetname')===el)panelOpen('Giữ nguyên mô tả',textInfo('Máy chủ bận, không phản hồi hoặc không dẫn đúng nguồn.'))}
 finally{llm.busy=false}
}
function applySummary(){
 if(!project.proposed)return;
 project.originalSummary??=[project.overview,project.origin];
 project.overview=project.proposed.message.replace(/\[E\d+\]/g,'').trim();
 project.origin='Mô tả do LLM viết, đã chọn dùng trong phiên';project.aiApplied=project.proposed;change('overview')
}
function summarySources(){
 let e=project.aiApplied;if(!e)return '';
 return '<div class="aistatus"><div class="airow">'+e.refs.map(r=>jump(r)).join(' ')+'</div>'+act('restoreDesc','Hoàn tác mô tả','ArrowLeft','link')+'</div>'
}
document.addEventListener('click',async event=>{
 let key=event.target.closest('[data-act]')?.dataset.act;
 if(key==='store')swap(bookshop,'store');
 if(key==='model')modelPanel();
 if(key==='details')detailsML();
 if(key==='probe'){await probe();if(sheet.open)modelPanel()}
 if(key==='summarize')summarize();
 if(key==='apply')applySummary();
 if(key==='restoreDesc'&&project.aiApplied){[project.overview,project.origin]=project.originalSummary;project.aiApplied=null;render()}
})
