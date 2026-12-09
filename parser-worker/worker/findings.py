from __future__ import annotations
import ast
import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass


@dataclass
class FindingDraft:
    kind: str
    severity: str
    title: str
    description: str
    evidence_path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    meta: dict | None = None


def _python_complexity(content: str) -> list[tuple[str, int, int, int]]:
    """Compute conservative branch-based cyclomatic complexity for Python functions."""
    try:
        tree = ast.parse(content)
    except (SyntaxError, ValueError, RecursionError):
        return []
    out: list[tuple[str, int, int, int]] = []
    branch_nodes = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.IfExp)
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        score = 1
        for child in ast.walk(node):
            if isinstance(child, branch_nodes):
                score += 1
            elif isinstance(child, ast.BoolOp):
                score += max(0, len(child.values) - 1)
        if score >= 15:
            out.append((node.name, node.lineno, node.end_lineno or node.lineno, score))
    return out


def build_findings(files, symbols, dependencies) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    norm_blocks: dict[str, list[tuple[str, int, int]]] = defaultdict(list)

    for f in files:
        if f.line_count >= 700:
            findings.append(FindingDraft(
                kind="large_file", severity="medium",
                title=f"Large file (God File candidate): {f.path}",
                description=f"File has {f.line_count} lines. Review whether responsibilities can be split; size alone is not proof of bad design.",
                evidence_path=f.path, line_start=1, line_end=min(f.line_count, 20),
                meta={
                    "line_count": f.line_count,
                    "priority": "P1",
                    "impact": "High cognitive load and merge conflict risk when many features share one file.",
                    "improvement_plan": "Split cohesive responsibilities into dedicated modules while keeping public exports backward-compatible.",
                    "risk": "Circular imports or broken relative imports if callers are not updated.",
                    "recommended_tests": ["Run existing unit/integration tests for callers of this module", "Verify all public symbols remain importable"],
                },
            ))
        if getattr(f, "language", "") == "python" and getattr(f, "content", ""):
            for fn_name, l_start, l_end, score in _python_complexity(f.content)[:5]:
                findings.append(FindingDraft(
                    kind="high_complexity", severity="high" if score >= 25 else "medium",
                    title=f"High cyclomatic complexity ({score}): {f.path}:{fn_name}",
                    description=f"Function `{fn_name}` has estimated cyclomatic complexity {score} (branch/loop count).",
                    evidence_path=f.path, line_start=l_start, line_end=l_end,
                    meta={
                        "symbol": fn_name,
                        "complexity": score,
                        "priority": "P0" if score >= 25 else "P1",
                        "impact": "Complex control flow increases edge-case bugs and reduces testability.",
                        "improvement_plan": "Extract pure helper functions and use early returns to flatten nested branches.",
                        "risk": "Subtle behavior drift if implicit state mutations are reordered.",
                        "recommended_tests": [f"Add unit tests covering all branches of `{fn_name}`", "Verify boundary and error paths"],
                    },
                ))
        # Normalized multi-line block fingerprint for suspicious duplicate detection
        lines = (getattr(f, "content", "") or "").splitlines()
        if 14 <= len(lines) <= 1500:
            for i in range(0, len(lines) - 11, 6):
                block = "\n".join(re.sub(r"\s+", " ", ln.strip()) for ln in lines[i : i + 12] if ln.strip() and not ln.strip().startswith(("#", "//")))
                if len(block) >= 220:
                    h = hashlib.sha256(block.encode("utf-8", errors="replace")).hexdigest()[:16]
                    if len(norm_blocks[h]) < 4:
                        norm_blocks[h].append((f.path, i + 1, min(len(lines), i + 12)))

    dup_count = 0
    for h, locs in norm_blocks.items():
        distinct_files = {p for p, _, _ in locs}
        if len(distinct_files) >= 2:
            p0, s0, e0 = locs[0]
            others = ", ".join(f"{p}:{s}" for p, s, _ in locs[1:3])
            findings.append(FindingDraft(
                kind="suspicious_duplicate", severity="info",
                title=f"Suspicious duplicate block: {p0}:{s0}-{e0}",
                description=f"Normalized 12-line code pattern also appears in {others}. Review whether a shared helper is appropriate.",
                evidence_path=p0, line_start=s0, line_end=e0,
                meta={
                    "occurrences": [{"path": p, "line_start": s, "line_end": e} for p, s, e in locs],
                    "priority": "P2",
                    "impact": "Bug fixes in one copy may be missed in duplicate copies.",
                    "improvement_plan": "Extract a parameterized helper only if both call sites share the same semantic contract.",
                    "risk": "Premature abstraction if the two blocks diverge in future requirements.",
                    "recommended_tests": ["Run tests covering both duplicate locations after extraction"],
                },
            ))
            dup_count += 1
            if dup_count >= 15:
                break

    for sym in symbols:
        size = sym.line_end - sym.line_start + 1
        if size >= 180:
            findings.append(FindingDraft(
                kind="large_symbol", severity="medium",
                title=f"Large {sym.kind} (God Function/Class candidate): {sym.qualified_name}",
                description=f"Symbol spans {size} lines. Consider decomposition after checking cohesion and tests.",
                evidence_path=getattr(sym, "path", None), line_start=sym.line_start, line_end=sym.line_end,
                meta={
                    "symbol": sym.qualified_name,
                    "lines": size,
                    "priority": "P1",
                    "impact": "Hard to reason about, mock, or unit-test in isolation.",
                    "improvement_plan": "Decompose into smaller single-purpose methods or helper functions.",
                    "risk": "Breaking callers if signature or side-effects change.",
                    "recommended_tests": [f"Add regression tests around `{sym.qualified_name}` before refactoring"],
                },
            ))
    degree = Counter(source for source, target in dependencies)
    if degree:
        threshold = max(8, sorted(degree.values())[max(0, int(len(degree) * 0.9) - 1)])
        for path, count in degree.items():
            if count >= threshold:
                findings.append(FindingDraft(
                    kind="high_out_coupling", severity="medium",
                    title=f"High outgoing coupling: {path}",
                    description=f"This file has {count} resolved outgoing dependencies (threshold {threshold}). Review whether it coordinates too many modules.",
                    evidence_path=path, line_start=1, line_end=1,
                    meta={
                        "out_degree": count,
                        "threshold": threshold,
                        "priority": "P1",
                        "impact": "Changes in many downstream modules can cascade into this file.",
                        "improvement_plan": "Introduce clear facade/service boundaries or invert dependencies via interfaces.",
                        "risk": "Over-engineering if the file is intentionally a top-level composition root.",
                        "recommended_tests": ["Run integration tests for routes/entrypoints wired in this file"],
                    },
                ))
    findings.extend(_cycle_findings(dependencies))
    findings.extend(_security_findings(files))
    return findings


