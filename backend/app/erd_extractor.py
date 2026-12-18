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
    return name.casefold()


def _sql_tables(text: str):
    """Find balanced CREATE TABLE bodies, regardless of options after the closing parenthesis."""
    tokens = re.compile(
        r"""--[^\n]*|/\*[\s\S]*?\*/|'(?:\\.|''|[^'\\])*'|"(?:""|[^"])*"|\x60[^\x60]*\x60"""
        r"""|\bCREATE\s+(?:TEMPORARY\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([^\s(]+)\s*\(|[();]""",
        re.I,
    )
    depth = 0
    for token in tokens.finditer(text):
        if token[1]:
            table = _clean_ident(token[1])
            line = text.count("\n", 0, token.start()) + 1
            start = token.end()
            depth = 1
        elif depth and token[0] == "(":
            depth += 1
        elif depth and token[0] == ";":
            depth = 0
        elif depth and token[0] == ")":
            depth -= 1
            if not depth:
                yield table, line, start, text[start:token.start()]


def _sql_definitions(body: str):
    """Split table definitions at commas outside quoted strings and parentheses."""
    depth = 0
    start = 0
    tokens = re.finditer(r"""--[^\n]*|/\*[\s\S]*?\*/|'(?:''|[^'])*'|"(?:""|[^"])*"|`[^`]*`|[(),]""", body)
    for token in tokens:
        value = token.group()
        if value == "(":
            depth += 1
        elif value == ")":
            depth -= 1
        elif value == "," and depth == 0:
            yield start, body[start:token.start()]
            start = token.end()
    yield start, body[start:]


