from pathlib import Path
import json
from projects import export
root=Path(__file__).resolve().parents[1];folder=root/'src'
def read(name):return (folder/name).read_text(encoding='utf8')
s=read('base.html')
def rep(a,b):
 global s
 assert a in s,a
 s=s.replace(a,b,1)
rep("connect-src 'none'", "connect-src 'self'")
rep('</style>',read('polish.css')+'</style>')
rep("const classroom=inspectFiles",read('intel.js').replace('__MODEL__',(root/'training/model.json').read_text(encoding='utf-8').replace('<','\\u003c'))+'\n'+read('assistant.js')+'\nconst bookshop=inspectFiles('+export(root)+",'Góc sách');\nconst classroom=inspectFiles")
rep("swap(classroom,'class');","swap(bookshop,'store');probe();")
rep('state=analyse(project);','activeAsk++;replyWaiting=false;prepareRoutes(project);state=augment(project,analyse(project));')

rep("root||f.name.replace", "((/^(src|app|frontend|backend|main|server)$/i.test(root)?'':root)||f.name.replace")
rep("i,''),{count,skip});swap(stored", "i,'')),{count,skip});swap(stored")
rep('(?:const|let|var|function|document','(?:const|let|var|async|function|document')
rep("if(view&&/<script",r'''if(view&&/<style\b[^>]*>\s*[^<\s]/i.test(text))add(0,'Định dạng','CSS',/<style\b/i,'Có kiểu hiển thị trong thẻ style.');
   if(view&&/<script''')
rep('r.refs.map((a,j)=>','[...r.refs].sort((a,b)=>Number(b.label==="Gọi từ giao diện")-Number(a.label==="Gọi từ giao diện")).map((a,j)=>')

rep("+'</div></div></section>'+featured()", "+'</div></div></section>'+statusStrip()+summarySources()+featured()")
rep("useful?'Chức năng chính':'Tuyến đã nhận diện'","featureTitle(state)")
rep("p.routes.filter(r=>r.view).length,'tuyến có giao diện'","(p.uiTotal??p.routes.filter(r=>r.view).length),'tuyến có giao diện'")
rep("mode==='class'?'Mẫu có mã nguồn'","mode==='store'?'Mẫu phân tích tự động':mode==='class'?'Mẫu có mã nguồn'")
rep("html=button('demo',0,'HaneulKorean','Bố cục minh họa theo ảnh bạn cung cấp','Layers',mode==='demo')+button('sample',0,'Lớp học','13 tệp mẫu · Phân loại trực tiếp từ mã nguồn','BookOpen',mode==='class')","html=button('store',0,'Góc sách','Cửa hàng · Phân nhóm trực tiếp bằng mô hình ML','Boxes',mode==='store')+button('sample',0,'Lớp học','13 tệp · Kèm diễn giải biên tập theo mã','BookOpen',mode==='class')+button('demo',0,'HaneulKorean','Minh họa từ ảnh, chưa có mã','Layers',mode==='demo')")
rep("case 'restore':swap(stored,'zip');","case 'store':swap(bookshop,'store');break; case 'restore':swap(stored,'zip');")
rep("Mở Cửa hàng","Mở mẫu Góc sách")
rep('Nhóm gợi ý theo mẫu giao diện hoặc cùng đường dẫn. Cần đối chiếu với mã.','Gợi ý từ tiêu đề và đường dẫn. Nhấn vào từng nhóm để kiểm tra tệp và dòng liên quan.')
rep('Nhóm theo mẫu hiển thị hoặc đường dẫn cùng tệp. Khoảng xử lý là ước tính từ khai báo tuyến, tối đa 61 dòng.','Mô hình gợi ý nhóm theo tiêu đề và URL. Khoảng dòng ước tính từ khai báo, tối đa 61 dòng.')
rep('Phân tích tĩnh cục bộ · Nhóm theo mẫu giao diện hoặc đường dẫn. Các liên kết cần xác minh.','Phân tích tĩnh và phân nhóm bằng hồi quy logistic · Cần đối chiếu liên kết với mã.')
rep('Tra cứu cục bộ theo dẫn chứng · Chưa kết nối LLM',"""${llm.ready&&!project.demo?'LLM cục bộ · '+esc(llm.name):'Tra cứu cục bộ theo dẫn chứng · Chưa dùng LLM'}""")
rep('<b>Archie · Tra cứu cục bộ</b>',"""<b>Archie · ${esc(t.model||'Tra cứu cục bộ')}</b>""")
rep("$('#conversation').scrollTop=$('#conversation').scrollHeight\n}", "waiting()\n}")
rep("historyChat.push(lookup(q,contextRef));qText='';$('#question').value='';messages();$('#question').focus();break", "submitQuestion(q);$('#question').focus();break")
rep("let first=r.refs[0],shared=", "let incoming=(r.callers||[]),first=r.refs[0],shared=")
rep('class="mapcenter"><div class="request">', '''class="mapcenter">${incoming.map(a=>node(a,3)+ic('ArrowDown')).join('')}<div class="request">''')
rep("const useful=state.curated||project.demo||project.routes.some(r=>r.title);","")
rep("if(s.routes.length&&p.origin!=='Trích README'","if(!p.aiApplied&&s.routes.length&&p.origin!=='Trích README'")
rep('Các tuyến có giao diện được tính khi đối chiếu được duy nhất một tệp mẫu qua lời gọi kết xuất.', 'Tuyến có giao diện khi khớp một mẫu kết xuất hoặc một lời gọi HTTP từ giao diện với đường dẫn và phương thức cụ thể.')
rep("Đã tìm thấy liên kết với giao diện qua tên mẫu.':'Chưa tìm thấy giao diện tương ứng.'","Đã tìm thấy liên kết với giao diện qua tên mẫu.':r.callers?.length?'Đã tìm được nơi gửi yêu cầu từ giao diện.':'Chưa tìm thấy giao diện tương ứng.'")
rep("words=q.split(/\\s+/).filter(w=>w.length>1),max=30", "max=30")
(root/'Archaeologist-Bao-cao.html').write_text(s,encoding='utf8')
print('Web ready')
