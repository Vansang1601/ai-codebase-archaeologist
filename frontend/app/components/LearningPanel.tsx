"use client";
import { useEffect, useState } from "react";
import Graph from "./DependencyMap";
import { api, request, type Repo, type SourceLocation } from "../../lib/api";

type Ref = {path:string; line_start:number; line_end:number; label:string};
type Edge = {source:string;target:string;kind:string;line:number|null;reason:string};
type Group = Record<"routes"|"handlers"|"views"|"calls"|"tables"|"inputs"|"outputs"|"guards"|"errors"|"apis",Ref[]> & {name:string;description:string};
type Issue = {kind:string;severity:string;language:string;where:Ref;value:number;limit:number;fix:string;risk:string;evidence:Ref[]};
type ArchLayer = {id:string;label:string;count:number;samples:string[]};
type ProductOverview = {domain?:string;title?:string;what_it_does?:string;audience?:string[];highlights?:string[];entities?:string[];source?:Ref|null};
type Analysis = {name:string;summary:Ref|null;overview?:ProductOverview;tech:Ref[];roles:Ref[];commands:Ref[];languages:Record<string,number>;folders:Record<string,number>;
  files:string[];skipped:number|null;lines:number;api_count:number;route_count:number;tables:number;architecture_layers?:ArchLayer[];features:Group[];
  edges:Edge[];issues:Issue[];symbols:Ref[];unmeasured:string[]};
type Props = {onName:(name:string)=>void;repo:Repo; view:string;location:SourceLocation|null;onOpen:(s:SourceLocation)=>void;onNavigateTab:(v:string)=>void};
type Open = (s:Ref)=>void;
const base=(path:string)=>path.split("/").pop();
const refs=(g:Group)=>[...g.handlers,...g.routes,...g.calls,...g.views,...g.tables];
const contains=(s:string,q:string)=>s.toLowerCase().normalize("NFD").replace(/\p{M}/gu,"").includes(q.toLowerCase().normalize("NFD").replace(/\p{M}/gu,""));
const empty=<p className="dim">Chưa đủ bằng chứng trong phiên bản này.</p>;

