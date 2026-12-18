"""Read-only structured tools over files from an already authorized snapshot."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence
from sqlalchemy import select
from sqlalchemy.orm import Session

from .change_planner import impact_paths
from .erd_extractor import extract_erd_from_files
from .file_importance import snapshot_importance
from .models import CodeFile, Dependency, Finding
from .static_features import extract_routes

SECURITY_KINDS = ("hardcoded_secret", "sql_injection", "code_command_injection", "xss_unsafe_dom")

@dataclass(frozen=True)
class ToolFinding:
    task: Literal["database", "api", "impact", "quality", "security", "importance"]
    summary: dict
    locations: tuple[tuple[str, int], ...]


def inspect_snapshot(tasks: tuple[str, ...], files: Sequence[CodeFile], locale: str) -> list[ToolFinding]:
    results = []
    if "database" in tasks:
        schema = extract_erd_from_files(files, lang=locale)
        tables = schema["tables"][:12]
        relations = schema["relations"][:12]
        observed = schema["observed_tables"][:12]
        results.append(ToolFinding("database", {
            "tables": [{key: table[key] for key in ("name", "path", "line_start", "source_kind")} for table in tables],
            "relations": relations,
            "observed_tables": observed,
            "counts": schema["stats"],
        }, tuple((item["path"], item["line_start"]) for item in [*tables, *relations, *observed])[:16]))
    if "api" in tasks:
        routes = [route for file in files for route in extract_routes(file.path, file.content)][:24]
        results.append(ToolFinding("api", {"routes": routes},
                                   tuple((route["path"], route["line_start"]) for route in routes)))
    return results


def indexed_tools(db: Session, snapshot_id: str, tasks: tuple[str, ...], target: str | None) -> list[ToolFinding]:
    """Materialize only known facts from the authorized snapshot."""
    results = []
    if "importance" in tasks:
        result = snapshot_importance(db, snapshot_id, 8)
        locations = tuple((item["path"], item["line_start"] or 1) for item in result["files"][:4])
        results.append(ToolFinding("importance", result, locations))
    if "impact" in tasks and target:
        edges = db.execute(select(Dependency.source_path, Dependency.target_path).where(
            Dependency.snapshot_id == snapshot_id, Dependency.target_path.is_not(None),
        ).order_by(Dependency.source_path, Dependency.target_path).limit(5001)).all()
        affected = impact_paths(target, edges[:5000], depth=2)
        results.append(ToolFinding("impact", {"target": target, "depth": 2,
                                               "partial_index": len(edges) > 5000, "affected": affected[:10]}, ()))
    for task in ("quality", "security"):
        if task not in tasks:
            continue
        query = select(Finding).where(Finding.snapshot_id == snapshot_id)
        if task == "security":
            query = query.where(Finding.kind.in_(SECURITY_KINDS))
        selected = db.scalars(query.order_by(Finding.kind, Finding.id).limit(12)).all()
        records = [{"kind": row.kind, "severity": row.severity, "path": row.evidence_path,
                    "line_start": row.line_start} for row in selected]
        locations = tuple((row.evidence_path, row.line_start) for row in selected
                          if row.kind != "hardcoded_secret" and row.evidence_path and row.line_start is not None)
        results.append(ToolFinding(task, {"observations": records, "scope": "indexed_static_findings"}, locations))
    return results
