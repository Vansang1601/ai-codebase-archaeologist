from __future__ import annotations
import json
import posixpath
import re
from pathlib import PurePosixPath
from .parser import ImportRef

_TS_JS_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue")
_DEFAULT_ALIAS_ROOTS = ["", "src/", "frontend/", "frontend/src/", "app/"]


def _strip_jsonc(raw: str) -> str:
    no_block = re.sub(r"/\*[\s\S]*?\*/", "", raw or "")
    no_line = re.sub(r"(?m)//.*$", "", no_block)
    return re.sub(r",(\s*[}\]])", r"\1", no_line)


def parse_ts_aliases(files) -> dict[str, list[str]]:
    """Extract TypeScript/JavaScript path aliases from scanned tsconfig.json / jsconfig.json files."""
    aliases: dict[str, list[str]] = {
        "@/": list(_DEFAULT_ALIAS_ROOTS),
        "~/": list(_DEFAULT_ALIAS_ROOTS),
    }
    for f in files:
        path = getattr(f, "path", None) if not isinstance(f, tuple) else f[0]
        content = getattr(f, "content", None) if not isinstance(f, tuple) else f[1]
        if not path or not content:
            continue
        norm = path.replace("\\", "/")
        name = posixpath.basename(norm).lower()
        if name not in ("tsconfig.json", "jsconfig.json"):
            continue
        try:
            cfg = json.loads(_strip_jsonc(content))
        except Exception:
            continue
        if not isinstance(cfg, dict):
            continue
        opts = cfg.get("compilerOptions") or {}
        if not isinstance(opts, dict):
            continue
        cfg_dir = posixpath.dirname(norm)
        base_url = str(opts.get("baseUrl") or ".").strip().strip("/")
        base_prefix = posixpath.normpath(posixpath.join(cfg_dir, base_url)) if cfg_dir else base_url
        if base_prefix == ".":
            base_prefix = ""
        elif base_prefix:
            base_prefix = base_prefix.rstrip("/") + "/"

        paths_map = opts.get("paths") or {}
        if isinstance(paths_map, dict):
            for pattern, targets in paths_map.items():
                if not isinstance(pattern, str) or not isinstance(targets, list):
                    continue
                prefix = pattern.split("*", 1)[0]
                if not prefix:
                    continue
                resolved_roots: list[str] = aliases.setdefault(prefix, [])
                for tgt in targets:
                    if not isinstance(tgt, str):
                        continue
                    tgt_clean = tgt.split("*", 1)[0].lstrip("./")
                    joined = posixpath.normpath(posixpath.join(base_prefix.rstrip("/"), tgt_clean)) if tgt_clean else base_prefix.rstrip("/")
                    joined = "" if joined == "." else joined.rstrip("/") + "/"
                    if joined not in resolved_roots:
                        resolved_roots.insert(0, joined)
    return aliases


def resolve_import(
    source_path: str,
    raw: str,
    available_paths: set[str],
    alias_map: dict[str, list[str]] | None = None,
) -> str | None:
    if not raw:
        return None
    source = PurePosixPath(source_path)

    def find(paths):
        for path in paths:
            norm = posixpath.normpath(path)
            if norm in available_paths and norm != source_path:
                return norm
        return None

    if source.suffix == ".py":
        if raw.startswith("."):
            dots = len(raw) - len(raw.lstrip("."))
            parent = source.parent
            if dots > len(parent.parts) + 1:
                return None
            for _ in range(dots - 1):
                parent = parent.parent
            base = (parent / raw[dots:].replace(".", "/")).as_posix()
            return find([base + ".py", base + "/__init__.py"])
        module = raw.replace(".", "/")
        for root in ("", "src", "backend", "parser-worker"):
            base = posixpath.join(root, module)
            match = find([base + ".py", base + "/__init__.py"])
            if match:
                return match
        hits = sorted(
            p
            for p in available_paths
            if p != source_path and (p.endswith("/" + module + ".py") or p.endswith("/" + module + "/__init__.py"))
        )
        return hits[0] if len(hits) == 1 else None

    def _js_candidates(base: str) -> list[str]:
        cands = [base] + [base + x for x in _TS_JS_EXTS] + [base + "/index" + x for x in (".ts", ".tsx", ".js", ".jsx")]
        if base.endswith(".js"):
            cands += [base[:-3] + ".ts", base[:-3] + ".tsx"]
        return cands

    if raw.startswith("."):
        base = posixpath.normpath((source.parent / raw).as_posix())
        return find(_js_candidates(base))

    if source.suffix in _TS_JS_EXTS:
        effective_aliases = alias_map or {"@/": _DEFAULT_ALIAS_ROOTS, "~/": _DEFAULT_ALIAS_ROOTS}
        for prefix, roots in effective_aliases.items():
            if raw.startswith(prefix):
                sub = raw[len(prefix):].lstrip("/")
                for root in roots:
                    base = posixpath.normpath(posixpath.join(root.rstrip("/"), sub)) if root else sub
                    match = find(_js_candidates(base))
                    if match:
                        return match

    if source.suffix == ".php":
        cleaned = raw.replace("\\", "/").strip()
        rel_base = posixpath.normpath((source.parent / cleaned.lstrip("/")).as_posix())
        direct = find([
            rel_base,
            rel_base + ".php",
            cleaned.lstrip("/"),
            cleaned.lstrip("/") + ".php",
            "app/" + cleaned.lstrip("/") + ".php",
            "src/" + cleaned.lstrip("/") + ".php",
        ])
        if direct:
            return direct
        # Match PHP PSR-4 / case-insensitive suffix (e.g. App\Models\Product -> Models/Product.php or app/Models/Product.php)
        tail = cleaned.lstrip("/")
        tail_php = tail if tail.lower().endswith(".php") else tail + ".php"
        tail_low = tail_php.lower()
        parts = [p for p in tail_low.split("/") if p]
        for suffix_len in (len(parts), min(2, len(parts)), 1):
            sub_tail = "/" + "/".join(parts[-suffix_len:])
            hits = sorted(
                p for p in available_paths
                if p != source_path and ("/" + p.lower()).endswith(sub_tail)
            )
            if len(hits) == 1:
                return hits[0]

    if source.suffix in (".java", ".cs", ".rb", ".go"):
        cleaned = raw.replace(".", "/").replace("\\", "/").strip("/")
        ext = source.suffix
        tail = "/" + cleaned.lower() + ("" if cleaned.lower().endswith(ext) else ext)
        hits = sorted(
            p for p in available_paths
            if p != source_path and ("/" + p.lower()).endswith(tail)
        )
        if len(hits) == 1:
            return hits[0]
    return None


def build_dependencies(
    source_path: str,
    imports: list[ImportRef],
    available_paths: set[str],
    alias_map: dict[str, list[str]] | None = None,
) -> list[tuple[str, str]]:
    out = []
    seen = set()
    for ref in imports:
        target = resolve_import(source_path, ref.raw, available_paths, alias_map=alias_map)
        if target and target not in seen:
            seen.add(target)
            out.append((target, ref.kind))
    return out

def api_dependencies(files, edges, sha):
    # The API and worker use the same route matcher, with no database imports.
    import sys
    from pathlib import Path
    root = str(Path(__file__).resolve().parents[2])
    if root not in sys.path:
        sys.path.append(root)
    from backend.app.flow_graph import extract_e2e_flows
    graph = extract_e2e_flows([(f.path, f.language, f.content) for f in files], edges, sha)
    for edge in graph["cross_layer_edges"]:
        yield edge["source"], edge["target"], edge["kind"]
