const trained=__MODEL__;
function tokenize(text) {
 let value=String(text).replace(/^\s*(GET|POST|PUT|DELETE|PATCH|HTTP|OPTIONS|HEAD|SERVLET)\s+/i,'').replace(/([a-z])([A-Z])/g,'$1 $2');
 let parts=(clean(value).match(/[a-z0-9]+/g)||[]).filter(s=>s.length>1&&!/^\d+$/.test(s)&&!['api','v1','v2','v3','nhat','health'].includes(s));
 return [...new Set([...parts,...parts.slice(1).map((s,i)=>parts[i]+'_'+s)])]
}
function predict(text){
 const x=tokenize(text).filter(k=>Object.hasOwn(trained.idf,k));
 let norm=Math.sqrt(x.reduce((t,k)=>t+trained.idf[k]**2,0))||1;
 let scores=Object.keys(trained.names).map((id,i)=>({id,score:x.reduce((t,k)=>t+trained.coef[k][i]*trained.idf[k]/norm,0)})).sort((a,b)=>b.score-a.score);
 let gap=scores[0].score-scores[1].score;
 return {id:gap>=trained.gap?scores[0].id:'?',gap,signals:x.filter(s=>!s.includes('_')).slice(0,6)}
}
function prepareRoutes(p){
 if(p.demo||sameSample(p)||p.revised)return;
 p.revised=true;
 for(let rec of p.records){
    if(rec.group===3||!/[jt]sx?$/.test(type(rec.path)))continue;
    let url=rec.path.match(/(?:^|\/)app\/(.*?)\/route\.[jt]s$/);
    if(!url)continue;
    for(const m of p.files[rec.path].matchAll(/^\s*export\s+(?:async\s+)?function\s+(GET|POST|PUT|PATCH|DELETE)\s*\(/gm)){
      if(p.routes.length>=800)break;
      p.routes.push({path:rec.path,method:m[1],url:'/'+url[1],line:p.files[rec.path].slice(0,m.index+m[0].indexOf('export')).split('\n').length})
    }
 }
 let out=[];
 for(let i=0;i<p.routes.length;i++){
   let r=p.routes[i],next=p.routes[i+1],txt=p.files[r.path],ls=txt.split(/\r?\n/);
   if(r.method==='Servlet'){
     let ms=['Get','Post','Put','Delete'].filter(m=>new RegExp('\\bvoid\\s+do'+m+'\\s*\\(').test(txt));
     if(ms.length)r.method=ms.map(m=>m.toUpperCase()).join(' · ')
   }
   if(/\.java$/.test(r.path)&&/@RequestMapping/.test(ls[r.line-1])&&next?.path===r.path&&/\bclass\s+\w+/.test(ls.slice(r.line-1,next.line-1).join('\n'))){
     r.prefix=true;continue;
   }
   if(/\.java$/.test(r.path)&&r.method!=='Servlet'){
     let pre=p.routes.slice(0,i).reverse().find(x=>x.path===r.path&&x.prefix);
     if(pre){r.url=pre.url.replace(/\/$/,'')+r.url;r.pref=pre.line}
   }
   
   if(!r.view && type(r.path)==='py'){
      const here=ls.slice(r.line-1,Math.min(next?.path===r.path?next.line-1:ls.length,r.line+30)).join('\n');
      let file=here.match(/\bFileResponse\(\s*(?:\w+\s*\/\s*)?["']([^"']+\.html?)["']/i)?.[1];
      if(file){
        const matches=p.source.filter(f=>f===file||f.endsWith('/'+file));
        if(matches.length===1){r.view=matches[0];r.title=p.pages.find(v=>v.path===r.view)?.title||leaf(r.view)}
      }
   }
   out.push(r)
 }
 p.routes=out;
}
function augment(p,s){
 if(p.demo||s.curated)return s;
 const calls=new Map();
 function add(url,method,ref){
   const key=url.split(/[?#]/)[0];
   if(!calls.has(key))calls.set(key,[]);
   if(calls.get(key).length<25)calls.get(key).push({ref,method})
 }
 for(let rec of p.records){
   if(rec.group===3&&rec.why!=='Một tệp có dấu hiệu xử lý máy chủ và giao diện.')continue;
   if(!/^(?:[cm]?js|[jt]sx?|vue|svelte|html?|jsp|ejs|cshtml|php)$/.test(type(rec.path)))continue;
   const src=p.files[rec.path].replace(/\/\*[\s\S]*?\*\/|<!--[\s\S]*?-->/g,a=>a.replace(/[^\n]/g,' '));
   const lns=src.split(/\r?\n/);
   for(const [i,line] of lns.entries()){
      if(/^\s*\/\//.test(line))continue;
      for(let m of line.matchAll(/(?:\bfetch|\baxios\.(?:get|post|put|delete|patch))\s*\(\s*["'](\/[^"']*)["']/gi)){
        let method=m[0].startsWith('axios')?m[0].split('.')[1].split('(')[0].trim().toUpperCase():'GET';
        if(/^fetch/i.test(m[0])){
          let tail=lns.slice(i,i+5).join('\n').slice(m.index+m[0].length).split(')')[0];
          method=tail.match(/method\s*:\s*["'](GET|POST|PUT|DELETE|PATCH)["']/i)?.[1].toUpperCase()||(/^\s*,/.test(tail)?'?':'GET')
        }
        add(m[1],method,mkRef(rec.path,i+1,i+1,'Gọi từ giao diện',method+' '+m[1]+' · Lời gọi HTTP có đường dẫn tĩnh.'))
      }
      for(let m of line.matchAll(/<form\b[^>]{0,700}>/ig)){
        let url=m[0].match(/action\s*=\s*["'](?:\$\{pageContext.request.contextPath\})?(\/[^"']+)["']/i)?.[1];
        if(url){let method=m[0].match(/method\s*=\s*["']([a-z]+)["']/i)?.[1].toUpperCase()||'GET';add(url,method,mkRef(rec.path,i+1,i+1,'Gọi từ giao diện','Biểu mẫu gửi '+method+' '+url+'.'))}
      }
   }
 }
 const grouped=new Map();
 for(let r of s.routes){
   const orig=p.routes[r.i],entry=r.refs[0],ls=s.lines[r.path];
   if(type(r.path)==='py'){
     let start=r.line-1,def=ls.findIndex((x,j)=>j>=start&&j<entry.hi&&/^\s*(?:async\s+)?def\s+/.test(x));
     if(def>=0)for(let j=def+1;j<entry.hi;j++)if(ls[j].trim()&&ls[j].search(/\S/)<=ls[def].search(/\S/)){entry.hi=j;break}
   }
   if(orig.pref)r.refs.push(mkRef(r.path,orig.pref,orig.pref,'Tiền tố URL','Khai báo trên lớp điều khiển.'));
   const accepts=(a,method)=>a.method.split(' · ').includes(method);
   let incoming=(calls.get(r.url)||[]).filter(c=>accepts(r,c.method)&&s.routes.filter(o=>o.url===r.url&&accepts(o,c.method)).length===1&&c.ref.path!==r.path);
   r.callers=incoming.map(c=>c.ref);r.refs.push(...r.callers);
   const pageTitle=orig.title;
   const tag=predict(r.url+' '+(pageTitle||''));
   r.tag=tag;
   const known=tag.id!=='?',target=known?trained.names[tag.id]:'';
   
   const body=ls.slice(entry.lo-1,entry.hi).join('\n');
   const insert=body.match(/\bINSERT\s+INTO\s+(\w+)/i)?.[1],del=body.match(/\bDELETE\s+FROM\s+(\w+)/i)?.[1];
   const verb=({GET:'Xem',POST:'Gửi yêu cầu',PUT:'Cập nhật',PATCH:'Chỉnh sửa',DELETE:'Xóa'})[r.method]||r.method;
   let action=known?verb+' '+target.toLocaleLowerCase('vi'):r.method+' '+r.url;
   if(known&&insert&&r.method==='POST')action=(tag.id==='cart'?'Thêm vào ': 'Tạo ')+target.toLocaleLowerCase('vi');
   if(r.url==='/'&&r.view)action='Trang chính';
   r.title=r.url==='/'&&r.view?action:orig.title||action;
   if(s.routes.some(other=>other.i!==r.i&&other.url===r.url)&&orig.title)r.title+=' · '+r.method;
   if(!orig.title&&known&&s.routes.some(o=>o.i!==r.i&&o.method===r.method&&o.url.split('/').slice(0,3).join('/')===r.url.split('/').slice(0,3).join('/')))r.title+=' · '+r.url;
   const parts=[];
   if(r.callers.length)parts.push('Tìm thấy '+r.callers.length+' nơi gửi yêu cầu từ giao diện đến '+r.url+'.');
   if(r.view)parts.push('Mã xử lý tham chiếu '+leaf(r.view)+'.');
   if(r.linked.length)parts.push('Có truy vấn nhắc đến '+pretty(r.linked.map(x=>x.name))+'.');
   if(!parts.length)parts.push('Đã nhận diện '+r.method+' '+r.url+' trong '+leaf(r.path)+'. Chưa nối được với giao diện hay bảng dữ liệu.');
   if(insert)parts.push('Có lệnh thêm bản ghi vào '+insert+'.');
   if(del)parts.push('Có lệnh xóa dữ liệu trong '+del+'.');
   for(let m of body.matchAll(/HTTPException\((\d+),\s*["']([^"']+)["']/g))parts.push('Nhánh HTTP '+m[1]+' trả về “'+m[2]+'”.');
   if(known)r.hint=tag.signals;
   else parts.push('Cần đối chiếu nghiệp vụ với người phát triển.');
   r.description=parts.join(' ');
   const section=known?tag.id:(r.view||r.path+'#'+r.url);
   if(!grouped.has(section))grouped.set(section,{title:r.url==='/'&&r.view?'Trang chính':target||orig.title||r.url,icon:['Boxes','BookOpen','Layers','Route'][grouped.size%4],items:[],known});
   grouped.get(section).items.push(r)
 }
 s.groups=[...grouped.values()].sort((a,b)=>Number(b.known)-Number(a.known));
 for(let g of s.groups){
    let ui=g.items.filter(x=>x.view||x.callers.length).length;
    g.desc=g.known?g.items.slice(0,2).map(x=>x.title).join(' · '):g.title==='Trang chính'?'Mở '+leaf(g.items[0].view)+' từ đường dẫn /':g.items.length+' tuyến · '+(ui?ui+' có giao diện':'Chưa nối giao diện')+' · Cần xác minh'
    if(g.known)g.desc+='.';
 }
 let names=s.groups.filter(g=>g.known).map(g=>g.title.toLocaleLowerCase('vi'));
 s.recognized=names.length;
 p.uiTotal=s.routes.filter(x=>x.view||x.callers.length).length;
 if(s.routes.length&&p.origin!=='Trích README'&&names.length){
    p.overview=(p.uiTotal?'Giao diện và mã xử lý':'Mã xử lý')+' cho thấy các nhóm nghiệp vụ có thể gồm '+pretty(names.slice(0,4))+'. ';
    let verified=s.routes.find(r=>r.callers.length&&r.linked.length)||s.routes.find(r=>r.view)||s.routes.find(r=>r.callers.length);
    if(verified)p.overview+=verified.view?'Tuyến '+verified.url+' trả về giao diện '+leaf(verified.view)+'.':leaf(verified.callers[0].path)+' gọi '+verified.url+(verified.linked.length?' để làm việc với bảng '+verified.linked[0].name:'')+'.';
    else p.overview+='Chưa tìm được màn hình gọi các tuyến này.';
    p.origin='Tổng hợp từ tuyến và mô hình phân nhóm, cần xác minh'
 }
 return s
}
function featureTitle(s){return s.curated?'Chức năng chính':project.demo?'Nghiệp vụ theo ảnh':s.recognized?'Chức năng đề xuất':s.groups.length?'Tuyến cần xác minh':'Phạm vi phân tích'}
function statusStrip(){
 if(project.demo)return '';
 let groupText=state.curated?'4 nhóm đã biên tập':(state.recognized||0)+' nhóm gợi ý'+(state.groups.length>state.recognized?' · '+(state.groups.length-state.recognized)+' mục khác':'');
 return '<div class="aistatus"><div class="in">'+ic('Boxes',18)+'<span>'+groupText+'</span><small> · '+state.routes.length+' tuyến</small></div><div class="airow">'+act('details','Mô hình phân loại','Info','bare')+act('model',llm.label,'MessageCircle','lite')+'</div></div>'
}
function detailsML(){
 let e=trained.eval;
 panelOpen('Mô hình phân loại',textInfo('Hồi quy logistic đa lớp · Chạy ngay trong trình duyệt. Đầu vào là từ và cặp từ trong đường dẫn cùng tiêu đề giao diện. Nếu hai nhóm có điểm gần nhau, hệ thống giữ lại tuyến để kiểm tra.')+
 '<div class="modelstats">'+[[trained.train,'mẫu học'],[Object.keys(trained.names).length,'nhóm'],[e.right+'/'+e.total,'mẫu đúng']].map(([n,t])=>'<div><b>'+n+'</b><small>'+t+'</small></div>').join('')+'</div>'+
 note('Mẫu tiếng Việt và tiếng Anh do người xây dựng tự soạn. Kết quả chỉ đo phân loại cụm từ, có '+e.rejected+'/'+e.unknown+' trường hợp ngoài nhóm được từ chối đúng. Chưa đo độ chính xác của một dự án hoàn chỉnh hay của Qwen.')+
 textInfo(state.curated?'Mẫu Lớp học có diễn giải được biên tập. Chọn mẫu Cửa hàng để xem bộ phân loại tự chạy trên mã.':'Kết quả trên dự án hiện tại')+
 (state.curated?act('store','Mở Cửa hàng','Boxes','solid'):state.routes.slice(0,50).map(r=>act('pick','<span><b>'+esc(r.method+' '+r.url)+'</b><small>'+esc(r.tag.id==='?'?'Cần xác minh':trained.names[r.tag.id]+' · '+r.tag.signals.join(', '))+'</small></span>','Route','filelink',r.i)).join(''))+
 textInfo('Loại mô hình này chỉ gợi ý nhãn nghiệp vụ. Mô hình sinh văn bản được kết nối riêng.'))
}
