"use client";

import { useCallback } from "react";
import { api, type Repo, type SourceLocation } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import Icon from "./Icon";
import { ReadView, useRead } from "./WorkspaceUI";

export default function ProjectSummary({ repo, onOpen }: {
  repo: Repo;
  onOpen?: (source: SourceLocation) => void;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const sha = repo.snapshot!.commit_sha;
  const read = useRead(useCallback(() => api.summary(repo.id, locale, sha), [repo.id, locale, sha]));

  function source(path: string, line?: number) {
    const label = line ? `${path}:${line}` : path;
    return onOpen ? (
      <button className="source-ref" type="button" onClick={() => onOpen({ path, line_start: line, commit_sha: sha })}>
        <Icon name="file" size={14} />{label}
      </button>
    ) : <code>{label}</code>;
  }

  return <ReadView read={read}>{data => {
    const features = data.feature_cards ?? [];
    const caps = data.domain_capabilities ?? [];
    const layers = (data.architecture_layers ?? []).filter(layer => layer.count > 0);
    return (
      <div className="project-summary">
        <section className="project-purpose">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10, marginBottom: 10 }}>
            <h2 style={{ margin: 0 }}>{vi ? "Dự án làm về gì?" : "What does this project do?"}</h2>
            {data.app_kind_label && (
              <span className="summary-kind-badge">{data.app_kind_label}</span>
            )}
          </div>
          <p>{data.what_it_does || (vi ? "Chưa đủ dữ liệu để xác định mục đích của dự án." : "The indexed files do not establish this project’s purpose.")}</p>
          {data.purpose_source && <div className="purpose-source">
            <span>{data.ai_generated ? (vi ? "Nguồn tham khảo" : "Source") : (vi ? "Trích nguyên văn từ" : "Excerpt from")}</span>
            {source(data.purpose_source)}
          </div>}
        </section>

        <section>
          <h2>{vi ? "Công nghệ dùng" : "Technologies used"}</h2>
          {data.technologies.length ? <ul className="technology-list">
            {data.technologies.map(tech => <li key={tech}>{tech}</li>)}
          </ul> : <p className="muted">{vi ? "Chưa nhận diện được công nghệ từ các tệp đã đọc." : "No technologies were identified in the indexed files."}</p>}
        </section>

        {caps.length > 0 && (
          <section>
            <h2>{vi ? "Chức năng chính của hệ thống" : "Core System Capabilities"}</h2>
            <ul className="project-features">
              {caps.map(cap => (
                <li key={cap.id}>
                  <div>
                    <strong>{cap.title}</strong>
                    <small>{cap.count} {vi ? "module liên quan" : "related modules"}</small>
                  </div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                    {cap.files.slice(0, 2).map(fp => (
                      <span key={fp}>{source(fp)}</span>
                    ))}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section>
          <h2>{vi ? "Điểm vào & Thành phần nổi bật" : "Entrypoints & Extracted Features"}</h2>
          {features.length ? <ul className="project-features">
            {features.map(f => <li key={f.path + ":" + f.line + ":" + f.title}>
              <div><strong>{f.title}</strong>{f.desc && f.desc !== f.title && <small>{f.desc}</small>}</div>
              {source(f.path, f.line)}
            </li>)}
          </ul> : <p className="muted">{vi ? "Chưa tìm thấy chức năng có bằng chứng trong phiên bản này." : "No features with source evidence were found in this revision."}</p>}
        </section>

        <div className="project-folders">
          <details className="folder-disclosure" open>
            <summary><Icon name="folder" size={18} />{vi ? "Ngôn ngữ lập trình" : "Programming languages"}</summary>
            {data.languages.length ? <ul className="language-list">
              {data.languages.map(l => <li key={l.name}>
                <strong>{l.name}</strong>
                <span>{l.files.toLocaleString(locale)} {vi ? "tệp" : l.files === 1 ? "file" : "files"}{l.percent != null && ` · ${l.percent.toLocaleString(locale)}%`}</span>
                {l.percent != null && <progress aria-label={l.name} value={l.percent} max={100} />}
              </li>)}
            </ul> : <p>{vi ? "Chưa có dữ liệu ngôn ngữ." : "No language data available."}</p>}
          </details>
          <details className="folder-disclosure" open>
            <summary><Icon name="folder" size={18} />{vi ? "Sơ đồ kiến trúc hệ thống" : "System architecture"}</summary>
            {layers.length ? <div className="layer-tree">{layers.map(layer => (
              <details key={layer.id} className="folder-disclosure layer-folder">
                <summary><Icon name="folder" size={15} />{layer.label}<small>{layer.count.toLocaleString(locale)}</small></summary>
                <ul>{layer.samples.map(sample => <li key={sample}>{layer.id === "external" ? sample : source(sample)}</li>)}</ul>
              </details>
            ))}</div> : <p>{vi ? "Chưa nhận diện được các thành phần kiến trúc." : "No architectural components were identified."}</p>}
          </details>
        </div>
      </div>
    );
  }}</ReadView>;
}
