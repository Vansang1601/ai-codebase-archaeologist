"use client";
import { useCallback, useId, useMemo, useState } from "react";
import { api, type GraphData, type Repo, type SourceLocation } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import Icon from "./Icon";
import { ReadView, useRead } from "./WorkspaceUI";

const colors = ["#b8dd87", "#89d3bd", "#e6bd86", "#c3acde", "#92bde0", "#dfa69b"];
function folder(path: string) {
  return path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : ".";
}
function dirColor(path: string) {
  const hash = Array.from(folder(path)).reduce((value, ch) => (value * 31 + ch.charCodeAt(0)) >>> 0, 0);
  return colors[hash % colors.length];
}

function layout(
  data: GraphData,
  focus: string,
  depthLimit: number,
  relationFilter: string,
  showAll: boolean,
) {
  const weights = new Map<string, number>();
  const filteredEdges = relationFilter === "all"
    ? data.edges
    : data.edges.filter((e) => e.kind.toLowerCase().includes(relationFilter));
  for (const e of filteredEdges) for (const p of [e.source, e.target]) weights.set(p, (weights.get(p) || 0) + 1);
  const ranked = [...data.nodes].sort(
    (a, b) => (weights.get(b.id) || 0) - (weights.get(a.id) || 0) || a.id.localeCompare(b.id),
  );
  const center = focus || ranked[0]?.id || data.all_paths[0];
  const ids = new Set<string>(center ? [center] : []);

  if (showAll) {
    for (const n of ranked.slice(0, 60)) ids.add(n.id);
  } else if (center) {
    let frontier = [center];
    for (let d = 0; d < depthLimit; d++) {
      const next: string[] = [];
      for (const cur of frontier) {
        for (const e of filteredEdges) {
          if (ids.size >= 28) break;
          const nb = e.source === cur ? e.target : e.target === cur ? e.source : null;
          if (nb && !ids.has(nb)) {
            ids.add(nb);
            next.push(nb);
          }
        }
      }
      frontier = next;
    }
  }
  const nodes = [...ids].map((path, i) => {
    const a = i * 2.39996,
      r = Math.sqrt(i / Math.max(1, ids.size - 1));
    return { path, x: 340 + 244 * r * Math.cos(a), y: 157 + 116 * r * Math.sin(a) };
  });
  const byId = new Map(nodes.map((n) => [n.path, n]));
  const edges = filteredEdges
    .filter((e) => byId.has(e.source) && byId.has(e.target))
    .map((e) => ({ ...e, a: byId.get(e.source)!, b: byId.get(e.target)! }));
  // A fixed seed and iteration count keep the layout still as selections change.
  for (let step = 0; step < 70; step++) {
    for (const { a, b } of edges) {
      const dx = b.x - a.x,
        dy = b.y - a.y,
        dist = Math.hypot(dx, dy) || 1,
        k = (0.014 * (dist - 105)) / dist;
      a.x += dx * k;
      a.y += dy * k;
      b.x -= dx * k;
      b.y -= dy * k;
    }
    for (let i = 0; i < nodes.length; i++)
      for (let j = 0; j < i; j++) {
        const a = nodes[i],
          b = nodes[j],
          dx = a.x - b.x,
          dy = a.y - b.y;
        const k = 155 / Math.pow(Math.max(1, Math.hypot(dx * 0.7, dy)), 2.2);
        a.x += dx * k;
        a.y += dy * k;
        b.x -= dx * k;
        b.y -= dy * k;
      }
    for (const n of nodes) {
      n.x = Math.max(48, Math.min(632, n.x));
      n.y = Math.max(25, Math.min(274, n.y));
    }
  }
  return { nodes, edges };
}

