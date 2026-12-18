"use client";

import { useEffect, useState } from "react";
import { api, type FileDetail, type SourceLocation, type SourceView } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { messageOf } from "./WorkspaceUI";

type Mode = "view" | "handler" | "both";

function SourcePane({ repoId, source, label, onOpen }: {
  repoId: string;
  source: SourceLocation;
  label: string;
  onOpen?: (source: SourceLocation) => void;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const [file, setFile] = useState<FileDetail | null>(null);
  const [error, setError] = useState("");
  const [copyStatus, setCopyStatus] = useState("");
  const { path, commit_sha, line_start, line_end } = source;
  useEffect(() => {
    let active = true;
    api.file(repoId, path, commit_sha).then(
      (data) => { if (active) setFile(data); },
      (cause) => { if (active) setError(messageOf(cause, locale)); },
    );
    return () => { active = false; };
  }, [repoId, path, commit_sha, locale]);

  const start = Math.max(1, line_start || 1);
  const codeLines = file?.content.split(/\r?\n/).slice(start - 1, line_end ?? undefined) || [];
  async function copyCode() {
    try {
      await navigator.clipboard.writeText(codeLines.join("\n"));
      setCopyStatus(vi ? "Đã sao chép" : "Copied");
    } catch {
      setCopyStatus(vi ? "Không thể sao chép" : "Could not copy");
    }
  }

  return (
    <section className="source-view-pane" aria-label={label}>
      <header>
        <div><strong>{label}</strong><code>{path}{line_end ? ":" + start + "–" + line_end : ""}</code></div>
        <div className="source-view-actions">
          <button type="button" className="quiet small" disabled={!file} onClick={copyCode}>{vi ? "Sao chép" : "Copy"}</button>
          {onOpen && <button type="button" className="quiet small" onClick={() => onOpen(source)}>{vi ? "Đọc toàn tệp" : "Open full file"}</button>}
        </div>
      </header>
      {copyStatus && <small role="status">{copyStatus}</small>}
      {error ? <p role="alert" className="upgrade-error">{error}</p> : file ? (
        <div tabIndex={0} className="source-view-code" aria-label={path}>
          <pre>{codeLines.map((line, i) => <span className="source-view-line" key={i}><span aria-hidden="true">{start + i}</span>{line || " "}</span>)}</pre>
        </div>
      ) : <p role="status">{vi ? "Đang tải mã nguồn…" : "Loading source…"}</p>}
    </section>
  );
}

export default function SourceViews({ repoId, sha, views, onOpen }: {
  repoId: string;
  sha: string;
  views: SourceView[];
  onOpen?: (source: SourceLocation) => void;
}) {
  const vi = useI18n().locale === "vi";
  const [chosenPath, setChosenPath] = useState("");
  const [handlerIndex, setHandlerIndex] = useState(0);
  const [mode, setMode] = useState<Mode>("both");
  const [split, setSplit] = useState(50);
  const view = views.find(({ path }) => path === chosenPath) ?? views[0];
  if (!view) return <p className="muted">{vi ? "Chưa phát hiện tệp giao diện trong phiên bản này." : "No interface files detected in this version."}</p>;

  const handler = view.handlers[handlerIndex];
  const modes: { value: Mode; label: string }[] = [
    { value: "view", label: vi ? "Giao diện" : "Interface" },
    { value: "handler", label: vi ? "Xử lý" : "Handler" },
    { value: "both", label: vi ? "Xem cả hai" : "View both" },
  ];
  const layout = mode === "both" && handler ? "both" : "single";
  return (
    <section className="source-views" aria-labelledby="source-views-title">
      <header>
        <h3 id="source-views-title">{vi ? "Giao diện (View)" : "Interface files (Views)"} <span>{views.length}</span></h3>
        <p>{vi ? "Chọn tệp giao diện theo đường dẫn gốc để xem mã hiển thị và hàm xử lý đã tìm thấy." : "Select an original interface path to read its source and any linked handlers."}</p>
      </header>
      <div className="source-view-toolbar">
        <label>{vi ? "Đường dẫn giao diện" : "Interface path"}
          <select value={view.path} onChange={(event) => { setChosenPath(event.target.value); setHandlerIndex(0); setMode("view"); }}>
            {views.map((item) => <option key={item.path} value={item.path}>{item.path}</option>)}
          </select>
        </label>
        {view.handlers.length > 0 && <label>{vi ? "Tuyến và hàm xử lý" : "Route and handler"}
          <select value={handlerIndex} onChange={(event) => setHandlerIndex(Number(event.target.value))}>
            {view.handlers.map((item, index) => (
              <option key={index} value={index}>{item.methods.join(", ")} {item.route} · {item.symbol} · {item.path}:{item.line_start}</option>
            ))}
          </select>
        </label>}
      </div>
      <div className="source-view-actions" role="group" aria-label={vi ? "Chế độ đọc mã" : "Source view mode"}>
        {modes.map(({ value, label }) => (
          <button key={value} type="button" className="quiet small" aria-pressed={mode === value}
            disabled={value !== "view" && !handler} onClick={() => setMode(value)}>{label}</button>
        ))}
      </div>
      {!handler && <p className="muted">{vi ? "Chưa tìm được hàm xử lý có tham chiếu đủ rõ." : "No unambiguous handler reference was found."}</p>}
      {handler?.kind === "local_call" && <p className="muted">{vi ? "Liên kết suy luận từ tên mẫu truyền vào hàm cục bộ." : "Link inferred from a template name passed to a local function."}</p>}
      {layout === "both" && <label className="source-view-split">{vi ? "Độ rộng khung giao diện" : "Interface pane width"}
        <input type="range" min={30} max={70} value={split} onChange={(event) => setSplit(Number(event.target.value))} />
      </label>}
      <div className="source-view-grid" data-layout={layout} style={{ "--view-split": split + "fr", "--handler-split": (100 - split) + "fr" } as React.CSSProperties}>
        {mode !== "handler" && <SourcePane key={sha + view.path} repoId={repoId} source={{ path: view.path, commit_sha: sha }} label={modes[0].label} onOpen={onOpen} />}
        {mode !== "view" && handler && <SourcePane key={sha + handler.path + handler.line_start} repoId={repoId}
          source={{ ...handler, commit_sha: sha }} label={modes[1].label} onOpen={onOpen} />}
      </div>
    </section>
  );
}
