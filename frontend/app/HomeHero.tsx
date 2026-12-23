"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, getToken } from "../lib/api";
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
  const snippetRef = useRef<HTMLTextAreaElement>(null);
  const archiveInputRef = useRef<HTMLInputElement>(null);
  const uploadRef = useRef<AbortController | null>(null);

  const [importMode, setImportMode] = useState<ImportMode>("url");
  const [sourceSelected, setSourceSelected] = useState(false);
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
  const [sample, setSample] = useState(false);
  const [showIntake, setShowIntake] = useState(false);

  useEffect(() => {
    fetch("/api/sample", { method: "HEAD" })
      .then((response) => setSample(response.ok))
      .catch(() => setSample(false));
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
    if (!getToken()) {
      router.push("/login?next=" + encodeURIComponent("/#analyze"));
      return;
    }

    if (importMode === "archive") {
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


  const intakeOpen = showIntake;
  async function trySample(){
    if(busy)return;
    if(!getToken()){router.push("/login?next=" + encodeURIComponent("/#analyze"));return;}
    setBusy(true);setError("");setBusyMsg(vi?"Đang đọc dự án mẫu…":"Reading sample…");
    try {
      const res=await fetch("/api/sample");
      if(!res.ok)throw new Error(vi?"Máy chủ chưa cấu hình dự án mẫu.":"Sample unavailable.");
      const upload=await api.uploadZipRepo(await res.blob(),{filename:"Lop-hoc.zip",projectName:"Lớp học",sourceMode:"zip"});
      router.push("/repos/"+upload.repository_id+"?job="+encodeURIComponent(upload.job_id));
    }catch(err){setError(messageOf(err,locale));setBusy(false)}
  }
  function onHeroAnalyzeClick(){
    if (busy) return;
    if (!getToken()) {
      router.push("/login?next=" + encodeURIComponent("/#analyze"));
      return;
    }
    setError("");
    setSourceSelected(false);
    setShowIntake((open) => !open);
  }
  function chooseSource(mode:ImportMode){
    setImportMode(mode);
    setSourceSelected(true);
    setError("");
    requestAnimationFrame(()=>{
      if(mode==="url") inputRef.current?.focus();
      if(mode==="snippet") snippetRef.current?.focus();
    });
  }
  const archiveForm=useRef<HTMLFormElement>(null),snippetForm=useRef<HTMLFormElement>(null);
  return (
    <>
      <section className={`stage ${showIntake ? "intake-open" : "intake-collapsed"}`} id="analyze">
        <div className="splash wrap">
          <div>
            <h1>{vi?"Hiểu dự án":"Understand projects"}<br/><em>{vi?"từ mã nguồn.":"from source."}</em></h1>
            <p>{vi?"Tìm hiểu dự án làm gì, nên đọc tệp nào trước và cần kiểm tra gì khi sửa mã.":"Learn what the project does, where to start reading and what to check after a change."}</p>
            <div className="actions">
              <button className="btn primary big" disabled={busy} aria-expanded={intakeOpen} aria-controls={showIntake ? "inputs" : undefined} onClick={onHeroAnalyzeClick}>{showIntake ? (vi ? "Đóng lựa chọn" : "Close options") : (vi ? "Phân tích dự án" : "Analyze project")}</button>
              {sample && <button disabled={busy} className="sample" onClick={trySample}>{vi?"Thử dự án mẫu":"Try sample"}</button>}
            </div>
          </div>
          <div className="figure">
            <Image
              className="archie"
              src="/final/Archie.webp"
              priority
              unoptimized
              width={1536}
              height={1024}
              alt={vi ? "Robot Archaeologist đang đọc mã nguồn" : "Archaeologist robot reading source code"}
            />
          </div>
        </div>
        {intakeOpen && (
        <>
        <div className="intake wrap" id="inputs">
          {!sourceSelected ? (
            <div className="intake-options" aria-label={vi ? "Chọn nguồn dự án" : "Choose a project source"}>
              <button type="button" className="intake-option" onClick={()=>chooseSource("url")}>
                <span className="intake-option-icon"><Icon name="github" size={25}/></span>
                <span className="intake-option-copy"><strong>GitHub</strong><small>{vi?"Phân tích repository bằng đường dẫn GitHub":"Analyze a repository from its GitHub URL"}</small></span>
                <span className="intake-option-select">{vi?"Chọn":"Select"}</span>
              </button>
              <button type="button" className="intake-option" onClick={()=>chooseSource("archive")}>
                <span className="intake-option-icon"><Icon name="folder" size={25}/></span>
                <span className="intake-option-copy"><strong>ZIP / RAR</strong><small>{vi?"Tải tệp mã nguồn từ thiết bị của bạn":"Upload a source archive from your device"}</small></span>
                <span className="intake-option-select">{vi?"Chọn":"Select"}</span>
              </button>
              <button type="button" className="intake-option" onClick={()=>chooseSource("snippet")}>
                <span className="intake-option-icon"><Icon name="code" size={25}/></span>
                <span className="intake-option-copy"><strong>{vi?"Dán mã nguồn":"Paste source code"}</strong><small>{vi?"Phân tích nhanh một đoạn mã hoặc tệp đơn":"Quickly inspect a code snippet or single file"}</small></span>
                <span className="intake-option-select">{vi?"Chọn":"Select"}</span>
              </button>
            </div>
          ) : (
            <div className="intake-selected">
              <div className="intake-selected-head">
                <div>
                  <span className="intake-eyebrow">{vi?"NGUỒN MÃ NGUỒN":"SOURCE TYPE"}</span>
                  <strong>{importMode==="url"?"GitHub":importMode==="archive"?"ZIP / RAR":vi?"Dán mã nguồn":"Paste source code"}</strong>
                </div>
                <button type="button" className="intake-back" onClick={()=>setSourceSelected(false)}>{vi?"Đổi nguồn":"Change source"}</button>
              </div>
              {importMode==="url" && (
                <form data-source="git" onSubmit={e=>analyze(e,"url")}>
                  <label htmlFor="url">{vi?"Đường dẫn GitHub":"GitHub repository URL"}</label>
                  <div className="intake-fields">
                    <input id="url" required ref={inputRef} value={url} onChange={e=>setUrl(e.target.value)} autoComplete="off" placeholder="https://github.com/owner/repo"/>
                    <input aria-label={vi?"Nhánh":"Branch"} value={branch} onChange={e=>setBranch(e.target.value)} placeholder={vi?"Nhánh mặc định (không bắt buộc)":"Branch (optional)"}/>
                    <button type="submit" className="intake-submit-btn" disabled={busy}>{busy?(vi?"Đang phân tích…":"Analyzing…"):(vi?"Bắt đầu phân tích":"Start analysis")}</button>
                  </div>
                </form>
              )}
              {importMode==="archive" && (
                <form ref={archiveForm} data-source="zip" onSubmit={e=>analyze(e,"archive")}>
                  <label htmlFor="upload">{vi?"Chọn tệp ZIP hoặc RAR":"Choose a ZIP or RAR archive"}</label>
                  <div className="intake-fields">
                    <label className="drag" onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();setArchiveFile(e.dataTransfer.files[0]||null);setImportMode("archive")}}>
                      <Icon name="folder" size={22}/>
                      <span>{archiveFile?.name || (vi?"Kéo thả tệp hoặc nhấn để chọn":"Drop an archive or click to browse")}</span>
                      <input id="upload" ref={archiveInputRef} type="file" accept=".rar,.zip" onChange={e=>setArchiveFile(e.target.files?.[0]||null)}/>
                    </label>
                    <input aria-label={vi?"Tên dự án":"Project name"} value={projectName} onChange={e=>setProjectName(e.target.value)} placeholder={vi?"Tên dự án (không bắt buộc)":"Project name (optional)"}/>
                    <button type="submit" className="intake-submit-btn" disabled={busy||!archiveFile}>{busy?(vi?"Đang tải lên…":"Uploading…"):(vi?"Bắt đầu phân tích":"Start analysis")}</button>
                  </div>
                </form>
              )}
              {importMode==="snippet" && (
                <form ref={snippetForm} data-source="text" onSubmit={e=>analyze(e,"snippet")}>
                  <label htmlFor="snippet">{vi?"Dán mã nguồn cần phân tích":"Paste source code to analyze"}</label>
                  <textarea id="snippet" ref={snippetRef} spellCheck={false} required value={snippetCode} placeholder={vi?"// Dán đoạn mã của bạn tại đây…":"// Paste code here…"} onChange={e=>setSnippetCode(e.target.value)}/>
                  <div className="intake-fields intake-fields-snippet">
                    <input aria-label={vi?"Tên tệp":"Filename"} value={snippetFilename} placeholder={vi?"Tên tệp · tự nhận dạng":"Filename · auto-detected"} onChange={e=>setSnippetFilename(e.target.value)}/>
                    <input aria-label={vi?"Tên dự án":"Project name"} value={projectName} placeholder={vi?"Tên dự án (không bắt buộc)":"Project name (optional)"} onChange={e=>setProjectName(e.target.value)}/>
                    <button type="submit" className="intake-submit-btn" disabled={busy||snippetCode.trim().length<3}>{busy?(vi?"Đang phân tích…":"Analyzing…"):(vi?"Bắt đầu phân tích":"Start analysis")}</button>
                  </div>
                </form>
              )}
            </div>
          )}
        </div>
        <div className="wrap intake-info">
          {busy && <p role="status">{busyMsg} {uploadRef.current && <button onClick={()=>uploadRef.current?.abort()}>{vi?"Dừng":"Stop"}</button>}</p>}
          {!urlValid && <p role="alert">{vi?"Kiểm tra đường dẫn GitHub.":"Check GitHub URL."}</p>}
          {error && <p role="alert">{error} {!getToken() && <Link href="/login">{vi?"Đăng nhập":"Sign in"}</Link>} {createdId && <Link href={"/repos/"+createdId}>{t.openToRetry}</Link>}</p>}
        </div>
        </>
        )}
      </section>

    </>
  );
}
