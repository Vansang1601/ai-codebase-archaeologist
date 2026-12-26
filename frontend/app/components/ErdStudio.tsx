"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { api, type ErdPack, type ErdTable, type Repo, type SourceLocation } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import {FullScreen,useCanvasPan,findRoute} from "./CanvasTools";
import Icon from "./Icon";
import { messageOf } from "./WorkspaceUI";

const GROUP_STYLES: Record<string, { border: string; headerBg: string; accent: string; badge: string }> = {
  auth: {
    border: "rgba(16, 185, 129, 0.55)",
    headerBg: "rgba(16, 185, 129, 0.22)",
    accent: "var(--accent)",
    badge: "AUTH",
  },
  core: {
    border: "rgba(34, 211, 238, 0.52)",
    headerBg: "rgba(34, 211, 238, 0.18)",
    accent: "var(--accent)",
    badge: "CORE",
  },
  transaction: {
    border: "rgba(252, 211, 77, 0.55)",
    headerBg: "rgba(245, 158, 11, 0.20)",
    accent: "var(--warn)",
    badge: "BIZ",
  },
  system: {
    border: "rgba(129, 140, 248, 0.50)",
    headerBg: "rgba(99, 102, 241, 0.18)",
    accent: "var(--accent)",
    badge: "SYS",
  },
};

const CARD_W = 296;
const HEADER_H = 44;
const ROW_H = 24;
const MAX_VISIBLE_COLS = 10;
const GAP_X = 88;
const GAP_Y = 48;
const PAD = 36;

interface NodeBox {
  table: ErdTable;
  x: number;
  y: number;
  w: number;
  h: number;
  visibleCols: ErdTable["columns"];
}

