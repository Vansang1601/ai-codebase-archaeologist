"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, getToken, type Repo } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { buildZipBlob } from "../lib/zipBuilder";
import Icon from "./components/Icon";
import { messageOf } from "./components/WorkspaceUI";

type ImportMode = "url" | "archive" | "snippet";

export default function HomeHero() {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const archiveInputRef = useRef<HTMLInputElement>(null);
  const uploadRef = useRef<AbortController | null>(null);

  const [importMode, setImportMode] = useState<ImportMode>("url");
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [projectName, setProjectName] = useState("");
  const [archiveFile, setArchiveFile] = useState<File | null>(null);
  const [snippetFilename, setSnippetFilename] = useState("");
  const [snippetCode, setSnippetCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [busyMsg, setBusyMsg] = useState("");
  const [error, setError] = useState("");
  const [createdId, setCreatedId] = useState("");
  const [recentRepos, setRecentRepos] = useState<Repo[]>([]);

  useEffect(() => {
    fetch("/api/sample",{method:"HEAD"}).then(r=>setSample(r.ok)).catch(()=>setSample(false));
    let alive = true;
    if (!getToken()) return;
    api.repos(false).then(
      (list) => {
        if (alive) setRecentRepos(list.filter((r) => !r.deleted_at).slice(0, 6));
      },
      () => {}
    );
    return () => {
      alive = false;
    };
  }, []);

  const trimmedUrl = url.trim();
  const urlValid =
    !trimmedUrl ||
    /^https?:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+(\.git)?\/?$/.test(trimmedUrl) ||
    /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(trimmedUrl);

  async function analyze(event: FormEvent, importMode:ImportMode) {
    event.preventDefault();
    if (busy) return;
    setError("");
    setCreatedId("");

    if (importMode === "archive") {
      if (!getToken()) {
        setError(
          vi
            ? "Bạn cần đăng nhập tài khoản trước khi tải tệp ZIP/RAR lên phân tích."
            : "Please sign in before uploading a ZIP or RAR archive."
        );
        return;
      }
      if (!archiveFile) {
        setError(vi ? "Vui lòng chọn tệp ZIP/RAR trước khi phân tích." : "Please select a ZIP or RAR archive first.");
        return;
      }
      if (archiveFile.size > 1024 * 1024 * 1024) {
        setError(
          vi
            ? "Tệp nén vượt quá giới hạn tối đa 1 GB. Hãy loại bỏ bớt thư mục media nặng (video/ảnh dung lượng lớn) hoặc dùng link GitHub."
            : "Archive exceeds the 1 GB maximum limit. Remove heavy media assets or analyze via GitHub URL."
        );
        return;
      }
      setBusy(true);
      setBusyMsg(vi ? "Đang chuẩn bị tải tệp…" : "Preparing archive upload…");
      const transfer = new AbortController();
      uploadRef.current = transfer;
      try {
        const res = await api.uploadZipRepo(archiveFile, {
          filename: archiveFile.name,
          projectName: projectName.trim() || undefined,
          sourceMode: /\.rar$/i.test(archiveFile.name) ? "rar" : "zip",
          signal: transfer.signal,
          onProgress: (percent) => setBusyMsg(percent === 100
            ? (vi ? "Đã tải xong. Đang lưu tác vụ phân tích…" : "Upload complete. Saving analysis job…")
            : (vi ? `Đang tải tệp · ${percent}%` : `Uploading archive · ${percent}%`)),
        });
        setCreatedId(res.repository_id);
        router.push("/repos/" + res.repository_id + "?job=" + encodeURIComponent(res.job_id));
      } catch (err) {
        setError(transfer.signal.aborted
          ? (vi ? "Đã tạm dừng. Chọn lại cùng tệp để tải tiếp." : "Upload paused. Select the same file to resume.")
          : messageOf(err, locale));
        setBusy(false);
      } finally {
        uploadRef.current = null;
      }
      return;
    }

    if (importMode === "snippet") {
      if (!getToken()) {
        setError(
          vi
            ? "Bạn cần đăng nhập tài khoản trước khi phân tích đoạn mã nguồn."
            : "Please sign in before analyzing a pasted code snippet."
        );
        return;
      }
      if (snippetCode.trim().length < 3) {
        setError(vi ? "Vui lòng dán đoạn mã nguồn vào ô bên trên để phân tích." : "Please paste a code snippet to analyze.");
        return;
      }
      setBusy(true);
      setBusyMsg(vi ? "Đang lập chỉ mục đoạn mã nguồn..." : "Indexing code snippet...");
      try {
        let fname = snippetFilename.trim() || "app";
        if (!fname.includes(".")) {
          const codeLow = snippetCode.toLowerCase();
          if (codeLow.includes("import react") || codeLow.includes("export default") || codeLow.includes("function ")) {
            fname += ".tsx";
          } else if (/\b(create table|select|alter table|insert into)\b/.test(codeLow)) {
            fname += ".sql";
          } else {
            fname += ".py";
          }
        }
        const name = projectName.trim() || fname.replace(/\.[^.]+$/, "") || "code-snippet";
        const encoder = new TextEncoder();
        const zipBlob = buildZipBlob([{ path: fname, data: encoder.encode(snippetCode) }]);
        const res = await api.uploadZipRepo(zipBlob, {
          filename: `${name}.zip`,
          projectName: name,
          sourceMode: "snippet",
        });
        setCreatedId(res.repository_id);
        router.push("/repos/" + res.repository_id + "?job=" + encodeURIComponent(res.job_id));
      } catch (err) {
        setError(messageOf(err, locale));
        setBusy(false);
      }
      return;
    }

    if (!trimmedUrl || !urlValid) return;
    setBusy(true);
    setBusyMsg(vi ? "Đang khởi tạo phân tích kho GitHub..." : t.btnAnalyzing);
    try {
      const targetBranch = branch.trim() || undefined;
      const {repo,job} = await api.importRepo(/^https?:/i.test(trimmedUrl) ? trimmedUrl : "https://github.com/" + trimmedUrl, targetBranch);
      setCreatedId(repo.id);
      router.push("/repos/" + repo.id + "?job=" + encodeURIComponent(job.id));
    } catch (err) {
      setError(messageOf(err, locale));
      setBusy(false);
    }
  }


  const [expanded,setExpanded]=useState(false);
  const [sample,setSample]=useState(false);
  async function trySample(){
    if(busy)return;
    if(!getToken()){setError(vi?"Đăng nhập để lưu dự án mẫu trong thư viện của bạn.":"Sign in to save the sample in your library.");return;}
    setBusy(true);setError("");setBusyMsg(vi?"Đang đọc dự án mẫu…":"Reading sample…");
    try {
      const res=await fetch("/api/sample");
      if(!res.ok)throw new Error(vi?"Máy chủ chưa cấu hình dự án mẫu.":"Sample unavailable.");
      const upload=await api.uploadZipRepo(await res.blob(),{filename:"Lop-hoc.zip",projectName:"Lớp học",sourceMode:"zip"});
      router.push("/repos/"+upload.repository_id+"?job="+encodeURIComponent(upload.job_id));
    }catch(err){setError(messageOf(err,locale));setBusy(false)}
  }
  function runActive(){
    if(archiveFile && importMode==="archive")archiveForm.current?.requestSubmit();
    else if(snippetCode && importMode==="snippet")snippetForm.current?.requestSubmit();
    else if(url)inputRef.current?.form?.requestSubmit();
    else inputRef.current?.focus();
  }
  const archiveForm=useRef<HTMLFormElement>(null),snippetForm=useRef<HTMLFormElement>(null);
  const arrow=(title:string)=><button type="submit" disabled={busy} aria-label={title} title={title}><Icon name="arrow" size={18}/></button>;
  return (
    <>
      <section className="stage" id="analyze">
        <div className="splash wrap">
          <div>
            <h1>{vi?"Hiểu dự án":"Understand projects"}<br/><em>{vi?"từ mã nguồn.":"from source."}</em></h1>
            <p>{vi?"Tìm hiểu dự án làm gì, nên đọc tệp nào trước và cần kiểm tra gì khi sửa mã.":"Learn what the project does, where to start reading and what to check after a change."}</p>
            <div className="actions">
              <button className="btn primary big" disabled={busy} onClick={runActive}>{vi?"Phân tích dự án":"Analyze project"} <Icon name="arrow" size={18}/></button>
              {sample && <button disabled={busy} className="sample" onClick={trySample}><span>›</span> {vi?"Thử dự án mẫu":"Try sample"}</button>}
            </div>
          </div>
          <div className="figure"><Image className="archie" src="/final/Archie.webp" priority unoptimized width={680} height={494} alt="Archie"/></div>
        </div>
        <div className="intake wrap" id="inputs">
          <form data-source="git" onSubmit={e=>analyze(e,"url")} onFocus={()=>setImportMode("url")}>
            <div className="sourceTitle"><label htmlFor="url"><Icon name="github" size={24}/>GitHub</label>{arrow(vi?"Phân tích GitHub":"Analyze GitHub")}</div>
            <div className="inputStack">
              <input id="url" required ref={inputRef} value={url} onChange={e=>setUrl(e.target.value)} autoComplete="off" placeholder="https://github.com/owner/repo"/>
              <label className="branchField"><Icon name="graph" size={16}/><input aria-label="Branch" value={branch} onChange={e=>setBranch(e.target.value)} placeholder={vi?"Nhánh mặc định":"Default branch"}/></label>
            </div>
          </form>
          <form ref={archiveForm} data-source="zip" onSubmit={e=>analyze(e,"archive")}>
            <div className="sourceTitle"><label htmlFor="upload"><Icon name="layers" size={23}/>{vi?"Tệp ZIP / RAR":"ZIP / RAR"}</label>{arrow(vi?"Phân tích tệp":"Analyze archive")}</div>
            <label className="drag" onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();setArchiveFile(e.dataTransfer.files[0]||null);setImportMode("archive")}}>
              <Icon name="folder" size={24}/>
              <span>{archiveFile?.name || (vi?<>Kéo thả tệp hoặc <b>chọn tệp</b></>:"Drop or select archive")}</span>
              <input id="upload" ref={archiveInputRef} type="file" accept=".rar,.zip" onChange={e=>{setArchiveFile(e.target.files?.[0]||null);setImportMode("archive")}}/>
            </label>
          </form>
          <form ref={snippetForm} data-source="text" onSubmit={e=>analyze(e,"snippet")} onFocus={()=>setImportMode("snippet")}>
            <div className="sourceTitle"><label htmlFor="snippet"><Icon name="code" size={24}/>{vi?"Dán mã nguồn":"Paste code"}</label>{arrow(vi?"Phân tích mã":"Analyze code")}</div>
            <div className="sniparea"><textarea id="snippet" spellCheck={false} required value={snippetCode} placeholder={vi?"// Dán đoạn mã của bạn tại đây…":"// Paste code here…"} onChange={e=>setSnippetCode(e.target.value)}/>
            <button type="button" className="tool" aria-expanded={expanded} aria-label={vi?"Mở rộng":"Expand"} onClick={()=>setExpanded(!expanded)}>⤢</button></div>
          </form>
        </div>
        <div className="wrap intake-info">
          {expanded && <textarea aria-label="Code" spellCheck={false} rows={14} value={snippetCode} onChange={e=>setSnippetCode(e.target.value)}/>}
          {(archiveFile||snippetCode||expanded) && <input placeholder={vi?"Tên dự án":"Project name"} value={projectName} onChange={e=>setProjectName(e.target.value)}/>}
          {(snippetCode||expanded) && <input aria-label="Filename" value={snippetFilename} placeholder={vi?"Tên tệp · tự nhận dạng":"Filename · auto"} onChange={e=>setSnippetFilename(e.target.value)}/>}
          {busy && <p role="status">{busyMsg} {uploadRef.current && <button onClick={()=>uploadRef.current?.abort()}>{vi?"Dừng":"Stop"}</button>}</p>}
          {!urlValid && <p role="alert">{vi?"Kiểm tra đường dẫn GitHub.":"Check GitHub URL."}</p>}
          {error && <p role="alert">{error} {!getToken() && <Link href="/login">{vi?"Đăng nhập":"Sign in"}</Link>} {createdId && <Link href={"/repos/"+createdId}>{t.openToRetry}</Link>}</p>}
        </div>
      </section>

      {/* Recent Analyzed Repositories Strip */}
      {recentRepos.length > 0 && (
        <section className="home-recent-band" aria-label={vi ? "Dự án phân tích gần đây" : "Recent analyzed projects"}>
          <div className="home-recent-head">
            <div>
              <h2 style={{ margin: 0, fontSize: 22 }}>
                {vi ? "Dự án phân tích gần đây" : "Recently analyzed repositories"}
              </h2>
              <p className="muted" style={{ margin: "4px 0 0", fontSize: 15 }}>
                {vi
                  ? "Mở lại nhanh các dự án đã lập chỉ mục trong không gian làm việc của bạn."
                  : "Reopen indexed snapshots from your workspace."}
              </p>
            </div>
            <Link href="/library" className="jewel-ghost-btn">
              {vi ? "Xem tất cả" : "View all"} →
            </Link>
          </div>
          <div className="home-recent-grid">
            {recentRepos.map((r) => (
              <Link key={r.id} href={`/repos/${r.id}`} className="home-recent-card">
                <div className="home-recent-meta">
                  <span>{r.owner}</span>
                  <span className="jewel-sb-version-status" style={{ fontSize: 12.5 }}>
                    <span className="jewel-dot" aria-hidden="true" />
                    {r.status === "ready" || r.status === "completed"
                      ? vi
                        ? "Đã phân tích"
                        : "Analyzed"
                      : r.status}
                  </span>
                </div>
                <strong>{r.display_name || r.name}</strong>
                <div className="home-recent-meta">
                  <code>
                    {r.snapshot?.branch || "main"}
                    {r.snapshot?.commit_sha ? ` · ${r.snapshot.commit_sha.slice(0, 7)}` : ""}
                  </code>
                  <span>
                    {r.snapshot ? `${r.snapshot.file_count} ${vi ? "tệp" : "files"}` : vi ? "Đang chờ" : "Pending"}
                  </span>
                </div>
              </Link>
            ))}
          </div>
        </section>
      )}


    </>
  );
}
