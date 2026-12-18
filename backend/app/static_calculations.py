"""Limited, read-only recognition of arithmetic over literal SQL fixture rows.

No SQL engine runs here. Reject unsupported syntax and ambiguous joins.
"""
from collections import Counter
import re

JOIN = re.compile(
    r"\b(?P<a>\w+)\.(?P<amount>\w+)\s*-\s*COUNT\(\s*(?P<b>\w+)\.(?P<count>\w+)\s*\)"
    r"[^;]*?\bFROM\s+(?P<parent>\w+)\s+(?:AS\s+)?(?P=a)\s+LEFT\s+(?:OUTER\s+)?JOIN\s+(?P<child>\w+)\s+(?:AS\s+)?(?P=b)"
    r"\s+ON\s+(?:(?P=a)\.(?P<pk1>\w+)\s*=\s*(?P=b)\.(?P<fk1>\w+)|(?P=b)\.(?P<fk2>\w+)\s*=\s*(?P=a)\.(?P<pk2>\w+))"
    r"\s+GROUP\s+BY\s+(?P=a)\.(?P<gb>\w+)(?:\s*,\s*(?P=a)\.\w+)*"
    r"(?:\s+ORDER\s+BY\s+[^;\"']+?)?\s*(?=[;\"'])", re.I)
NUMBER = re.compile(r"-?\d{1,12}")


def _split_sql_tuple(tuple_body: str) -> list[str]:
    entries: list[str] = []
    buf: list[str] = []
    in_quote = False
    for ch in tuple_body:
        if ch == "'":
            in_quote = not in_quote
            buf.append(ch)
        elif ch == "," and not in_quote:
            entries.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if buf:
        entries.append("".join(buf).strip())
    return entries


def literal_rows(text, table):
    name = re.escape(table)
    ddl = re.search(r'\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?["`\[]?' + name + r'["`\]]?\s*\((.*?)\)\s*;', text, re.I | re.S)
    inserts = list(re.finditer(
        r'\bINSERT\s+INTO\s+["`\[]?' + name + r'["`\]]?\s*(?:\(([^)]+)\)\s*)?VALUES\s+([^;]+);',
        text, re.I | re.S,
    ))
    if not ddl or not inserts:
        return
    ddl_fields = []
    for part in ddl[1].split(","):
        toks = part.strip().split()
        if not toks:
            continue
        head = toks[0].strip('"`[]').lower()
        if head in ("primary", "foreign", "constraint", "unique", "check", "key", "index"):
            continue
        ddl_fields.append(head)
    rows = []
    first_line = None
    last_line = None
    for ins in inserts:
        col_list = [c.strip().strip('"`[]').lower() for c in ins.group(1).split(",") if c.strip()] if ins.group(1) else ddl_fields
        if not col_list:
            return
        ls = text.count("\n", 0, ins.start()) + 1
        le = text.count("\n", 0, ins.end()) + 1
        first_line = ls if first_line is None else min(first_line, ls)
        last_line = le if last_line is None else max(last_line, le)
        raw_vals = ins.group(2).strip()
        for value in re.split(r"\)\s*,\s*\(", raw_vals.removeprefix("(").removesuffix(")")):
            entries = _split_sql_tuple(value)
            if len(entries) != len(col_list) or not all(NUMBER.fullmatch(x) or re.fullmatch(r"'[^']*'|NULL", x, re.I) for x in entries):
                return
            rows.append(dict(zip(col_list, entries)))
            if len(rows) > 2000:
                return
    if not rows or first_line is None or last_line is None:
        return
    return rows, first_line, last_line


def add_calculations(pack, files):
    by_path={p:source for p,_,source in files}
    cache={}
    for flow in pack["flows"]:
        handler=flow["backend"]
        path=handler["path"]
        if path not in cache:
            cache[path]=by_path[path].splitlines()
        body="\n".join(cache[path][handler["line_start"]-1:handler["line_end"]])
        if len(body)>6000 or not re.search(r"-\s*count\(",body,re.I):
            continue
        match=JOIN.search(body)
        if not match:
            continue
        raw_key = {k: (v.lower() if v else "") for k, v in match.groupdict().items()}
        pk = raw_key["pk1"] or raw_key["pk2"]
        fk = raw_key["fk1"] or raw_key["fk2"]
        if not pk or not fk or raw_key["gb"] != pk:
            continue
        key = {
            "a": raw_key["a"],
            "b": raw_key["b"],
            "amount": raw_key["amount"],
            "count": raw_key["count"],
            "parent": raw_key["parent"],
            "child": raw_key["child"],
            "pk": pk,
            "fk": fk,
        }
        sql_paths={m["path"] for m in flow["data_models"] if m["path"].lower().endswith(".sql")}
        if len(sql_paths)!=1:
            continue
        sql=sql_paths.pop()
        text=by_path[sql]
        if len(text)>150000 or re.search(r"\b(?:UPDATE|DELETE|TRIGGER|REPLACE|DROP)\b",text,re.I):
            continue
        parents=literal_rows(text,key["parent"])
        children=literal_rows(text,key["child"])
        if not parents or not children:
            continue
        try:
            counts=Counter(row[key["fk"]] for row in children[0] if row[key["count"]].upper()!="NULL")
            if len({row[key["pk"]] for row in parents[0]})!=len(parents[0]):
                continue
            examples=[]
            for row in parents[0][:12]:
                if not NUMBER.fullmatch(row[key["pk"]]):
                    continue
                item = dict(key=row[key["pk"]], amount=int(row[key["amount"]]), count=counts[row[key["pk"]]])
                lbl = next((v.strip("'") for k_col, v in row.items() if k_col not in (key["pk"], key["amount"]) and v.startswith("'") and len(v) > 2), "")
                if lbl:
                    item["label"] = lbl
                examples.append(item)
        except (KeyError,ValueError):
            continue
        if examples:
            flow["calculation"]={"formula":match["amount"]+" − COUNT("+match["count"]+")",
              "path":sql,"line_start":min(parents[1],children[1]),"line_end":max(parents[2],children[2]),"rows":examples}
    return pack