function Citations({items,open}:{items:Ref[];open:Open}){
  return items.length?<div className="refs">{items.map((v,i)=>
    <button key={i} className="ref" title={v.path} onClick={()=>open(v)}>
      <span>{v.label}</span><code>{base(v.path)}:{v.line_start}{v.line_end>v.line_start?"–"+v.line_end:""}</code>
    </button>)}</div>:empty;
}
function Stats({items}:{items:[string,number|null][]}){
  return <div className="stat-grid">{items.map(([k,v])=><div key={k}><span>{k}</span><strong>{v?.toLocaleString("vi-VN")??"—"}</strong></div>)}</div>;
}
function FeatureRows({groups,choose,open}:{groups:Group[];choose:(g:Group)=>void;open:Open}){
  return groups.length?<div>{groups.map((g,i)=>{
    const paths=new Set(refs(g).map(r=>r.path));
    const routeTags=g.routes.slice(0,3).map(r=>r.label.replace(/^@WebServlet\s+/,"").replace(/^PHP\s+/,""));
    const tableTags=[...new Set(g.tables.map(t=>t.label))].slice(0,3);
    const handlerFn=g.calls.filter(c=>c.label.endsWith("()")).slice(0,2).map(c=>c.label);
    const cleanText=(routeTags.length||handlerFn.length||tableTags.length)
      ? [
          routeTags.length ? `Đường dẫn: ${routeTags.join(", ")}${g.routes.length>3?` (+${g.routes.length-3})`:""}` : `Xử lý: ${g.handlers.slice(0,2).map(h=>h.label+"()").join(", ")||g.name}`,
          handlerFn.length ? `Gọi: ${handlerFn.join(", ")}` : "",
          tableTags.length ? `Dữ liệu: ${tableTags.join(", ")}` : "",
        ].filter(Boolean).join(" · ")
      : g.description;
    return <div className="feature-row" key={i}>
      <div><strong>{g.name}</strong><p>{cleanText}</p>
      <div className="study-chip-row">
        <span className="study-micro-chip">{paths.size} tệp</span>
        <span className="study-micro-chip">{g.handlers.length} hàm xử lý</span>
        <span className="study-micro-chip">{new Set(g.views.map(v=>v.path)).size} giao diện</span>
      </div></div>
      <div className="tool-row">
        <button data-detail onClick={()=>choose(g)}>Chi tiết</button>
        {(g.handlers[0]||g.routes[0]||g.views[0]||g.tables[0])&&<button data-source onClick={()=>open((g.handlers[0]||g.routes[0]||g.views[0]||g.tables[0])!)}>Mở mã</button>}
      </div>
    </div>})}</div>:empty;
}
function Detail({group:g,open,back}:{group:Group;open:Open;back:()=>void}){
  const sections:[string,Ref[]][]=[["Đầu vào",g.inputs],["Đầu ra",g.outputs],["Điều kiện",g.guards],
    ["Ngoại lệ và lỗi",g.errors],["Giao diện",g.views],["Route",g.routes],["API",g.apis],
    ["Hàm xử lý",g.handlers],["Lời gọi dịch vụ và dữ liệu",g.calls],["Bảng trong truy vấn",g.tables]];
  const primaryRef=g.handlers[0]||g.routes[0]||g.views[0]||g.tables[0];
  const paths=new Set(refs(g).map(r=>r.path));
  const rawFlow=[
    g.routes[0],
    g.handlers[0],
    g.calls[0],
    g.calls[1],
    g.tables.find(t=>t.path===g.calls[1]?.path&&t.line_start>=g.calls[1].line_start&&t.line_start<=g.calls[1].line_end),
  ].filter((v):v is Ref=>Boolean(v));
  const flowSteps=[...new Map(rawFlow.map(v=>[`${v.path}:${v.line_start}:${v.label}`,v])).values()];
  const populated=sections.filter(([,items])=>items.length>0);
  const emptyLabels=sections.filter(([,items])=>items.length===0).map(([title])=>title);
  return <>
    <section className="study-hero study-detail-hero">
      <div className="study-hero-top">
        <div className="tool-row">
          <button onClick={back}>Danh sách</button>
          {primaryRef&&<button data-source className="primary-action" onClick={()=>open(primaryRef)}>Mở mã nguồn</button>}
        </div>
        <div className="study-chip-row">
          <span className="study-micro-chip">{paths.size} tệp</span>
          <span className="study-micro-chip">{g.handlers.length} hàm xử lý</span>
          <span className="study-micro-chip">{g.routes.length} route</span>
        </div>
      </div>
      <h1>{g.name}</h1>
      <p className="study-product-desc">{g.description}</p>
    </section>
    {(flowSteps.length>0||g.handlers.length>0)&&<section><h2>Luồng xử lý tĩnh</h2>
      {flowSteps.length>0&&<div className="flow-steps">{flowSteps.map((v,i)=>
        <button key={i} onClick={()=>open(v)}>{i+1}. {v.label}</button>)}</div>}
      {g.handlers.map((h,i)=>{
        const steps=[...g.guards,...g.calls,...g.outputs,...g.errors].filter(r=>r.path===h.path&&r.line_start>=h.line_start&&r.line_start<=h.line_end);
        const ordered=[...new Map(steps.map(r=>[`${r.line_start}:${r.label}`,r])).values()].sort((a,b)=>a.line_start-b.line_start);
        return <details key={i}><summary>{h.label} · {ordered.length} vị trí xử lý</summary>{ordered.length?<Citations open={open} items={ordered}/>:empty}</details>
      })}
    </section>}
    {populated.length>0&&<div className="study-grid study-detail-grid">{populated.map(([title,items])=>
      <section key={title}>
        <h2><span>{title}</span><span className="study-section-count">{items.length}</span></h2>
        <Citations items={items} open={open}/>
      </section>
    )}</div>}
    {emptyLabels.length>0&&<section className="study-empty-note">
      <span className="study-clarity-label">Chưa ghi nhận bằng chứng</span>
      <p className="dim">{emptyLabels.join(" · ")}</p>
    </section>}
  </>;
}
function Impact({data:d,location,open,repo}:{data:Analysis;repo:Repo;location:SourceLocation|null;open:Open}){
  const [file,setFile]=useState(location?.path||"");
  const [line,setLine]=useState(location?.line_start||0);
  const [end,setEnd]=useState(location?.line_end||0);
  const [query,setQuery]=useState("");
  const [matches,setMatches]=useState<Ref[]>();
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState("");
  async function findTargets(){
    if(loading||query.trim().length<2)return;
    setLoading(true);setError("");
    try {
      const rows=await request<Ref[]>("/api/repos/"+repo.id+"/impact/targets",{
        method:"POST",body:JSON.stringify({commit_sha:repo.snapshot!.commit_sha,question:query.trim()})
      });
      setMatches(rows);
    }catch{setError("Không thể truy xuất vị trí mã cho yêu cầu này.")}
    finally{setLoading(false)}
  }
  const pick=(p:string,n=0,last=0)=>{setFile(p);setLine(n);setEnd(last)};
  const methods=d.symbols.filter(s=>s.path===file);
  const target=methods.find(s=>line>=s.line_start&&line<=s.line_end);
  const terms=query.trim().split(/[^\p{L}\p{N}_]+/u).filter(t=>t.length>1);
  const candidates=d.features.map(g=>({g,score:terms.filter(t=>contains(g.name+" "+g.description+" "+g.handlers.map(h=>h.path).join(" "),t)).length})).filter(v=>v.score).sort((a,b)=>b.score-a.score);
  const reverse=new Map<string,Edge[]>();
  for(const edge of d.edges){
    if(!reverse.has(edge.target))reverse.set(edge.target,[]);
    reverse.get(edge.target)!.push(edge);
  }
  const incoming=new Map<string,Edge>();
  const pathTo=(key:string)=>{
    const chain:Edge[]=[];
    let at=key;
    while(incoming.has(at)){
      const edge=incoming.get(at)!;
      chain.push(edge);
      at=edge.target;
    }
    return chain.reverse();
  };
  const queue=[file];
  for(const q of queue){
    for(const e of reverse.get(q)||[]){
      if(e.source===file||incoming.has(e.source))continue;
      incoming.set(e.source,e);queue.push(e.source);
    }
  }
  const groups=d.features.filter(g=>refs(g).some(r=>r.path===file && (!line||r.line_start<=(end||line)&&r.line_end>=line)));
  const related=d.features.filter(g=>!groups.includes(g)&&g.handlers.some(h=>incoming.has(h.path)));
  const list=(direct:boolean)=><section><h2>{direct?"Phụ thuộc trực tiếp":"Phụ thuộc gián tiếp"}</h2>
    {queue.slice(1).filter(k=>(incoming.get(k)?.target===file)===direct).map(k=>
      <div key={k} className="flow-steps"><code>{base(file)}</code>{pathTo(k).map(e=>
        <button key={e.source} title={e.source} onClick={()=>open({path:e.source,line_start:e.line||0,line_end:e.line||0,label:e.reason})}>{base(e.source)}<small>{e.reason}{e.line?" · L"+e.line:""}</small></button>)}</div>)}
    {!queue.slice(1).some(k=>(incoming.get(k)?.target===file)===direct)&&empty}</section>;
  return <><h1>Phân tích tác động</h1><section>
    <form className="tool-row" onSubmit={e=>{e.preventDefault();void findTargets()}}>
      <label style={{flex:"1 1 320px"}}>Yêu cầu thay đổi
        <input type="search" disabled={loading} maxLength={2000} value={query}
          onChange={e=>{setQuery(e.target.value);setMatches(undefined);setError("")}}
          placeholder="Mô tả phần cần thay đổi…"/>
      </label>
      <button className="primary-action" style={{alignSelf:"end"}} disabled={loading||query.trim().length<2}>{loading?"Đang tìm…":"Tìm trong mã"}</button>
    </form>
    {error&&<p role="alert">{error}</p>}
    {matches&&<div><h3>Vị trí gợi ý từ truy xuất</h3><Citations items={matches} open={r=>pick(r.path,r.line_start,r.line_end)}/></div>}
    {query&&candidates.length>0&&<div className="tool-row">{candidates.map(({g},i)=><button key={i} onClick={()=>{const h=g.handlers[0]||g.routes[0];pick(h.path,h.line_start,h.line_end)}}>{g.name}</button>)}</div>}
    <div className="study-grid"><label>Tệp<select value={file} onChange={e=>pick(e.target.value)}><option value="">Chọn tệp</option>{d.files.map(p=><option key={p}>{p}</option>)}</select></label>
    <label>Hàm<select value={target?.line_start||0} onChange={e=>{const m=methods.find(s=>s.line_start===Number(e.target.value));pick(file,m?.line_start,m?.line_end)}}><option value={0}>Toàn tệp</option>
      {methods.map((s,i)=><option key={i} value={s.line_start}>{s.label} · {s.line_start}</option>)}</select></label></div>
    {file&&<code>{file}{line?" · "+line+"–"+end:""}</code>}
    {location?.selected_text&&file===location.path&&line===location.line_start&&<pre>{location.selected_text}</pre>}
  </section>
  {file&&<><section><h2>Chức năng tại vị trí chọn</h2>{!groups.length&&empty}
    {groups.map((g,i)=><details key={i} open={i===0}><summary>{g.name}</summary><p>{g.description}</p>
      <Citations items={[...g.routes,...g.apis,...g.views,...g.tables]} open={open}/>
      <h3>Kiểm thử lại</h3><ul>{g.routes.map((v,k)=><li key={k}>Gửi yêu cầu đến {v.label} {g.inputs.length?"với "+g.inputs.map(r=>r.label).slice(0,5).join(", "):""}
        {g.tables.length?" và đối chiếu dữ liệu từ "+Array.from(new Set(g.tables.map(r=>r.label))).join(", "):""}.</li>)}
        {g.errors.map((v,k)=><li key={k}>Xác minh nhánh lỗi <code>{v.label}</code> tại dòng {v.line_start}.</li>)}</ul>
    </details>)}</section>
    {related.length>0&&<section><h2>Chức năng phụ thuộc cần đối chiếu</h2>
      {related.map((g,i)=><details key={i}><summary>{g.name}</summary><p>{g.description}</p><Citations items={[...g.handlers,...g.apis,...g.tables,...g.views]} open={open}/></details>)}
    </section>}
    <p className="dim">Đường lan truyền theo tệp gọi hoặc nhập tệp đã chọn. Quan hệ ở cấp tệp chưa chứng minh mọi hàm đều bị ảnh hưởng.</p>
    <div className="study-grid">{list(true)}{list(false)}</div></>}
  </>;
}
function Quality({data:d,open,repo}:{data:Analysis;open:Open;repo:Repo}){
  const [filters,setFilters]=useState({kind:"",severity:"",language:""});
  const issues=d.issues.filter(x=>Object.entries(filters).every(([k,v])=>!v||x[k as keyof typeof filters]===v));
  const counts=new Map<string,number>();
  for(const issue of issues)counts.set(issue.where.path,1+(counts.get(issue.where.path)||0));
  return <><h1>Chất lượng mã</h1>
    <Stats items={[["Cần xem xét",issues.length],["Cao",issues.filter(x=>x.severity==="Cao").length],["Vừa",issues.filter(x=>x.severity==="Vừa").length],["Tệp",counts.size]]}/>
    <section><h2>Tệp ưu tiên</h2><div className="tool-row">{[...counts].sort((a,b)=>b[1]-a[1]).slice(0,5).map(([path,n])=>
      <button key={path} title={path} onClick={()=>open(issues.find(v=>v.where.path===path)!.where)}>{base(path)} · {n}</button>)}</div>
      <div className="tool-row">{(["kind","severity","language"] as const).map((k,i)=><label key={k}>{["Loại","Mức độ","Ngôn ngữ"][i]}<select value={filters[k]} onChange={e=>setFilters({...filters,[k]:e.target.value})}>
        <option value="">Tất cả</option>{[...new Set(d.issues.map(x=>x[k]))].map(v=><option key={v}>{v}</option>)}</select></label>)}</div>
      <details><summary>Phạm vi đo</summary><p>Độ phức tạp tính từ 1 cộng số nhánh điều khiển và toán tử logic trong thân hàm. Trùng mã so sánh 8 dòng bỏ khoảng trắng hai đầu. Chỉ tính phụ thuộc có vị trí khai báo.</p>
      <p>{d.unmeasured.length} tệp chưa đo được độ phức tạp hàm.</p></details>
    </section>
    {!issues.length&&<p>Không có cảnh báo phù hợp trong phần đã đo.</p>}
    {issues.map((x,i)=><section key={i}><h2>{x.kind} · {x.value} &gt; {x.limit} <small>{x.severity}</small></h2>
      <Citations items={[x.where]} open={open}/><p>{x.risk}. {x.fix}</p>
      {x.evidence.length>0&&<Citations items={x.evidence} open={open}/>}
      <div className="tool-row"><button onClick={()=>open(x.where)}>Xem mã nguồn</button>
      <button onClick={()=>window.dispatchEvent(new CustomEvent("archaeologist:ask",{detail:{repoId:repo.id,selected:{...x.where,commit_sha:repo.snapshot!.commit_sha,line_end:Math.min(x.where.line_end,x.where.line_start+199)},draft:"Giải thích cảnh báo "+x.kind+" ("+x.value+" > "+x.limit+") và đề xuất cải thiện."}}))}>Giải thích bằng Archie</button></div></section>)}</>;
}

