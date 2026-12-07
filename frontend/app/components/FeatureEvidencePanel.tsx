"use client";
import { useEffect, useMemo, useState } from "react";
import { api, type Repo, type SourceLocation, type FeatureEvidence } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { messageOf } from "./WorkspaceUI";

export default function FeatureEvidencePanel({
  repo,
  onOpen,
}: {
  repo: Repo;
  onOpen?: (source: SourceLocation) => void;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const [data, setData] = useState<FeatureEvidence | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [retry, setRetry] = useState(0);
  const sha = repo.snapshot?.commit_sha;

  useEffect(() => {
    let alive = true;
    setData(null);
    setError("");
    if (!sha) return;
    api.featureEvidence(repo.id, sha).then(
      (x) => {
        if (alive) setData(x);
      },
      (e) => {
        if (alive) setError(messageOf(e, locale));
      }
    );
    return () => {
      alive = false;
    };
  }, [repo.id, sha, locale, retry]);

  const filtered = useMemo(
    () =>
      data?.routes.filter((r) =>
        [r.route, r.handler, r.path, ...r.methods].join(" ").toLowerCase().includes(query.toLowerCase())
      ) ?? [],
    [data, query]
  );

  return (
    <section className="panel arc-feature-evidence">
      <h2>{vi ? "Bản đồ Chức năng & Dẫn chứng (Feature Journey)" : "Feature Journey & API Evidence"}</h2>
      <p className="muted">
        {vi
          ? "Trích xuất tĩnh route Python & JS/TS kèm chuỗi phụ thuộc import đã xác minh. Các tầng suy luận được gắn nhãn riêng; không bịa đặt tầng chưa tìm thấy."
          : "Static Python & JS/TS route extraction with import-resolved dependency hops. Inferred layers are labeled explicitly; unverified layers are omitted."}
      </p>
      {!sha ? (
        <p>{vi ? "Chưa có snapshot" : "No snapshot"}</p>
      ) : error ? (
        <div role="alert" className="notice error">
          {error}{" "}
          <button className="quiet" onClick={() => setRetry((x) => x + 1)}>
            {vi ? "Thử lại" : "Retry"}
          </button>
        </div>
      ) : !data ? (
        <p role="status">{vi ? "Đang tìm bằng chứng…" : "Loading evidence…"}</p>
      ) : (
        <>
          <p>
            <code>{data.commit_sha.slice(0, 12)}</code> · {data.files_scanned}{" "}
            {vi ? "tệp nguồn đã kiểm tra" : "source files inspected"} · {filtered.length}{" "}
            {vi ? "luồng tìm thấy" : "routes"}
          </p>
          <label>
            {vi ? "Tìm API, hàm hoặc tệp" : "Find an API, handler or file"}
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="/api/repos"
            />
          </label>
          {data.truncated && (
            <p className="notice">{vi ? "Kết quả bị giới hạn bởi ngân sách quét." : "Results limited by scan budget."}</p>
          )}
          {!filtered.length ? (
            <p className="notice">
              {vi
                ? "Chưa tìm thấy bằng chứng API phù hợp. Không có nghĩa dự án không có API."
                : "No matching API evidence. This does not prove that the repository has no API."}
            </p>
          ) : (
            <div className="arc-feature-results">
              {filtered.map((r) => (
                <article key={`${r.path}:${r.line_start}:${r.route}`}>
                  <div>
                    <strong>{r.methods.join(" / ") || (vi ? "Chưa xác định method" : "Method unknown")}</strong>{" "}
                    <code>{r.route}</code>
                  </div>
                  <p>
                    {r.handler} · <code>{r.path}</code>
                  </p>
                  {r.journey && r.journey.length > 0 && (
                    <div className="journey-steps" style={{ display: "flex", flexWrap: "wrap", gap: 6, margin: "8px 0" }}>
                      {r.journey.map((step, idx) => (
                        <button
                          key={`${step.stage}-${idx}`}
                          type="button"
                          className="quiet"
                          onClick={() =>
                            onOpen?.({
                              path: step.path,
                              commit_sha: data.commit_sha,
                              line_start: step.line || 1,
                              line_end: step.line || 1,
                            })
                          }
                        >
                          {step.stage}: <code>{step.symbol || step.path.split("/").pop()}</code>{" "}
                          <small>({step.verified === "static_confirmed" ? (vi ? "tĩnh" : "static") : (vi ? "suy luận" : "inferred")})</small>
                        </button>
                      ))}
                    </div>
                  )}
                  <div className="form-actions">
                    <button
                      className="quiet"
                      onClick={() =>
                        onOpen?.({
                          path: r.path,
                          commit_sha: data.commit_sha,
                          line_start: r.line_start,
                          line_end: r.line_end,
                        })
                      }
                    >
                      {vi ? "Mở khai báo API" : "Open route declaration"}
                    </button>
                    <button
                      className="quiet"
                      onClick={() =>
                        onOpen?.({
                          path: r.path,
                          commit_sha: data.commit_sha,
                          line_start: r.handler_line_start,
                          line_end: r.handler_line_end,
                        })
                      }
                    >
                      {vi ? "Mở hàm xử lý" : "Open handler"}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}
