"""Static, evidence-first ERD extractor supporting SQL DDL, SQLAlchemy, Prisma, C# EF Core, and Java JPA/models."""
from __future__ import annotations

import re
from typing import Any


def _classify_table_group(name: str) -> tuple[str, str, str]:
    low = name.lower()
    if any(k in low for k in ("user", "auth", "session", "account", "tenant", "role", "permission", "member", "token")):
        return ("auth", "Xác thực & Tài khoản", "Auth & Accounts")
    if any(k in low for k in ("order", "invoice", "payment", "cart", "quotation", "ticket", "stock", "borrow", "loan", "booking", "transaction", "checkout")):
        return ("transaction", "Giao dịch & Nghiệp vụ", "Transactions & Workflows")
    if any(k in low for k in ("log", "audit", "chunk", "finding", "dependency", "metric", "event", "job", "note", "commit", "pull_request")):
        return ("system", "Hệ thống & Truy vết", "System & Telemetry")
    return ("core", "Thực thể Lõi", "Core Entities")


def _clean_ident(raw: str) -> str:
    return raw.strip().strip('`"[]').split(".")[-1].strip('`"[]')


def _normalize_table_key(name: str) -> str:
    low = re.sub(r"[^a-z0-9]", "", name.lower())
    if low.endswith("ies") and len(low) > 4:
        return low[:-3] + "y"
    if low.endswith("s") and not low.endswith("ss") and len(low) > 3:
        return low[:-1]
    return low