function Notes({repo,onOpen}:Props){
  const [notes,setNotes]=useState<Awaited<ReturnType<typeof api.listNotes>>>([]);
  const [query,setQuery]=useState("");
  const [editing,setEditing]=useState("");
  const [error,setError]=useState("");
  const sha=repo.snapshot!.commit_sha;
  useEffect(()=>{let active=true;api.listNotes(repo.id).then(rows=>{if(active)setNotes(rows.filter(n=>n.commit_sha===sha))}).catch(()=>setError("Không thể tải ghi chú."));return()=>{active=false}},[repo.id,sha]);
  const rows=notes.filter(n=>contains(n.path+" "+n.note+" "+n.snippet,query));
  function download(){
    const md=rows.map(n=>"## "+n.path+" · "+n.line_start+"–"+n.line_end+"\n\n"+n.commit_sha+"\n\n"+n.note+"\n\n"+n.snippet.split("\n").map(line=>"    "+line).join("\n")).join("\n\n");
    const link=document.createElement("a");link.href=URL.createObjectURL(new Blob([md],{type:"text/markdown;charset=utf-8"}));link.download="ghi-chu-"+sha.slice(0,8)+".md";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000);
  }
  return <><h1>Ghi chú</h1><div className="tool-row"><input type="search" placeholder="Tìm nội dung hoặc đường dẫn" aria-label="Tìm ghi chú" value={query} onChange={e=>setQuery(e.target.value)}/>
    <button onClick={download} disabled={!rows.length}>Xuất Markdown</button></div>
    {error&&<p role="alert">{error}</p>}
    {!rows.length&&<section>{query?"Không có kết quả.":"Bôi đen mã trong trình đọc và chọn Ghi chú để lưu vào phiên bản này."}</section>}
    {rows.map(n=><section key={n.id}><button className="ref" onClick={()=>onOpen(n)}>{n.path} · {n.line_start}–{n.line_end}</button>
    {editing===n.id?<form onSubmit={async e=>{e.preventDefault();const note=String(new FormData(e.currentTarget).get("note")).trim();if(!note)return;
      try{await request("/api/repos/"+repo.id+"/notes/"+n.id,{method:"PATCH",body:JSON.stringify({note})});setNotes(notes.map(r=>r.id===n.id?{...r,note}:r));setEditing("")}catch{setError("Không thể cập nhật ghi chú.")}}}>
      <textarea name="note" defaultValue={n.note} maxLength={4000} required aria-label="Nội dung"/><button>Lưu</button><button type="button" onClick={()=>setEditing("")}>Hủy</button></form>:<p>{n.note}</p>}
      <pre>{n.snippet}</pre><div className="tool-row"><button onClick={()=>setEditing(n.id)}>Sửa</button>
      <button onClick={async()=>{if(!confirm("Xóa ghi chú này?"))return;try{await api.deleteNote(repo.id,n.id);setNotes(notes.filter(v=>v.id!==n.id))}catch{setError("Không thể xóa ghi chú.")}}}>Xóa</button></div></section>)}</>;
}