export default function ErdStudio({
  repo,
  onOpen,
}: {
  repo: Repo;
  onOpen?: (loc: SourceLocation) => void;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const sha = repo.snapshot?.commit_sha ?? "";
  const svgRef = useRef<SVGSVGElement | null>(null);

  const [data, setData] = useState<ErdPack | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [groupFilter, setGroupFilter] = useState<string>("all");
  const [viewMode, setViewMode] = useState<"diagram" | "mermaid">("diagram");
  const [destination, setDestination] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [picked, setSelectedName] = useState<string | null>(null);
  const [hoveredName, setHoveredName] = useState<string | null>(null);
  const pan=useCanvasPan();
  const [zoom, setZoom] = useState<number>(1);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setData(null);
    setHoveredName(null);
    setSelectedName(null);
    setDestination("");
    setExpanded(false);
    setSearch("");
    setGroupFilter("all");
    setError("");
    api
      .erd(repo.id, locale, sha || undefined)
      .then((res) => {
        if (!alive) return;
        setData(res);
      })
      .catch((err) => {
        if (alive) setError(messageOf(err, locale));
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [repo.id, locale, sha]);

  const candidates = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    return data.tables.filter((t) => {
      if (groupFilter !== "all" && t.group !== groupFilter) return false;
      if (!q) return true;
      return (
        t.name.toLowerCase().includes(q) ||
        t.path.toLowerCase().includes(q) ||
        t.columns.some((c) => c.name.toLowerCase().includes(q))
      );
    });
  }, [data, search, groupFilter]);

  const selectedName = useMemo(() => {
    const exact = search.trim().toLowerCase();
    return candidates.find(t => t.name === picked)?.name
      ?? candidates.find(t => t.name.toLowerCase() === exact)?.name
      ?? candidates[0]?.name ?? null;
  }, [candidates, picked, search]);

  const tableRoute = useMemo(() => {
    if (!selectedName || !destination || !data || selectedName === destination) return [];
    const links = data.relations.flatMap(rel => [
      {source: rel.from_table, target: rel.to_table, kind: rel.cardinality, rel},
      {source: rel.to_table, target: rel.from_table, kind: rel.cardinality, rel},
    ]);
    return findRoute(links, selectedName, destination);
  }, [selectedName, destination, data]);

  const filteredTables = useMemo(() => {
    if (!selectedName || !data) return candidates;
    if (tableRoute.length) {
      const path = new Set([selectedName, ...tableRoute.map(step => step.target)]);
      return data.tables.filter(t => path.has(t.name));
    }
    if (expanded) return candidates;
    const related = new Set([selectedName]);
    for (const edge of data.relations) {
      if (edge.from_table === selectedName) related.add(edge.to_table);
      if (edge.to_table === selectedName) related.add(edge.from_table);
    }
    return data.tables.filter(t => related.has(t.name) && (groupFilter === "all" || t.group === groupFilter));
  }, [expanded, selectedName, data, candidates, groupFilter, tableRoute]);

  function focusTable(name: string) {
    setSelectedName(name);
    setHoveredName(null);
    setSearch("");
    setGroupFilter("all");
  }

  const filteredSet = useMemo(() => new Set(filteredTables.map((t) => t.name)), [filteredTables]);

  const filteredRelations = useMemo(() => {
    if (!data) return [];
    if (tableRoute.length) return tableRoute.map(step => step.rel);
    return data.relations.filter((r) => filteredSet.has(r.from_table) && filteredSet.has(r.to_table));
  }, [data, filteredSet, tableRoute]);

  // Compute balanced grid layout for SVG ERD canvas
  const layout = useMemo(() => {
    const colsPerRow = Math.max(1, Math.ceil(Math.sqrt(filteredTables.length * 1.4)));
    const boxes: NodeBox[] = [];
    const colHeights = new Array(colsPerRow).fill(PAD);

    const endpoints = new Map<string, Set<string>>();
    function include(table: string, column: string) {
      if (!endpoints.has(table)) endpoints.set(table, new Set());
      endpoints.get(table)!.add(column.toLowerCase());
    }
    for (const edge of filteredRelations) {
      include(edge.from_table, edge.from_column);
      include(edge.to_table, edge.to_column);
    }
    const query = search.trim().toLowerCase();
    for (const t of filteredTables) {
      // Place next table into the shortest column for balanced visual flow
      let bestCol = 0;
      for (let c = 1; c < colsPerRow; c++) {
        if (colHeights[c] < colHeights[bestCol]) bestCol = c;
      }
      const visibleCols = t.columns.filter((c, index) =>
        t.name === selectedName || index < MAX_VISIBLE_COLS || c.is_pk ||
        endpoints.get(t.name)?.has(c.name.toLowerCase()) ||
        (query && c.name.toLowerCase().includes(query))
      );
      const extraRow = t.columns.length > visibleCols.length ? 1 : 0;
      const h = HEADER_H + (visibleCols.length + extraRow) * ROW_H + 14;
      const x = PAD + bestCol * (CARD_W + GAP_X);
      const y = colHeights[bestCol];
      boxes.push({ table: t, x, y, w: CARD_W, h, visibleCols });
      colHeights[bestCol] = y + h + GAP_Y;
    }

    const boxByName = new Map(boxes.map((b) => [b.table.name, b]));
    const width = Math.max(680, PAD * 2 + colsPerRow * CARD_W + Math.max(0, colsPerRow - 1) * GAP_X);
    const height = Math.max(360, Math.max(...colHeights, 320) + PAD);
    return { boxes, boxByName, width, height };
  }, [filteredTables, filteredRelations, selectedName, search]);

  const activeName = hoveredName || selectedName;
  const connectedNames = useMemo(() => {
    const s = new Set<string>();
    if (!activeName) return s;
    s.add(activeName);
    for (const r of filteredRelations) {
      if (r.from_table === activeName) s.add(r.to_table);
      if (r.to_table === activeName) s.add(r.from_table);
    }
    return s;
  }, [activeName, filteredRelations]);

  const selectedTable = useMemo(
    () => (data?.tables ?? []).find((t) => t.name === selectedName) ?? null,
    [data, selectedName]
  );

  const selectedParents = useMemo(
    () => (data?.relations ?? []).filter((r) => r.from_table === selectedName),
    [data, selectedName]
  );
  const selectedChildren = useMemo(
    () => (data?.relations ?? []).filter((r) => r.to_table === selectedName),
    [data, selectedName]
  );

  function copyMermaid() {
    if (!data?.mermaid) return;
    navigator.clipboard?.writeText(data.mermaid).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    });
  }

  function downloadSvg() {
    if (!svgRef.current) return;
    const serializer = new XMLSerializer();
    const styles=getComputedStyle(svgRef.current);
    const raw = serializer.serializeToString(svgRef.current).replace(/var\((--[\w-]+)\)/g,(_,name)=>styles.getPropertyValue(name).trim());
    const blob = new Blob([raw], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${repo.name}-erd.svg`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function openTableCode(table: ErdTable) {
    if (!onOpen) return;
    onOpen({
      path: table.path,
      commit_sha: data?.commit_sha || sha,
      line_start: table.line_start || 1,
      line_end: (table.line_start || 1) + 18,
    });
  }

  return (
    <div className="jewel-overview-stack" data-canvas>
      {/* Header & Controls */}
      <section className="jewel-card" style={{ display: "grid", gap: 14 }}>
        <div className="jewel-card-head">
          <div>
            <h2>{vi ? "Cơ sở dữ liệu (ERD)" : "Automated Database Schema (ERD Studio)"}</h2>
            <FullScreen/>
          </div>
          {data && (
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              <span className="jewel-status-pill">
                <span className="jewel-dot" aria-hidden="true" />
                {data.stats.table_count} {vi ? "bảng" : "tables"} · {data.stats.relation_count}{" "}
                {vi ? "quan hệ" : "relations"}
              </span>
            </div>
          )}
        </div>

        {data?.has_schema && (
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", flex: "1 1 320px" }}>
              <select className="lib-select" style={{ maxWidth: "100%" }} aria-label={vi ? "Bảng trung tâm" : "Focus table"}
                value={selectedName ?? ""} onChange={e => focusTable(e.target.value)}>
                {candidates.map(t => <option key={t.name} value={t.name}>{t.name}</option>)}
              </select>
              <button type="button" className="jewel-subtab" aria-pressed={expanded} onClick={() => { setDestination(""); setExpanded(v => !v); }}>
                {expanded ? (vi ? "Bảng liên quan" : "Neighbours") : (vi ? "Toàn cảnh" : "Overview")}
              </button>
              <span role="status">{filteredTables.length}/{data.tables.length} {vi ? "bảng" : "tables"}</span>
              <input
                type="search"
                value={search}
                onChange={(e) => { setSelectedName(null); setSearch(e.target.value); }}
                placeholder={vi ? "Tìm tên bảng hoặc cột..." : "Filter by table or column..."}
                style={{
                  flex: "1 1 200px",
                  maxWidth: 280,
                  padding: "8px 12px",
                  borderRadius: 10,
                  border: "1px solid var(--jewel-border)",
                  background: "var(--jewel-glass-soft)",
                  color: "var(--text)",
                  fontSize: 13.5,
                }}
              />
              <div className="jewel-subtabs" style={{ marginBottom: 0 }}>
                {(
                  [
                    ["all", vi ? "Tất cả" : "All"],
                    ["auth", vi ? "Xác thực" : "Auth"],
                    ["core", vi ? "Thực thể lõi" : "Core"],
                    ["transaction", vi ? "Giao dịch" : "Transactions"],
                    ["system", vi ? "Hệ thống" : "System"],
                  ] as const
                ).map(([k, lbl]) => (
                  <button
                    key={k}
                    type="button"
                    className="jewel-subtab"
                    aria-pressed={groupFilter === k}
                    onClick={() => { setSelectedName(null); setDestination(""); setGroupFilter(k); }}
                    style={{ fontSize: 12.5, padding: "5px 10px" }}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>

            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              <div className="jewel-subtabs" style={{ marginBottom: 0 }}>
                <button
                  type="button"
                  className="jewel-subtab"
                  aria-pressed={viewMode === "diagram"}
                  onClick={() => setViewMode("diagram")}
                  style={{ fontSize: 12.5, padding: "5px 10px" }}
                >
                  {vi ? "Sơ đồ trực quan" : "Visual ERD"}
                </button>
                <button
                  type="button"
                  className="jewel-subtab"
                  aria-pressed={viewMode === "mermaid"}
                  onClick={() => setViewMode("mermaid")}
                  style={{ fontSize: 12.5, padding: "5px 10px" }}
                >
                  Mermaid
                </button>
              </div>
              {viewMode === "diagram" && (
                <>
                  <button
                    type="button"
                    className="jewel-ghost-btn"
                    style={{ padding: "5px 9px", fontSize: 12.5 }}
                    onClick={() => setZoom((z) => Math.max(0.1, Number((z - 0.15).toFixed(2))))}
                    title={vi ? "Thu nhỏ" : "Zoom out"}
                  >
                    −
                  </button>
                  <button
                    type="button"
                    className="jewel-ghost-btn"
                    style={{ padding: "5px 9px", fontSize: 12.5 }}
                    onClick={() => {
                      const area=svgRef.current?.parentElement;
                      if(area)setZoom(Math.min(1,area.clientWidth/layout.width,innerHeight*.72/layout.height));
                    }}
                  >
                    Căn vừa · {Math.round(zoom * 100)}%
                  </button>
                  <button
                    type="button"
                    className="jewel-ghost-btn"
                    style={{ padding: "5px 9px", fontSize: 12.5 }}
                    onClick={() => setZoom((z) => Math.min(3, Number((z + 0.15).toFixed(2))))}
                    title={vi ? "Phóng to" : "Zoom in"}
                  >
                    +
                  </button>
                  <button
                    type="button"
                    className="jewel-ghost-btn"
                    style={{ padding: "5px 11px", fontSize: 12.5 }}
                    onClick={downloadSvg}
                  >
                    {vi ? "Tải ảnh SVG" : "Export SVG"}
                  </button>
                </>
              )}
              <button
                type="button"
                className="jewel-ghost-btn"
                style={{ padding: "5px 11px", fontSize: 12.5, color: "var(--jewel-mint)" }}
                onClick={copyMermaid}
              >
                {copied ? (vi ? "Đã chép Mermaid ✓" : "Copied Mermaid ✓") : vi ? "Chép Mermaid" : "Copy Mermaid"}
              </button>
            </div>
          </div>
        )}
      </section>

      {loading ? (
        <section className="jewel-card">
          <p className="muted" role="status" style={{ margin: 0 }}>
            {vi ? "Đang quét lược đồ cơ sở dữ liệu từ mã nguồn..." : "Scanning database schema from source files..."}
          </p>
        </section>
      ) : error ? (
        <div className="notice error" role="alert">
          {error}
        </div>
      ) : !data?.has_schema ? (
        <section className="jewel-card" style={{ display: "grid", gap: 8 }}>
          <strong style={{ fontSize: 16 }}>
            {vi ? "Không phát hiện lược đồ Cơ sở dữ liệu trong dự án này" : "No Database Schema Detected"}
          </strong>
          <p className="muted" style={{ margin: 0 }}>
            {data?.notice}
          </p>
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
            {vi
              ? "Hệ thống chỉ vẽ ERD khi tìm thấy bằng chứng thực tế trong mã nguồn (.sql CREATE TABLE, SQLAlchemy, Prisma, C# Entity Framework hoặc Java Model) — không tự phỏng đoán bảng."
              : "ERD diagrams are only generated from verified schema definitions (.sql DDL, SQLAlchemy, Prisma, EF Core, or Java models)."}
          </p>
          {!!data?.observed_tables?.length && (
            <>
              <strong>{vi ? "Tên bảng xuất hiện trong truy vấn PHP" : "Table names observed in PHP queries"}</strong>
              <p className="muted" style={{ margin: 0 }}>
                {vi ? "Truy vấn chỉ xác nhận tên được tham chiếu. Cần schema để xác nhận cột, kiểu và quan hệ."
                  : "Queries show the names referenced. Schema evidence is required for columns, types, and relationships."}
              </p>
              {data.observed_tables.map((item) => (
                <button key={item.name} type="button" className="jewel-ghost-btn" disabled={!onOpen}
                  onClick={() => onOpen?.({ path: item.path, commit_sha: data.commit_sha || sha,
                    line_start: item.line_start, line_end: item.line_start })}>
                  <code>{item.name} · {item.path}:{item.line_start}</code>
                </button>
              ))}
            </>
          )}
        </section>
      ) : viewMode === "mermaid" ? (
        <section className="jewel-card" style={{ display: "grid", gap: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
            <strong>{vi ? "Mã Mermaid erDiagram (dán trực tiếp vào báo cáo / GitHub / Notion)" : "Mermaid erDiagram Code"}</strong>
            <button type="button" className="jewel-ghost-btn" onClick={copyMermaid}>
              {copied ? (vi ? "Đã chép ✓" : "Copied ✓") : vi ? "Sao chép mã" : "Copy code"}
            </button>
          </div>
          <pre
            style={{
              margin: 0,
              padding: 16,
              borderRadius: 12,
              background: "var(--bar)",
              border: "1px solid var(--jewel-border)",
              color: "var(--fg)",
              fontSize: 13,
              lineHeight: 1.6,
              overflowX: "auto",
            }}
          >
            {data.mermaid}
          </pre>
        </section>
      ) : (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: selectedTable ? "repeat(auto-fit, minmax(min(340px, 100%), 1fr))" : "minmax(0, 1fr)",
            gap: 16,
            alignItems: "start",
          }}
        >
          {/* Interactive SVG ERD Canvas */}
          <section
            className="jewel-card" {...pan}
            style={{
              padding: 0,
              overflow: "auto",
              maxHeight: "74vh",
              background:
                "radial-gradient(circle at 20% 20%, rgba(16, 185, 129, 0.08), transparent 45%), var(--code)",
            }}
          >
            <svg
              ref={svgRef}
              xmlns="http://www.w3.org/2000/svg"
              width={Math.round(layout.width * zoom)}
              height={Math.round(layout.height * zoom)}
              viewBox={`0 0 ${layout.width} ${layout.height}`}
              style={{ display: "block", marginInline:"auto", maxWidth:"none",cursor:"grab",userSelect:"none" }}
            >
              <defs>
                <pattern id="erd-dot-grid" width="24" height="24" patternUnits="userSpaceOnUse">
                  <circle cx="2" cy="2" r="1" fill="rgba(46, 229, 157, 0.14)" />
                </pattern>
                <marker id="erd-many" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="9" markerHeight="9" orient="auto-start-reverse">
                  <path d="M 0 6 L 10 1 M 0 6 L 10 6 M 0 6 L 10 11" stroke="var(--accent)" strokeWidth="1.5" fill="none" />
                </marker>
                <marker id="erd-one" viewBox="0 0 10 12" refX="5" refY="6" markerWidth="8" markerHeight="9" orient="auto">
                  <path d="M 4 1 L 4 11 M 7 1 L 7 11" stroke="var(--accent)" strokeWidth="1.5" fill="none" />
                </marker>
              </defs>

              <rect width={layout.width} height={layout.height} fill="url(#erd-dot-grid)" />

              {/* Relationship Curves */}
              {filteredRelations.map((rel) => {
                const fromBox = layout.boxByName.get(rel.from_table);
                const toBox = layout.boxByName.get(rel.to_table);
                if (!fromBox || !toBox) return null;

                const isHighlighted = !activeName || rel.from_table === activeName || rel.to_table === activeName;
                const fromColIdx = fromBox.visibleCols.findIndex((c) => c.name.toLowerCase() === rel.from_column.toLowerCase());
                const y1 = fromBox.y + HEADER_H + (fromColIdx >= 0 ? fromColIdx * ROW_H + ROW_H / 2 + 4 : -HEADER_H / 2);
                const toColIdx = toBox.visibleCols.findIndex(c => c.name.toLowerCase() === rel.to_column.toLowerCase());
                const y2 = toBox.y + (toColIdx >= 0 ? HEADER_H + toColIdx * ROW_H + ROW_H / 2 + 4 : HEADER_H / 2);

                const fromOnLeft = fromBox.x < toBox.x;
                const sameCol = fromBox.x === toBox.x;
                const x1 = sameCol ? fromBox.x + fromBox.w : fromOnLeft ? fromBox.x + fromBox.w : fromBox.x;
                const x2 = sameCol ? toBox.x + toBox.w : fromOnLeft ? toBox.x : toBox.x + toBox.w;
                const dx = sameCol ? 54 : Math.max(48, Math.abs(x2 - x1) * 0.45);
                const cx1 = sameCol ? x1 + dx : fromOnLeft ? x1 + dx : x1 - dx;
                const cx2 = sameCol ? x2 + dx : fromOnLeft ? x2 - dx : x2 + dx;
                const pathD = `M ${x1} ${y1} C ${cx1} ${y1}, ${cx2} ${y2}, ${x2} ${y2}`;

                return (
                  <g key={rel.id} opacity={isHighlighted ? 0.95 : 0.16} style={{ transition: "opacity 160ms ease" }}>
                    <path
                      d={pathD}
                      fill="none"
                      stroke={isHighlighted && activeName ? "var(--accent)" : "rgba(46, 229, 157, 0.55)"}
                      strokeWidth={isHighlighted && activeName ? 2.2 : 1.5}
                      strokeDasharray={rel.evidence_type === "inferred" ? "6 4" : undefined}
                        markerStart={rel.cardinality === "1:1" ? "url(#erd-one)" : "url(#erd-many)"}
                      markerEnd="url(#erd-one)"
                    />
                  </g>
                );
              })}

              {/* Table Entity Cards */}
              {layout.boxes.map((box) => {
                const st = GROUP_STYLES[box.table.group] || GROUP_STYLES.core;
                const isSelected = box.table.name === selectedName;
                const isDimmed = Boolean(activeName && !connectedNames.has(box.table.name));
                return (
                  <g
                    key={box.table.name}
                    transform={`translate(${box.x}, ${box.y})`}
                    opacity={isDimmed ? 0.28 : 1}
                    style={{ cursor: "pointer", transition: "opacity 160ms ease" }}
                    onMouseEnter={() => setHoveredName(box.table.name)}
                    onMouseLeave={() => setHoveredName(null)}
                    onClick={() => focusTable(box.table.name)}
                    onDoubleClick={()=>openTableCode(box.table)}
                    role="button" tabIndex={0} aria-label={box.table.name}
                    onKeyDown={event=>{if(event.key==="Enter")openTableCode(box.table); if(event.key===" "){event.preventDefault();focusTable(box.table.name)}}}
                  >
                    <rect
                      width={box.w}
                      height={box.h}
                      rx={12}
                      fill="var(--pane)"
                      stroke={isSelected ? "var(--accent)" : st.border}
                      strokeWidth={isSelected ? 2.4 : 1.2}
                    />
                    <path
                      d={`M 0 12 Q 0 0 12 0 L ${box.w - 12} 0 Q ${box.w} 0 ${box.w} 12 L ${box.w} ${HEADER_H} L 0 ${HEADER_H} Z`}
                      fill={st.headerBg}
                    />
                    <text
                      x={12}
                      y={27}
                      fill="var(--fg)"
                      fontSize="13.5"
                      fontWeight="700"
                      fontFamily="Be Vietnam Pro, Inter, sans-serif"
                    >
                      {box.table.name.length > 20 ? box.table.name.slice(0, 19) + "…" : box.table.name}
                    </text>
                    <rect x={box.w - 58} y={13} width={46} height={18} rx={6} fill="var(--pane)" />
                    <text
                      x={box.w - 35}
                      y={26}
                      textAnchor="middle"
                      fill={st.accent}
                      fontSize="9.5"
                      fontWeight="700"
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {st.badge}
                    </text>

                    {box.visibleCols.map((col, idx) => {
                      const cy = HEADER_H + 18 + idx * ROW_H;
                      return (
                        <g key={col.name} onClick={event=>{
                          if (!col.line_start) return;
                          event.stopPropagation();
                          onOpen?.({path:box.table.path,commit_sha:sha,line_start:col.line_start,line_end:col.line_start});
                        }}><title>{col.name} · {col.type}</title>
                          {col.is_pk && (
                            <text x={11} y={cy} fill="var(--warn)" fontSize="10" fontWeight="700" fontFamily="JetBrains Mono, monospace">
                              PK
                            </text>
                          )}
                          {!col.is_pk && col.is_fk && (
                            <text x={11} y={cy} fill="var(--accent)" fontSize="10" fontWeight="700" fontFamily="JetBrains Mono, monospace">
                              FK
                            </text>
                          )}
                          <text
                            x={col.is_pk || col.is_fk ? 34 : 12}
                            y={cy}
                            fill={col.is_pk ? "var(--warn)" : col.is_fk ? "var(--accent)" : "var(--fg)"}
                            fontSize="12"
                            fontFamily="JetBrains Mono, monospace"
                          >
                            {col.name.length > 17 ? col.name.slice(0, 16) + "…" : col.name}
                          </text>
                          <text
                            x={box.w - 11}
                            y={cy}
                            textAnchor="end"
                            fill="var(--muted)"
                            fontSize="10.5"
                            fontFamily="JetBrains Mono, monospace"
                          >
                            {(col.type || "").slice(0, 11)}
                          </text>
                        </g>
                      );
                    })}

                    {box.table.columns.length > box.visibleCols.length && (
                      <text
                        x={12}
                        y={HEADER_H + 18 + box.visibleCols.length * ROW_H}
                        fill="var(--muted)"
                        fontSize="11"
                        fontFamily="Be Vietnam Pro, sans-serif"
                      >
                        +{box.table.columns.length - box.visibleCols.length} {vi ? "cột khác..." : "more columns..."}
                      </text>
                    )}
                  </g>
                );
              })}
            </svg>
          </section>

          {/* Table Detail & Impact Inspector */}
          {selectedTable && (
            <aside className="jewel-card" style={{ display: "grid", gap: 14, padding: 18 }}>
              <div style={{ display: "grid", gap: 6 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <span className="jewel-tech-chip" style={{ fontSize: 11.5 }}>
                    {selectedTable.group_label} · {selectedTable.source_kind}
                  </span>
                  <span className="muted" style={{ fontSize: 12 }}>
                    {selectedTable.columns.length} {vi ? "cột" : "cols"}
                  </span>
                </div>
                <h3 style={{ margin: 0, fontSize: 20, color: "var(--jewel-mint)", wordBreak: "break-word" }}>
                  {selectedTable.name}
                </h3>
                <code className="muted" style={{ fontSize: 12, wordBreak: "break-all" }}>
                  {selectedTable.path}:{selectedTable.line_start}
                </code>
                {onOpen && (
                  <button
                    type="button"
                    className="jewel-ghost-btn"
                    style={{ justifySelf: "start", marginTop: 4, color: "var(--jewel-mint)" }}
                    onClick={() => openTableCode(selectedTable)}
                  >
                    <Icon name="code" size={14} />
                    <span>{vi ? "Mở dòng code định nghĩa ↗" : "Open schema source ↗"}</span>
                  </button>
                )}
              </div>

              <details>
                <summary>{vi ? "Tìm đường giữa hai bảng" : "Find a table path"}</summary>
                <select className="lib-select" value={destination} style={{maxWidth:"100%"}}
                  aria-label={vi ? "Bảng đích" : "Target table"} onChange={e => setDestination(e.target.value)}>
                  <option value="">{vi ? "Chọn bảng đích" : "Choose destination"}</option>
                  {data.tables.map(t => <option key={t.name} value={t.name}>{t.name}</option>)}
                </select>
                {destination && <div role="status" style={{overflowWrap:"anywhere"}}>
                  {destination === selectedName ? (vi ? "Hai bảng trùng nhau." : "Same table.")
                    : !tableRoute.length ? (vi ? "Chưa tìm thấy liên kết trong lược đồ này." : "No path in this schema.")
                    : <ol>{tableRoute.map(({rel}) => <li key={rel.id}>
                      <code>{rel.from_table}.{rel.from_column} → {rel.to_table}.{rel.to_column}</code>
                      <div>{rel.cardinality} · {rel.evidence_type === "inferred"
                        ? (vi ? "Suy luận" : "Inferred") : rel.evidence_type === "declared"
                        ? (vi ? "Khai báo" : "Declared") : (vi ? "Chưa xác định" : "Unverified")}</div>
                      {onOpen && rel.path && rel.line_start > 0 &&
                        <button type="button" className="quiet small" onClick={() => onOpen({
                          path: rel.path, commit_sha: data.commit_sha || sha, line_start: rel.line_start, line_end: rel.line_start
                        })}>{rel.path}:{rel.line_start}</button>}
                    </li>)}</ol>}
                </div>}
              </details>
              {/* Columns */}
              <div style={{ display: "grid", gap: 6 }}>
                <strong style={{ fontSize: 13.5 }}>{vi ? "Danh sách cột" : "Columns"}</strong>
                <div style={{ display: "grid", gap: 4, maxHeight: 210, overflowY: "auto" }}>
                  {selectedTable.columns.map((c) => (
                    <div
                      key={c.name}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: 8,
                        padding: "5px 8px",
                        borderRadius: 7,
                        background: "rgba(255,255,255,0.03)",
                        fontSize: 12.5,
                      }}
                    >
                      <span style={{ display: "flex", alignItems: "center", gap: 6, minWidth: 0 }}>
                        {c.is_pk && <strong style={{ color: "var(--warn)", fontSize: 10.5 }}>PK</strong>}
                        {!c.is_pk && c.is_fk && <strong style={{ color: "var(--accent)", fontSize: 10.5 }}>FK</strong>}
                        <button type="button" className="quiet small" onClick={()=>onOpen?.({path:selectedTable.path,commit_sha:sha,line_start:c.line_start||selectedTable.line_start,line_end:c.line_start||selectedTable.line_start})}>{c.name}</button>
                        {c.unique&&<small>UQ</small>}{c.indexed&&<small>IDX</small>}{c.nullable&&<small>NULL</small>}
                      </span>
                      <code className="muted" style={{ fontSize: 11.5, flexShrink: 0 }}>
                        {c.type}
                      </code>
                    </div>
                  ))}
                </div>
              </div>

              {/* Relations Impact */}
              <div style={{ display: "grid", gap: 8 }}>
                <strong style={{ fontSize: 13.5 }}>
                  {vi ? "Quan hệ & Ảnh hưởng dữ liệu" : "Relations & Data Impact"}
                </strong>
                {selectedParents.length > 0 && (
                  <div style={{ display: "grid", gap: 4 }}>
                    <span className="muted" style={{ fontSize: 12 }}>
                      {vi ? "Tham chiếu tới (Bảng cha):" : "References (Parent tables):"}
                    </span>
                    {selectedParents.map((r) => (
                      <button
                        key={r.id}
                        type="button"
                        className="jewel-ghost-btn"
                        style={{ justifyContent: "space-between", fontSize: 12.5, padding: "5px 10px" }}
                        onClick={() => focusTable(r.to_table)}
                      >
                        <code>{r.from_column}</code>
                        <span style={{ color: "var(--jewel-aqua)" }}>
                          → {r.to_table}.{r.to_column} · {r.cardinality} · {r.evidence_type === "inferred"
                            ? (vi ? "Suy luận" : "Inferred") : (vi ? "Khai báo" : "Declared")}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
                {selectedChildren.length > 0 && (
                  <div style={{ display: "grid", gap: 4 }}>
                    <span className="muted" style={{ fontSize: 12 }}>
                      {vi ? "Bảng con phụ thuộc (bị ảnh hưởng khi sửa/xóa):" : "Dependent child tables:"}
                    </span>
                    {selectedChildren.map((r) => (
                      <button
                        key={r.id}
                        type="button"
                        className="jewel-ghost-btn"
                        style={{ justifyContent: "space-between", fontSize: 12.5, padding: "5px 10px" }}
                        onClick={() => focusTable(r.from_table)}
                      >
                        <span style={{ color: "var(--jewel-mint)" }}>{r.from_table}</span>
                        <code>.{r.from_column}</code>
                      </button>
                    ))}
                  </div>
                )}
                {selectedParents.length === 0 && selectedChildren.length === 0 && (
                  <span className="muted" style={{ fontSize: 12.5 }}>
                    {vi
                      ? "Bảng này không có khóa ngoại trực tiếp tới các bảng khác trong phạm vi quét."
                      : "No direct foreign-key links to other tables in this snapshot."}
                  </span>
                )}
              </div>
            </aside>
          )}
        </div>
      )}
    </div>
  );
}