_SEC_PATTERNS: list[tuple[str, str, str, re.Pattern[str], str]] = [
    (
        "hardcoded_secret",
        "critical",
        "CWE-798",
        re.compile(
            r"(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:AIza[0-9A-Za-z\-_]{30,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{20,})\b|"
            r"(?i:\b(?:password|passwd|api_key|apikey|client_secret|jwt_secret|auth_secret)\s*[:=]\s*['\"][^'\"\n]{10,}['\"]))"
        ),
        "Move credential to .env / secrets manager and rotate exposed token.",
    ),
    (
        "sql_injection",
        "critical",
        "CWE-89",
        re.compile(r"(?:\.execute\(\s*f['\"]|text\(\s*f['\"][^'\"]*(?:SELECT|INSERT|UPDATE|DELETE|WHERE))", re.IGNORECASE),
        "Use parameterized SQL bindings instead of string interpolation.",
    ),
    (
        "code_command_injection",
        "high",
        "CWE-78",
        re.compile(r"(?:subprocess\.(?:run|Popen|call|check_output)\([^)]*shell\s*=\s*True|\bos\.system\(|\beval\(|\bpickle\.loads?\()"),
        "Avoid shell=True, eval(), and unsafe pickle deserialization on untrusted input.",
    ),
    (
        "xss_unsafe_dom",
        "high",
        "CWE-79",
        re.compile(r"(?:dangerouslySetInnerHTML|\.innerHTML\s*=|\bv-html\s*=|document\.write\()"),
        "Sanitize HTML content (e.g. DOMPurify) or render safe text.",
    ),
]


def _security_findings(files) -> list[FindingDraft]:
    out: list[FindingDraft] = []
    for f in files:
        path = getattr(f, "path", "") or ""
        lower = path.lower()
        if lower.endswith((".md", ".txt", ".rst", ".lock")) or lower.endswith("package-lock.json"):
            continue
        if any(seg in lower.split("/") for seg in ("test", "tests", "__tests__", "fixtures")) or "/test_" in "/" + lower:
            continue
        content = getattr(f, "content", "") or ""
        for idx, line in enumerate(content.splitlines(), start=1):
            if len(line) > 500:
                continue
            for kind, severity, cwe, pat, fix in _SEC_PATTERNS:
                if pat.search(line):
                    if kind == "hardcoded_secret" and any(ph in line.lower() for ph in ("change-me", "your-", "example", "placeholder", "getenv", "environ", "==")):
                        continue
                    out.append(
                        FindingDraft(
                            kind=kind,
                            severity=severity,
                            title=f"[{cwe}] Potential {kind.replace('_', ' ')} at {path}:{idx}",
                            description=f"Static pattern matched `{kind}` at {path}:{idx}.",
                            evidence_path=path,
                            line_start=idx,
                            line_end=idx,
                            meta={
                                "cwe": cwe,
                                "priority": "P0" if severity == "critical" else "P1",
                                "improvement_plan": fix,
                            },
                        )
                    )
                    if len(out) >= 40:
                        return out
    return out


def _cycle_findings(edges: list[tuple[str, str]]) -> list[FindingDraft]:
    graph = defaultdict(list)
    for src, dst in edges:
        graph[src].append(dst)
    findings = []
    visiting, visited = set(), set()
    stack = []
    seen_cycles = set()

    def dfs(node):
        if node in visiting:
            if node in stack:
                idx = stack.index(node)
                cycle = stack[idx:] + [node]
                key = tuple(sorted(set(cycle)))
                if key not in seen_cycles and len(key) > 1:
                    seen_cycles.add(key)
                    findings.append(FindingDraft(
                        kind="dependency_cycle", severity="high",
                        title="Circular dependency detected",
                        description=" -> ".join(cycle),
                        evidence_path=node, line_start=1, line_end=1,
                        meta={
                            "cycle": cycle,
                            "priority": "P0",
                            "impact": "Tightly couples modules, risks import-time errors, and blocks independent testing.",
                            "improvement_plan": "Move shared types/helpers into a lower-level module so dependencies form a DAG.",
                            "risk": "Import order issues during refactor.",
                            "recommended_tests": ["Import each module in isolation in a fresh Python/Node process", "Run full test suite"],
                        },
                    ))
            return
        if node in visited:
            return
        visiting.add(node)
        stack.append(node)
        for nxt in graph.get(node, []):
            dfs(nxt)
        stack.pop()
        visiting.remove(node)
        visited.add(node)

    for n in list(graph):
        dfs(n)
    return findings[:20]