def extract_erd_from_files(files: list[Any], lang: str = "vi") -> dict[str, Any]:
    """Extract tables, columns, primary/foreign keys, and Mermaid erDiagram from real CodeFile rows."""
    is_vi = lang != "en"
    tables_by_key: dict[str, dict[str, Any]] = {}
    relations: list[dict[str, Any]] = []
    rel_seen: set[tuple[str, str, str]] = set()

    def _upsert_table(
        name: str,
        source_kind: str,
        path: str,
        line_start: int,
        columns: list[dict[str, Any]],
        priority: int,
    ) -> dict[str, Any]:
        key = _normalize_table_key(name)
        group_id, group_vi, group_en = _classify_table_group(name)
        existing = tables_by_key.get(key)
        if existing:
            # Prefer higher-detail source (SQL DDL / SQLAlchemy / Prisma > EF Core > Java POJO)
            if priority > existing["_priority"]:
                existing["name"] = name
                existing["source_kind"] = source_kind
                existing["path"] = path
                existing["line_start"] = line_start
                existing["_priority"] = priority
            existing_cols = {c["name"].lower(): c for c in existing["columns"]}
            for col in columns:
                ck = col["name"].lower()
                if ck not in existing_cols:
                    existing["columns"].append(col)
                    existing_cols[ck] = col
                else:
                    if col.get("is_pk"):
                        existing_cols[ck]["is_pk"] = True
                    if col.get("is_fk"):
                        existing_cols[ck]["is_fk"] = True
                        if col.get("fk_target"):
                            existing_cols[ck]["fk_target"] = col["fk_target"]
            return existing
        entry = {
            "id": name,
            "name": name,
            "group": group_id,
            "group_label": group_vi if is_vi else group_en,
            "source_kind": source_kind,
            "path": path,
            "line_start": line_start,
            "columns": columns[:24],
            "_priority": priority,
        }
        tables_by_key[key] = entry
        return entry

    def _add_relation(from_table: str, from_col: str, to_table: str, to_col: str, path: str, line_start: int, cardinality: str = "1:N"):
        rk = (_normalize_table_key(from_table), from_col.lower(), _normalize_table_key(to_table))
        if rk in rel_seen or _normalize_table_key(from_table) == _normalize_table_key(to_table):
            return
        rel_seen.add(rk)
        relations.append({
            "id": f"{from_table}.{from_col}->{to_table}.{to_col}",
            "from_table": from_table,
            "from_column": from_col,
            "to_table": to_table,
            "to_column": to_col or "id",
            "cardinality": cardinality,
            "path": path,
            "line_start": line_start,
        })

    # --- 1. SQL DDL (.sql) ---
    create_table_re = re.compile(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([^\s(]+)\s*\(([\s\S]*?)\)\s*;",
        re.I,
    )
    fk_constraint_re = re.compile(
        r"FOREIGN\s+KEY\s*\(([^)]+)\)\s*REFERENCES\s+([^\s(]+)\s*(?:\(([^)]+)\))?",
        re.I,
    )
    inline_ref_re = re.compile(r"REFERENCES\s+([^\s(,]+)\s*(?:\(([^)]+)\))?", re.I)
    pk_constraint_re = re.compile(r"PRIMARY\s+KEY\s*\(([^)]+)\)", re.I)

    for f in files:
        p_low = f.path.lower()
        content = f.content or ""
        if not p_low.endswith(".sql"):
            continue
        for m in create_table_re.finditer(content):
            t_name = _clean_ident(m.group(1))
            body = m.group(2)
            line_start = content[: m.start()].count("\n") + 1
            cols: list[dict[str, Any]] = []
            pk_cols: set[str] = set()
            for pkm in pk_constraint_re.finditer(body):
                for c in pkm.group(1).split(","):
                    pk_cols.add(_clean_ident(c).lower())
            fk_map: dict[str, tuple[str, str]] = {}
            for fkm in fk_constraint_re.finditer(body):
                fc = _clean_ident(fkm.group(1).split(",")[0])
                tt = _clean_ident(fkm.group(2))
                tc = _clean_ident(fkm.group(3).split(",")[0]) if fkm.group(3) else "id"
                fk_map[fc.lower()] = (tt, tc)
                _add_relation(t_name, fc, tt, tc, f.path, line_start)

            for raw_line in body.splitlines():
                ln = re.sub(r"--.*$", "", raw_line).strip().rstrip(",")
                if not ln:
                    continue
                upper = ln.upper()
                if upper.startswith(("PRIMARY KEY", "FOREIGN KEY", "CONSTRAINT", "UNIQUE", "CHECK", "KEY ", "INDEX ")):
                    continue
                parts = ln.split()
                if len(parts) < 2:
                    continue
                col_name = _clean_ident(parts[0])
                if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", col_name):
                    continue
                col_type = parts[1].split("(")[0].upper()
                is_pk = ("PRIMARY KEY" in upper) or (col_name.lower() in pk_cols)
                is_fk = col_name.lower() in fk_map
                fk_target = f"{fk_map[col_name.lower()][0]}.{fk_map[col_name.lower()][1]}" if is_fk else ""
                iref = inline_ref_re.search(ln)
                if iref:
                    tt = _clean_ident(iref.group(1))
                    tc = _clean_ident(iref.group(2)) if iref.group(2) else "id"
                    is_fk = True
                    fk_target = f"{tt}.{tc}"
                    _add_relation(t_name, col_name, tt, tc, f.path, line_start)
                cols.append({
                    "name": col_name,
                    "type": col_type[:24],
                    "is_pk": is_pk,
                    "is_fk": is_fk,
                    "fk_target": fk_target,
                    "nullable": "NOT NULL" not in upper and not is_pk,
                })
            if cols:
                _upsert_table(t_name, "SQL", f.path, line_start, cols, priority=5)

    # --- 2. Python SQLAlchemy (.py) ---
    sa_class_re = re.compile(r"^class\s+([A-Z][A-Za-z0-9_]*)\s*\(([^)]*)\)\s*:", re.M)
    sa_tname_re = re.compile(r"""__tablename__\s*=\s*['"]([^'"]+)['"]""")
    sa_col_re = re.compile(
        r"^\s{2,8}([a-zA-Z_][a-zA-Z0-9_]*)\s*(?::\s*Mapped\[([^\]]+)\])?\s*=\s*(?:mapped_column|Column)\(([^\n]+)",
        re.M,
    )
    sa_fk_re = re.compile(r"""ForeignKey\(\s*['"]([^'"]+)['"]""")

    for f in files:
        p_low = f.path.lower()
        content = f.content or ""
        if not p_low.endswith(".py") or ("__tablename__" not in content and "Column(" not in content):
            continue
        if "/tests/" in f"/{p_low}" or p_low.startswith("tests/"):
            continue
        matches = list(sa_class_re.finditer(content))
        for idx, m in enumerate(matches):
            cls_name = m.group(1)
            start = m.start()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(content)
            block = content[start:end]
            tm = sa_tname_re.search(block)
            if not tm:
                continue
            t_name = tm.group(1)
            line_start = content[:start].count("\n") + 1
            cols = []
            for cm in sa_col_re.finditer(block):
                col_name = cm.group(1)
                mapped_type = (cm.group(2) or "").strip()
                args_txt = cm.group(3)
                is_pk = "primary_key=True" in args_txt
                fkm = sa_fk_re.search(args_txt)
                is_fk = bool(fkm)
                fk_target = ""
                if fkm:
                    raw_ref = fkm.group(1)
                    if "." in raw_ref:
                        tt, tc = raw_ref.split(".", 1)
                    else:
                        tt, tc = raw_ref, "id"
                    fk_target = f"{tt}.{tc}"
                    _add_relation(t_name, col_name, tt, tc, f.path, line_start)
                col_type = mapped_type or args_txt.split(",")[0].split("(")[0].strip() or "TEXT"
                col_type = re.sub(r"Optional\[([^\]]+)\]", r"\1", col_type).replace(" | None", "").strip()[:24]
                cols.append({
                    "name": col_name,
                    "type": col_type,
                    "is_pk": is_pk,
                    "is_fk": is_fk,
                    "fk_target": fk_target,
                    "nullable": ("nullable=True" in args_txt) or ("Optional[" in mapped_type) or ("| None" in mapped_type),
                })
            if cols:
                _upsert_table(t_name, "SQLAlchemy", f.path, line_start, cols, priority=5)

    # --- 3. Prisma (schema.prisma) ---
    prisma_model_re = re.compile(r"model\s+([A-Z][A-Za-z0-9_]*)\s*\{([\s\S]*?)\}")
    prisma_rel_re = re.compile(r"@relation\([^)]*fields:\s*\[([^\]]+)\][^)]*references:\s*\[([^\]]+)\]")
    for f in files:
        if not f.path.lower().endswith(".prisma"):
            continue
        content = f.content or ""
        for m in prisma_model_re.finditer(content):
            t_name = m.group(1)
            body = m.group(2)
            line_start = content[: m.start()].count("\n") + 1
            cols = []
            for raw_ln in body.splitlines():
                ln = raw_ln.strip()
                if not ln or ln.startswith(("//", "@@")):
                    continue
                parts = ln.split()
                if len(parts) < 2:
                    continue
                col_name, col_type = parts[0], parts[1]
                rm = prisma_rel_re.search(ln)
                if rm:
                    fc = rm.group(1).split(",")[0].strip()
                    tc = rm.group(2).split(",")[0].strip()
                    tt = col_type.rstrip("?[]")
                    _add_relation(t_name, fc, tt, tc, f.path, line_start)
                    continue
                if col_type.endswith("[]"):
                    continue
                cols.append({
                    "name": col_name,
                    "type": col_type.rstrip("?")[:24],
                    "is_pk": "@id" in ln,
                    "is_fk": False,
                    "fk_target": "",
                    "nullable": col_type.endswith("?"),
                })
            if cols:
                _upsert_table(t_name, "Prisma", f.path, line_start, cols, priority=5)

    # --- 4. C# Entity Framework Models (Models/*.cs) ---
    cs_class_re = re.compile(r"public\s+(?:partial\s+)?class\s+([A-Z][A-Za-z0-9_]*)\b")
    cs_prop_re = re.compile(r"public\s+(?:virtual\s+)?([A-Za-z0-9_<>?]+)\s+([A-Z][A-Za-z0-9_]*)\s*\{\s*get;")
    cs_nav_candidates: list[tuple[str, str, str, str, int]] = []
    for f in files:
        p_low = f.path.lower()
        if not p_low.endswith(".cs") or not any(k in p_low for k in ("/models/", "/entities/", "/domain/")):
            continue
        if "viewmodel" in p_low or "dto" in p_low or "errorviewmodel" in p_low:
            continue
        content = f.content or ""
        cs_matches = list(cs_class_re.finditer(content))
        for idx_c, m in enumerate(cs_matches):
            cls_name = m.group(1)
            if cls_name.endswith(("ViewModel", "Dto", "DTO", "Request", "Response", "Options", "Config")):
                continue
            line_start = content[: m.start()].count("\n") + 1
            cls_end = cs_matches[idx_c + 1].start() if idx_c + 1 < len(cs_matches) else len(content)
            cols = []
            for pm in cs_prop_re.finditer(content[m.start(): cls_end]):
                ptype = pm.group(1)
                pname = pm.group(2)
                if ptype.startswith(("ICollection<", "List<", "IEnumerable<", "HashSet<")):
                    continue
                is_pk = pname.lower() in ("id", f"{cls_name.lower()}id")
                is_fk = (not is_pk) and pname.endswith("Id") and len(pname) > 2
                fk_target = ""
                if is_fk:
                    target_guess = pname[:-2]
                    cs_nav_candidates.append((cls_name, pname, target_guess, f.path, line_start))
                    fk_target = f"{target_guess}.Id"
                if ptype in ("int", "int?", "long", "long?", "string", "string?", "decimal", "decimal?", "double", "bool", "bool?", "DateTime", "DateTime?", "Guid", "Guid?"):
                    cols.append({
                        "name": pname,
                        "type": ptype.rstrip("?")[:24],
                        "is_pk": is_pk,
                        "is_fk": is_fk,
                        "fk_target": fk_target,
                        "nullable": ptype.endswith("?"),
                    })
            if cols:
                _upsert_table(cls_name, "EF Core", f.path, line_start, cols, priority=3)

    # Resolve C# FK targets only when the target table actually exists in extracted tables
    for from_t, from_c, target_guess, fpath, lstart in cs_nav_candidates:
        tk = _normalize_table_key(target_guess)
        if tk in tables_by_key:
            _add_relation(from_t, from_c, tables_by_key[tk]["name"], "Id", fpath, lstart)

    # --- 5. Java Model / JPA (.java in model/entity) ---
    java_class_re = re.compile(r"public\s+class\s+([A-Z][A-Za-z0-9_]*)\b")
    java_field_re = re.compile(r"private\s+([A-Za-z0-9_<>]+)\s+([a-zA-Z_][A-Za-z0-9_]*)\s*[;=]")
    java_fk_candidates: list[tuple[str, str, str, str, int]] = []
    for f in files:
        p_low = f.path.lower()
        if not p_low.endswith(".java") or not any(k in p_low for k in ("/model/", "/models/", "/entity/", "/entities/")):
            continue
        content = f.content or ""
        m = java_class_re.search(content)
        if not m:
            continue
        cls_name = m.group(1)
        line_start = content[: m.start()].count("\n") + 1
        cols = []
        for fm in java_field_re.finditer(content):
            ftype, fname = fm.group(1), fm.group(2)
            is_pk = fname.lower() in ("id", f"{cls_name.lower()}id")
            is_fk = (not is_pk) and (fname.endswith("Id") or fname.endswith("_id")) and len(fname) > 2
            fk_target = ""
            if is_fk:
                tg = fname[:-2] if fname.endswith("Id") else fname[:-3]
                java_fk_candidates.append((cls_name, fname, tg, f.path, line_start))
                fk_target = f"{tg}.id"
            cols.append({
                "name": fname,
                "type": ftype[:24],
                "is_pk": is_pk,
                "is_fk": is_fk,
                "fk_target": fk_target,
                "nullable": not is_pk,
            })
        if cols:
            _upsert_table(cls_name, "Java Model", f.path, line_start, cols, priority=2)

    for from_t, from_c, target_guess, fpath, lstart in java_fk_candidates:
        tk = _normalize_table_key(target_guess)
        if tk in tables_by_key:
            _add_relation(from_t, from_c, tables_by_key[tk]["name"], "id", fpath, lstart)

    # Normalize relation table names to canonical table names & filter out dangling targets not in tables
    canonical_relations: list[dict[str, Any]] = []
    degree_map: dict[str, int] = {k: 0 for k in tables_by_key}
    for rel in relations:
        fk_from = _normalize_table_key(rel["from_table"])
        fk_to = _normalize_table_key(rel["to_table"])
        if fk_from in tables_by_key and fk_to in tables_by_key:
            rel["from_table"] = tables_by_key[fk_from]["name"]
            rel["to_table"] = tables_by_key[fk_to]["name"]
            canonical_relations.append(rel)
            degree_map[fk_from] = degree_map.get(fk_from, 0) + 1
            degree_map[fk_to] = degree_map.get(fk_to, 0) + 1

    # Sort tables by relation degree (most connected hub tables first)
    tables_out = []
    for k, t in sorted(tables_by_key.items(), key=lambda kv: (-degree_map.get(kv[0], 0), kv[1]["name"].lower())):
        item = {key: val for key, val in t.items() if not key.startswith("_")}
        item["degree"] = degree_map.get(k, 0)
        tables_out.append(item)

    # Build valid Mermaid erDiagram
    mermaid_lines = ["erDiagram"]
    for t in tables_out[:30]:
        safe_t = re.sub(r"[^A-Za-z0-9_]", "_", t["name"])
        mermaid_lines.append(f"    {safe_t} {{")
        for c in t["columns"][:12]:
            safe_type = re.sub(r"[^A-Za-z0-9_]", "_", c["type"] or "string")
            safe_col = re.sub(r"[^A-Za-z0-9_]", "_", c["name"])
            tag = " PK" if c["is_pk"] else (" FK" if c["is_fk"] else "")
            mermaid_lines.append(f"        {safe_type} {safe_col}{tag}")
        mermaid_lines.append("    }")
    for rel in canonical_relations[:40]:
        ft = re.sub(r"[^A-Za-z0-9_]", "_", rel["from_table"])
        tt = re.sub(r"[^A-Za-z0-9_]", "_", rel["to_table"])
        fc = re.sub(r"[^A-Za-z0-9_]", "_", rel["from_column"])
        mermaid_lines.append(f'    {tt} ||--o{{ {ft} : "{fc}"')

    source_kinds = sorted({t["source_kind"] for t in tables_out})
    return {
        "has_schema": len(tables_out) > 0,
        "tables": tables_out,
        "relations": canonical_relations,
        "mermaid": "\n".join(mermaid_lines) if tables_out else "",
        "stats": {
            "table_count": len(tables_out),
            "relation_count": len(canonical_relations),
            "source_kinds": source_kinds,
            "isolated_tables": sum(1 for t in tables_out if t["degree"] == 0),
        },
        "notice": (
            (
                f"Đã trích xuất {len(tables_out)} bảng và {len(canonical_relations)} quan hệ khóa ngoại trực tiếp từ mã nguồn ({', '.join(source_kinds)})."
                if tables_out
                else "Không phát hiện định nghĩa bảng cơ sở dữ liệu (.sql, SQLAlchemy, Prisma, EF Core, Java Model) trong snapshot này."
            )
            if is_vi
            else (
                f"Extracted {len(tables_out)} tables and {len(canonical_relations)} foreign-key relations directly from source ({', '.join(source_kinds)})."
                if tables_out
                else "No database schema definitions (.sql, SQLAlchemy, Prisma, EF Core, Java models) were detected in this snapshot."
            )
        ),
    }