function MapView({
  repo,
  data,
  focus,
  locate, onOpen,
}: {
  repo: Repo;
  data: GraphData;
  focus: string;
  locate: (p: string) => void;
  onOpen?: (source: SourceLocation) => void;
}) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const [search, setSearch] = useState(focus),
    [selected, setSelected] = useState(focus),
    [hover, setHover] = useState("");
  const [zoom, setZoom] = useState(1);
  const [depthLimit, setDepthLimit] = useState(1);
  const [relationFilter, setRelationFilter] = useState("all");
  const [showAll, setShowAll] = useState(false);
  const impact = useRead(
    useCallback(
      () => (selected ? api.impact(repo.id, selected, depthLimit, data.snapshot_sha) : Promise.resolve(null)),
      [repo.id, selected, depthLimit, data.snapshot_sha],
    ),
  );
  const select = (path: string) => {
    setSelected(path);
    setSearch(path);
    setShowAll(false);
  };
  const map = useMemo(
    () => layout(data, focus, depthLimit, relationFilter, showAll),
    [data, focus, depthLimit, relationFilter, showAll],
  );
  const activeTarget = selected || focus || map.nodes[0]?.path || "";
  const upstream = data.edges.filter((e) => e.target === activeTarget);
  const downstream = data.edges.filter((e) => e.source === activeTarget);
  const isHeuristic = activeTarget && !/\.(py|ts|tsx|js|jsx|java)$/i.test(activeTarget);
  const result =
    impact.state.status === "ready" && impact.state.data?.target_path === selected ? impact.state.data : null;
  const depths = new Map<string, number>();
  result?.paths.forEach((p) =>
    depths.set(p.affected_path, Math.min(depths.get(p.affected_path) ?? Infinity, p.depth)),
  );
  const active = hover || selected;
  const marker = useId().replace(/:/g, "");
  return (
    <>
      <form
        className="map-search"
        onSubmit={(e) => {
          e.preventDefault();
          const path = search.trim();
          if (data.all_paths.includes(path)) {
            select(path);
            locate(path);
          }
        }}
      >
        <label htmlFor="graph-path">{vi ? "Tìm tệp trên bản đồ" : "Find a file on the map"}</label>
        <div className="line-form">
          <input
            id="graph-path"
            list="graph-paths"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={data.all_paths[0] || "src/app.py"}
          />
          <button className="quiet" disabled={!data.all_paths.includes(search.trim())}>
            {vi ? "Định vị" : "Locate"}
          </button>
        </div>
        <datalist id="graph-paths">
          {data.all_paths.map((path) => (
            <option key={path} value={path} />
          ))}
        </datalist>
      </form>
      <div className="graph-tools">
        <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5 }}>
          {vi ? "Độ sâu:" : "Depth:"}
          <select className="lib-select" value={depthLimit} onChange={(e) => { setDepthLimit(Number(e.target.value)); setShowAll(false); }}>
            <option value={1}>1 {vi ? "cấp (mặc định)" : "hop"}</option>
            <option value={2}>2 {vi ? "cấp" : "hops"}</option>
            <option value={3}>3 {vi ? "cấp" : "hops"}</option>
          </select>
        </label>
        <select className="lib-select" aria-label={vi ? "Loại quan hệ" : "Relation type"} value={relationFilter} onChange={(e) => setRelationFilter(e.target.value)}>
          <option value="all">{vi ? "Mọi quan hệ" : "All relations"}</option>
          <option value="import">import</option>
          <option value="call">{vi ? "gọi hàm" : "call"}</option>
          <option value="api">{vi ? "gọi API" : "API"}</option>
          <option value="db">{vi ? "truy vấn DB" : "DB query"}</option>
        </select>
        <button
          className="quiet small"
          onClick={() => {
            if (!showAll && data.nodes.length > 50 && !confirm(vi ? `Đồ thị có ${data.nodes.length} tệp, hiển thị nhiều có thể khó nhìn. Tiếp tục?` : "Large graph warning. Continue?")) {
              return;
            }
            setShowAll((v) => !v);
          }}
        >
          {showAll ? (vi ? "Thu gọn 1 cấp" : "Focus 1 hop") : (vi ? "Hiện toàn bộ" : "Show all")}
        </button>
        <button className="quiet small" aria-label={vi ? "Thu nhỏ" : "Zoom out"} disabled={zoom<=1} onClick={()=>setZoom(z=>Math.max(1,z-.25))}>−</button>
        <span>{Math.round(zoom*100)}%</span>
        <button className="quiet small" aria-label={vi ? "Phóng to" : "Zoom in"} disabled={zoom>=2.5} onClick={()=>setZoom(z=>Math.min(2.5,z+.25))}>+</button>
        <button className="quiet small" onClick={()=>setZoom(1)}>{vi?"Đặt lại":"Reset"}</button>
        {activeTarget && onOpen && data.all_paths.includes(activeTarget) && (
          <button className="quiet small" onClick={()=>onOpen({path:activeTarget,commit_sha:data.snapshot_sha})}>{vi?"Mở mã nguồn":"Open source"}</button>
        )}
      </div>

      {activeTarget && (
        <div className="dep-locate-bar">
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <strong>{vi ? "Đường đi:" : "Path:"}</strong>
            <span className="mono" style={{ fontSize: 12.5 }}>{activeTarget.split("/").join(" / ")}</span>
            {isHeuristic && <span className="lib-tag-chip">{vi ? "ước đoán (heuristic)" : "heuristic"}</span>}
          </div>
          <div className="dep-branches-grid">
            <div>
              <strong style={{ fontSize: 12, color: "var(--accent)" }}>
                {vi ? `↑ Thượng nguồn (${upstream.length} tệp gọi tới)` : `↑ Upstream (${upstream.length})`}
              </strong>
              <div className="feature-chips" style={{ marginTop: 6 }}>
                {upstream.slice(0, 6).map((e) => (
                  <button key={e.id} type="button" className="feature-chip clickable" onClick={() => { select(e.source); locate(e.source); }}>
                    {e.source.split("/").pop()} ({e.kind})
                  </button>
                ))}
                {upstream.length === 0 && <span className="muted" style={{ fontSize: 12 }}>—</span>}
              </div>
            </div>
            <div>
              <strong style={{ fontSize: 12, color: "var(--accent)" }}>
                {vi ? `↓ Hạ nguồn (${downstream.length} phụ thuộc)` : `↓ Downstream (${downstream.length})`}
              </strong>
              <div className="feature-chips" style={{ marginTop: 6 }}>
                {downstream.slice(0, 6).map((e) => (
                  <button key={e.id} type="button" className="feature-chip clickable" onClick={() => { select(e.target); locate(e.target); }}>
                    {e.target.split("/").pop()} ({e.kind})
                  </button>
                ))}
                {downstream.length === 0 && <span className="muted" style={{ fontSize: 12 }}>—</span>}
              </div>
            </div>
          </div>
        </div>
      )}
      <figure className="dep-figure">
        <svg
          viewBox={`${340-340/zoom} ${153-153/zoom} ${680/zoom} ${306/zoom}`}
          aria-label={vi ? "Bản đồ phụ thuộc tương tác" : "Interactive dependency map"}
        >
          <defs>
            {["edge", "lit"].map((kind) => (
              <marker
                key={kind}
                id={marker + kind}
                markerWidth="5"
                markerHeight="5"
                refX="4"
                refY="2.5"
                orient="auto"
              >
                <path fill={kind === "lit" ? "#ffd58d" : "#99a99c"} d="M0 0 5 2.5 0 5Z" />
              </marker>
            ))}
          </defs>
          {map.edges.map((e) => {
            const dx = e.b.x - e.a.x,
              dy = e.b.y - e.a.y,
              dist = Math.hypot(dx, dy) || 1;
            const cx = (e.a.x + e.b.x) / 2 - dy * 0.12,
              cy = (e.a.y + e.b.y) / 2 + dx * 0.12;
            const kind = active && [e.source, e.target].includes(active) ? "lit" : "edge";
            return (
              <path
                key={e.id}
                className={"dep-edge " + kind}
                markerEnd={`url(#${marker + kind})`}
                d={`M${e.a.x + (dx * 7) / dist} ${e.a.y + (dy * 7) / dist} Q${cx} ${cy} ${e.b.x - (dx * 10) / dist} ${e.b.y - (dy * 10) / dist}`}
              />
            );
          })}
          {map.nodes.map((n, i) => {
            const depth = depths.get(n.path),
              label = n.path.split("/").pop() || n.path;
            return (
              <g
                key={n.path}
                transform={`translate(${n.x} ${n.y})`}
                role="button"
                tabIndex={0}
                aria-label={n.path}
                aria-pressed={selected === n.path}
                onMouseEnter={() => setHover(n.path)}
                onMouseLeave={() => setHover("")}
                onFocus={() => setHover(n.path)}
                onBlur={() => setHover("")}
                onClick={() => select(n.path)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    select(n.path);
                  }
                }}
              >
                <title>{n.path}</title>
                <circle r="15" fill="transparent" />
                {depth !== undefined && n.path !== selected && (
                  <circle
                    key={selected}
                    className="impact-ring"
                    r="12"
                    style={{ animationDelay: depth * 100 + "ms" }}
                  />
                )}
                {selected === n.path && <circle r="13" className="chosen-ring" />}
                <circle r={i === 0 ? 7 : 5} fill={dirColor(n.path)} />
                {(map.nodes.length <= 9 || i < 6 || n.path === active) && (
                  <text y="21" textAnchor="middle">
                    {label.length > 19 ? label.slice(0, 16) + "…" : label}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
        <figcaption>
          <span>
            {vi ? "Đang hiển thị" : "Showing"} {map.nodes.length}/{data.all_paths.length}{" "}
            {vi ? "tệp" : "files"} · {map.edges.length} {vi ? "cạnh" : "edges"}
          </span>
          <code>{active || (vi ? "Chọn một tệp" : "Select a file")}</code>
        </figcaption>
        {map.nodes.length > 0 && (
          <div className="folder-legend">
            {Array.from(new Map(map.nodes.map((n) => [folder(n.path), dirColor(n.path)]))).map(
              ([dir, color]) => (
                <span key={dir}>
                  <i style={{ background: color }} />
                  {dir}
                </span>
              ),
            )}
          </div>
        )}
      </figure>
      {selected && (
        <ReadView read={impact}>
          {() =>
            result && (
              <div className="impact-result" role="status">
                <strong>
                  {result.affected.length} {t.impactAffectedHeading}
                </strong>
                <p>
                  <code>{selected}</code> · {vi ? `tối đa ${depthLimit} bước phụ thuộc` : `up to ${depthLimit} dependency hops`}
                </p>
                {result.affected.length > 0 && (
                  <details>
                    <summary>{vi ? "Xem các tệp bị ảnh hưởng" : "View affected files"}</summary>
                    <ul>
                      {result.affected.map((p) => (
                        <li key={p}>
                          <code>{p}</code>{onOpen && <button className="text-action" onClick={()=>onOpen({path:p,commit_sha:data.snapshot_sha})}>{vi?"Mở tệp":"Open file"}</button>}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
            )
          }
        </ReadView>
      )}
      {data.edges.length ? (
        <details className="edge-detail">
          <summary>
            {t.graphEdgesHeading} ({data.edges.length})
          </summary>
          <ul className="edges">
            {data.edges.map((e) => (
              <li key={e.id}>
                <code>{e.source}</code> → <code>{e.target}</code>
                <small>
                  {e.kind} · {e.evidence_type} · {e.confidence}
                </small>
              </li>
            ))}
          </ul>
        </details>
      ) : (
        <p className="notice">{t.graphEdgesEmpty}</p>
      )}
    </>
  );
}
export default function Graph({ repo, location, onOpen }: { repo: Repo; location?: SourceLocation | null; onOpen?: (source: SourceLocation) => void }) {
  const { t } = useI18n();
  const [focus, setFocus] = useState("");
  const effectiveFocus = focus || (location?.commit_sha === repo.snapshot!.commit_sha ? location.path : "");
  const sha = repo.snapshot!.commit_sha;
  const read = useRead(useCallback(() => api.graph(repo.id, sha, effectiveFocus), [repo.id, sha, effectiveFocus]));
  return (
    <section className="panel dependency-panel">
      <details open className="folder-disclosure">
        <summary><Icon name="graph" size={19} />{t.graphHeading}</summary>
        <p className="muted">{t.graphSubhead}</p>
        <ReadView read={read}>
          {(data) => <MapView key={effectiveFocus} repo={repo} data={data} focus={effectiveFocus} locate={setFocus} onOpen={onOpen} />}
        </ReadView>
      </details>
    </section>
  );
}