def extract_erd_from_files(files: list[Any], lang: str = "vi") -> dict[str, Any]:
    """Extract tables, columns, primary/foreign keys, and Mermaid erDiagram from real CodeFile rows."""
    is_vi = lang != "en"
    tables_by_key: dict[str, dict[str, Any]] = {}
    relations: list[dict[str, Any]] = []
    rel_seen: set[tuple[str, str, str, str]] = set()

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
            if priority < existing["_priority"]:
                return existing
            if priority > existing["_priority"]:
                existing["columns"] = []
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
            "columns": columns,
            "_priority": priority,
        }
        tables_by_key[key] = entry
        return entry

    def _add_relation(from_table: str, from_col: str, to_table: str, to_col: str, path: str, line_start: int, cardinality: str = "1:N", evidence_type: str = "declared"):
        rk = (_normalize_table_key(from_table), from_col.lower(), _normalize_table_key(to_table), to_col.lower())
        if rk in rel_seen:
            return
        rel_seen.add(rk)
        relations.append({
            "id": f"{from_table}.{from_col}->{to_table}.{to_col}",
            "from_table": from_table,
            "from_column": from_col,
            "to_table": to_table,
            "to_column": to_col,
            "cardinality": cardinality,
            "path": path,
            "line_start": line_start,
            "evidence_type": evidence_type,
        })

    # --- 1. SQL DDL (.sql) ---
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
        for t_name, line_start, body_start, body in _sql_tables(content):
            cols: list[dict[str, Any]] = []
            pk_cols: set[str] = set()
            for pkm in pk_constraint_re.finditer(body):
                for c in pkm.group(1).split(","):
                    pk_cols.add(_clean_ident(c).lower())
            fk_map: dict[str, tuple[str, str]] = {}
            for offset, definition in _sql_definitions(body):
                fkm = fk_constraint_re.match(re.sub(r'^\s*(?:CONSTRAINT\s+\S+\s+)?', '', definition, flags=re.I))
                if not fkm:
                    continue
                from_columns = [_clean_ident(c) for c in fkm.group(1).split(",")]
                to_columns = [_clean_ident(c) for c in fkm.group(3).split(",")] if fkm.group(3) else [""] * len(from_columns)
                tt = _clean_ident(fkm.group(2))
                evidence_line = content.count("\n", 0, body_start + offset) + definition.count("\n", 0, len(definition) - len(definition.lstrip())) + 1
                for fc, tc in zip(from_columns, to_columns):
                    fk_map[fc.lower()] = (tt, tc)
                    _add_relation(t_name, fc, tt, tc, f.path, evidence_line)

            for offset, raw_line in _sql_definitions(body):
                ln = re.sub(r"--[^\n]*|/\*[\s\S]*?\*/", "", raw_line).strip()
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
                col_type = re.split(r"\s+(?=AUTO_INCREMENT|NOT\s+NULL|NULL\b|PRIMARY\b|REFERENCES\b|DEFAULT\b|UNIQUE\b|CHECK\b|CONSTRAINT\b)", ln[len(parts[0]):].strip(), 1, flags=re.I)[0].upper()
                is_pk = ("PRIMARY KEY" in upper) or (col_name.lower() in pk_cols)
                is_fk = col_name.lower() in fk_map
                fk_target = f"{fk_map[col_name.lower()][0]}.{fk_map[col_name.lower()][1]}" if is_fk else ""
                iref = inline_ref_re.search(ln)
                if iref:
                    tt = _clean_ident(iref.group(1))
                    tc = _clean_ident(iref.group(2)) if iref.group(2) else ""
                    is_fk = True
                    fk_target = f"{tt}.{tc}"
                    evidence_line = content.count("\n", 0, body_start + offset) + raw_line.count("\n", 0, len(raw_line) - len(raw_line.lstrip())) + 1
                    _add_relation(t_name, col_name, tt, tc, f.path, evidence_line,
                                  "1:1" if is_pk or re.search(r"\bUNIQUE\b", upper) else "1:N")
                cols.append({
                    "name": col_name,
                    "type": col_type,
                    "is_pk": is_pk,
                    "is_fk": is_fk,
                    "fk_target": fk_target,
                    "nullable": "NOT NULL" not in upper and not is_pk,
                    "unique": bool(re.search(r"\bUNIQUE\b",upper)),
                    "line_start": content.count("\n",0,body_start+offset)+raw_line.count("\n",0,len(raw_line)-len(raw_line.lstrip()))+1,
                })
            if cols:
                _upsert_table(t_name, "SQL", f.path, line_start, cols, priority=5)

    alter_fk = re.compile(
        r"ALTER\s+TABLE\s+(?:ONLY\s+)?([^\s;]+)\s+ADD\s+(?:CONSTRAINT\s+\S+\s+)?"
        + fk_constraint_re.pattern, re.I,
    )
    for f in files:
        if not f.path.casefold().endswith(".sql"):
            continue
        content = f.content or ""
        for match in alter_fk.finditer(content):
            from_table = _clean_ident(match[1])
            table = tables_by_key.get(_normalize_table_key(from_table))
            if not table:
                continue
            fields = [_clean_ident(value) for value in match[2].split(",")]
            target = _clean_ident(match[3])
            references = [_clean_ident(value) for value in match[4].split(",")] if match[4] else [""] * len(fields)
            columns = {col["name"].casefold(): col for col in table["columns"]}
            for field, reference in zip(fields, references):
                column = columns.get(field.casefold())
                if not column:
                    continue
                column.update(is_fk=True, fk_target=f"{target}.{reference}" if reference else target)
                _add_relation(from_table, field, target, reference, f.path, content.count("\n", 0, match.start()) + 1)

    # --- 2. Python SQLAlchemy (.py) ---
    from .orm_schema import schema
    for f in files:
        if not f.path.lower().endswith(".py") or "/tests/" in "/" + f.path.lower():
            continue
        for table, line, columns, refs in schema(f.content or ""):
            _upsert_table(table, "SQLAlchemy", f.path, line, columns, priority=5)
            for field, target, column, ref_line in refs:
                _add_relation(table, field, target, column, f.path, ref_line)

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
                cls_body = content[m.start():cls_end]
                is_fk = (not is_pk and pname.endswith("Id") and len(pname)>2
                         and bool(re.search(r"\b"+re.escape(pname[:-2])+r"\??\s+\w+\s*\{",cls_body)))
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
            _add_relation(from_t, from_c, tables_by_key[tk]["name"], "Id", fpath, lstart, evidence_type="inferred")

    # --- 5. Java Model / JPA (.java in model/entity) ---
    java_class_re = re.compile(r"public\s+class\s+([A-Z][A-Za-z0-9_]*)\b")
    java_field_re = re.compile(r"private\s+([A-Za-z0-9_<>]+)\s+([a-zA-Z_][A-Za-z0-9_]*)\s*[;=]")
    java_fk_candidates: list[tuple[str, str, str, str, int]] = []
    for f in files:
        p_low = f.path.lower()
        if not p_low.endswith(".java") or not any(k in p_low for k in ("/model/", "/models/", "/entity/", "/entities/")):
            continue
        content = f.content or ""
        if not re.search(r"@(?:Entity|Table)\b", content):
            continue
        m = java_class_re.search(content)
        if not m:
            continue
        cls_name = m.group(1)
        line_start = content[: m.start()].count("\n") + 1
        cols = []
        for fm in java_field_re.finditer(content):
            ftype, fname = fm.group(1), fm.group(2)
            is_pk = fname.lower() in ("id", f"{cls_name.lower()}id")
            annotation = content[max(0,fm.start()-300):fm.start()].rsplit(";",1)[-1]
            is_fk = (not is_pk and bool(re.search(r"@(?:ManyToOne|OneToOne)\b",annotation))
                     and bool(re.fullmatch(r"[A-Z]\w+",ftype)))
            fk_target = ""
            if is_fk:
                tg = ftype
                java_fk_candidates.append((cls_name, fname, tg, f.path, line_start))
                fk_target = f"{tg}.id"
            cols.append({
                "name": fname,
                "line_start": content.count("\n",0,fm.start(2))+1,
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
            _add_relation(from_t, from_c, tables_by_key[tk]["name"], "id", fpath, lstart, evidence_type="inferred")

    # Normalize relation table names to canonical table names & filter out dangling targets not in tables
    canonical_relations: list[dict[str, Any]] = []
    degree_map: dict[str, int] = {k: 0 for k in tables_by_key}
    for rel in relations:
        fk_from = _normalize_table_key(rel["from_table"])
        fk_to = _normalize_table_key(rel["to_table"])
        if fk_from in tables_by_key and fk_to in tables_by_key:
            if not rel["to_column"]:
                primary = [c["name"] for c in tables_by_key[fk_to]["columns"] if c["is_pk"]]
                if len(primary) != 1:
                    continue
                rel["to_column"] = primary[0]
            source_table = tables_by_key[fk_from]
            col = next((c for c in source_table["columns"] if c["name"].lower()==rel["from_column"].lower()),None)
            if col:
                rel["optional"] = col.get("nullable")
                if col.get("unique") or (col.get("is_pk") and sum(bool(c.get("is_pk")) for c in source_table["columns"])==1):
                    rel["cardinality"]="1:1"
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
    for t in tables_out:
        safe_t = re.sub(r"[^A-Za-z0-9_]", "_", t["name"])
        mermaid_lines.append(f"    {safe_t} {{")
        for c in t["columns"]:
            safe_type = re.sub(r"[^A-Za-z0-9_]", "_", c["type"] or "string")
            safe_col = re.sub(r"[^A-Za-z0-9_]", "_", c["name"])
            tag = " PK" if c["is_pk"] else (" FK" if c["is_fk"] else "")
            mermaid_lines.append(f"        {safe_type} {safe_col}{tag}")
        mermaid_lines.append("    }")
    for rel in canonical_relations:
        ft = re.sub(r"[^A-Za-z0-9_]", "_", rel["from_table"])
        tt = re.sub(r"[^A-Za-z0-9_]", "_", rel["to_table"])
        fc = re.sub(r"[^A-Za-z0-9_]", "_", rel["from_column"])
        edge = ("|o" if rel.get("optional") else "||") + ("--o|" if rel["cardinality"] == "1:1" else "--o{")
        mermaid_lines.append(f'    {tt} {edge} {ft} : "{fc}"')

    # SQL query references are useful evidence of access, but cannot prove a PK, FK or column type.
    observed_tables = {}
    php_query = re.compile(r"""['"]\s*(?:SELECT\b[^;'"`]{0,240}?\bFROM|UPDATE|INSERT\s+INTO|DELETE\s+FROM)\s+[`]?([A-Za-z_][\w.]*)""", re.I)
    for file in files:
        if file.path.casefold().endswith((".php",".py",".ts",".js",".java",".cs")):
            source = file.content or ""
            for match in php_query.finditer(source):
                name = match[1]
                if name.casefold() not in observed_tables and len(observed_tables) < 40:
                    observed_tables[name.casefold()] = {
                        "name": name, "path": file.path, "line_start": source.count("\n", 0, match.start(1)) + 1,
                    }
    source_kinds = sorted({t["source_kind"] for t in tables_out})
    return {
        "has_schema": len(tables_out) > 0,
        "tables": tables_out,
        "relations": canonical_relations,
        "observed_tables": list(observed_tables.values()),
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