export default function LearningPanel(props:Props){
  const {repo,onName,view,location,onOpen,onNavigateTab:go}=props;
  const sha=repo.snapshot!.commit_sha;
  const [data,setData]=useState<Analysis>();
  const [error,setError]=useState("");
  const [group,setGroup]=useState<Group>();
  const [search,setSearch]=useState("");
  useEffect(()=>{
    let live=true;
    request<Analysis>("/api/repos/"+repo.id+"/analysis?commit_sha="+encodeURIComponent(sha))
      .then(v=>{if(live){setData(v);onName(v.name)}}).catch(()=>{if(live)setError("Không thể tải phân tích phiên bản này.")});
    return ()=>{live=false};
  },[repo.id,sha,onName]);
  const open:Open=r=>onOpen({path:r.path,commit_sha:sha,line_start:r.line_start||undefined,line_end:r.line_end||undefined});
  const choose=(g:Group)=>{setGroup(g);go("features");window.scrollTo(0,0)};
  useEffect(()=>{if(view!=="features"){setGroup(undefined);setSearch("")}},[view]);
  if(view==="code"||view==="erd")return null;
  if(view==="graph")return <Graph repo={repo} location={location} onOpen={onOpen} facts={data}/>;
  if(view==="handoff")return <article className="study"><Notes {...props}/></article>;
  if(!data)return <p role="status">{error||"Đang tổng hợp bằng chứng…"}</p>;
  const d=data;
  const langs=Object.entries(d.languages);
  const sections=[...new Set(d.edges.map(e=>e.kind))];
  const type=d.tech.some(t=>t.label==="C# WinForms")?"Ứng dụng desktop (WinForms)":d.features.some(g=>g.views.length)?"Ứng dụng web":d.api_count?"Dịch vụ API":d.features.length?"Ứng dụng nhiều mô-đun":"Chưa xác định loại ứng dụng";
  const archLayers=(d.architecture_layers||[]).filter(l=>l.count>0);
  const architecture=<section><h2>Kiến trúc tổng thể</h2>
    {archLayers.length>0&&archLayers.map(layer=><details key={"layer-"+layer.id} open={layer.id!=="external"}><summary>{layer.label} · {layer.count}</summary>
      <div className="refs">{layer.samples.map((s,i)=>layer.id==="external"&&!s.includes("/")&&!s.includes(".")?<span key={i} className="ref">{s}</span>:<button key={i} className="ref" title={s} onClick={()=>onOpen({path:s,commit_sha:sha})}><code>{s}</code></button>)}</div></details>)}
    {sections.length?sections.map(kind=><details key={kind}><summary>{{import:"Nhập mô-đun",link:"Điều hướng",render:"Dựng giao diện",call:"Gọi hàm",query:"Truy vấn",api_call:"Gọi API"}[kind]||kind} · {d.edges.filter(e=>e.kind===kind).length}</summary>
      {d.edges.filter(e=>e.kind===kind).map((e,i)=><div className="flow-steps" key={i}>
        <button title={e.source} onClick={()=>open({path:e.source,line_start:e.line||0,line_end:e.line||0,label:kind})}>{base(e.source)}{e.line?" · "+e.line:""}</button>
        <button title={e.target} onClick={()=>onOpen({path:e.target,commit_sha:sha})}>{base(e.target)}<small>{e.reason}</small></button>
      </div>)}</details>):(!archLayers.length&&empty)}
    <div className="tool-row"><button onClick={()=>go("graph")}>Sơ đồ phụ thuộc</button><button onClick={()=>go("erd")}>Cơ sở dữ liệu</button></div></section>;
  const tech=<section><h2>Thư viện và công nghệ</h2><Citations items={d.tech} open={open}/></section>;
  const folders=<section><h2>Thư mục chính</h2><div className="folder-list">{Object.entries(d.folders).map(([path,n])=><div className="folder-stat" key={path}><code>{path}</code><span>{n}</span></div>)}</div></section>;
  const ov=d.overview||{};
  const domainBadge=ov.domain||type;
  const whatItDoes=ov.what_it_does||`${d.name} là ${type.toLowerCase()} gồm ${d.features.length} nhóm chức năng chính: ${d.features.slice(0,4).map(g=>g.name).join(", ")||"đang phân tích"}.`;
  const ovSource=ov.source||d.summary;
  const ovAudience=ov.audience?.length?ov.audience:(d.roles.length?d.roles.map(r=>r.label):["Người dùng hệ thống"]);
  const ovHighlights=ov.highlights?.length?ov.highlights:d.features.slice(0,5).map(g=>g.name);
  const ovEntities=ov.entities||[];
  return <article className="study" data-view={view}>
    {view==="overview"&&<>
      <section className="study-hero">
        <div className="study-hero-top">
          <div style={{display:"grid",gap:6}}>
            <div style={{display:"flex",alignItems:"center",gap:8,flexWrap:"wrap"}}>
              <span className="study-domain-badge">{domainBadge}</span>
              <span className="study-micro-chip">{repo.snapshot!.status==="ready"?"Đã phân tích":repo.snapshot!.status} · <code>{sha.slice(0,10)}</code></span>
            </div>
            <h1>{d.name}</h1>
          </div>
          {ovSource&&<Citations items={[ovSource]} open={open}/>}
        </div>

        <p className="study-product-desc">{whatItDoes}</p>

        <div className="study-clarity-grid">
          <div className="study-clarity-box">
            <span className="study-clarity-label">Đối tượng sử dụng</span>
            <div className="study-clarity-val">{ovAudience.join(" · ")}</div>
            {d.roles.length>0&&<details><summary style={{fontSize:12.5}}>Vai trò trong mã nguồn</summary><Citations items={d.roles} open={open}/></details>}
          </div>
          <div className="study-clarity-box">
            <span className="study-clarity-label">Nghiệp vụ chính của sản phẩm</span>
            <div className="study-chip-row">
              {ovHighlights.length>0?ovHighlights.slice(0,5).map(h=><span key={h} className="study-micro-chip">{h}</span>):<span className="study-clarity-val">Xem mục Phân tích chức năng</span>}
            </div>
          </div>
          <div className="study-clarity-box">
            <span className="study-clarity-label">Công nghệ & Dữ liệu lõi</span>
            <div className="study-chip-row">
              {d.tech.slice(0,5).map(t=><span key={t.label} className="study-micro-chip">{t.label}</span>)}
              {ovEntities.slice(0,4).map(tb=><span key={tb} className="study-micro-chip"><code>{tb}</code></span>)}
            </div>
          </div>
        </div>
      </section>
      <Stats items={[["Tệp đã lập chỉ mục",d.files.length],["Dòng nguồn",d.lines],["Ngôn ngữ",langs.length],["Nhóm chức năng",d.features.length],["API",d.api_count],["Route",d.route_count],["Bảng dữ liệu",d.tables],["Tệp bỏ qua",d.skipped]]}/>
      <div className="study-overview-columns">
        <div className="study-overview-column study-overview-column-primary">
          <section>
            <div className="study-title"><h2>Chức năng chính</h2><button onClick={()=>{setGroup(undefined);go("features")}}>Xem tất cả</button></div>
            <FeatureRows groups={d.features.slice(0,5)} choose={choose} open={open}/>
          </section>
          {folders}
          <section>
            <h2>Tệp nên đọc trước</h2>
            <Citations open={open} items={Array.from(new Map([...(d.summary?[d.summary]:[]),...d.features.flatMap(g=>g.handlers.slice(0,1)),...d.tech].map(v=>[v.path,v])).values()).slice(0,7)}/>
          </section>
          <section>
            <h2>Cài đặt và chạy</h2>
            <Citations items={d.commands} open={open}/>
          </section>
        </div>
        <div className="study-overview-column study-overview-column-secondary">
          <section>
            <h2>Tỷ lệ theo dòng nguồn</h2>
            {langs.map(([lg,n])=><div className="language" key={lg}><span>{lg}</span><progress max={d.lines||1} value={n}/><span>{(100*n/(d.lines||1)).toFixed(1)}%</span></div>)}
          </section>
          {architecture}
          {tech}
        </div>
      </div>
      <section><h2>Phạm vi và giới hạn</h2><p>Phân tích tĩnh trên các tệp đã lập chỉ mục. Route là đường dẫn, API cần dấu hiệu trao đổi dữ liệu. Nhóm chức năng dựa trên tài nguyên và hàm xử lý. Lời gọi động và quyền thực tế cần xác minh khi chạy.</p></section>
    </>}
    {view==="architecture"&&<><h1>Kiến trúc hệ thống</h1><div className="study-grid">{architecture}{tech}{folders}</div></>}
    {view==="features"&&(group?<Detail group={group} open={open} back={()=>setGroup(undefined)}/>:<>
      <h1>Phân tích chức năng</h1>
      <input type="search" aria-label="Tìm chức năng" placeholder="Tìm chức năng, route hoặc hàm…" value={search} onChange={e=>setSearch(e.target.value)}/>
      <section><FeatureRows open={open} choose={choose} groups={d.features.filter(g=>contains(g.name+" "+g.description+" "+refs(g).map(r=>r.label+" "+r.path).join(" "),search))}/></section>
    </>)}
    {view==="discovery"&&<Impact repo={repo} data={d} location={location} open={open}/>}
    {view==="findings"&&<Quality data={d} open={open} repo={repo}/>}
  </article>;
}
