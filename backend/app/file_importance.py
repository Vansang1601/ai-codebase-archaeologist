"""Rank indexed files using dependency centrality and explicit role signals."""
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import CodeFile, Dependency, Symbol


@dataclass(frozen=True)
class IndexedFile:
    path: str
    symbols: int = 0
    first_symbol: int | None = None


def _role(path: str) -> tuple[str, float]:
    file = PurePosixPath(path.casefold())
    parts = set(file.parts[:-1])
    if parts & {"test", "tests", "fixtures", "specs", "examples"}:
        return "test_or_example", 0.6
    if file.suffix == ".sql" or parts & {"models", "schema", "migrations", "entities"}:
        return "data_model", 1.7
    if parts & {"api", "routes", "controllers", "handlers"}:
        return "interface", 1.9
    if parts & {"services", "domain", "usecases", "business", "core"}:
        return "business_logic", 2.2
    if file.name in {"main.py", "main.go", "app.py", "server.js", "index.ts", "package.json", "pyproject.toml"}:
        return "entrypoint_or_manifest", 2.0
    if parts & {"docs", "doc"} or file.suffix in {".md", ".rst"}:
        return "documentation", 0.8
    return "source", 1.0


def rank_files(files: Iterable[IndexedFile], edges: Iterable[tuple[str, str]], limit: int = 10) -> list[dict]:
    entries = {file.path: file for file in files}
    if not entries:
        return []
    outgoing = {path: set() for path in entries}
    incoming = {path: set() for path in entries}
    for source, target in edges:
        if source != target and source in entries and target in entries:
            outgoing[source].add(target)
            incoming[target].add(source)
    signals = {path: _role(path) for path in entries}
    weights = {path: role[1] * (1 + min(entries[path].symbols, 12) * 0.035)
               for path, role in signals.items()}
    total = sum(weights.values())
    prior = {path: weight / total for path, weight in weights.items()}
    rank = prior.copy()
    for _ in range(32):
        dangling = sum(rank[path] for path in entries if not outgoing[path])
        updated = {path: (0.2 + 0.8 * dangling) * prior[path] for path in entries}
        for source, targets in outgoing.items():
            if targets:
                share = 0.8 * rank[source] / len(targets)
                for target in sorted(targets):
                    updated[target] += share
        rank = updated
    order = sorted(entries, key=lambda path: (-rank[path], path))
    return [{"path": path, "score": round(rank[path], 8), "role": signals[path][0],
             "in_degree": len(incoming[path]), "out_degree": len(outgoing[path]),
             "symbol_count": entries[path].symbols, "line_start": entries[path].first_symbol,
             "referenced_by": sorted(incoming[path])[:5]} for path in order[:limit]]


def snapshot_importance(db: Session, snapshot_id: str, limit: int = 10) -> dict:
    files = db.execute(select(CodeFile.path, func.count(Symbol.id), func.min(Symbol.line_start))
                       .outerjoin(Symbol, (Symbol.file_id == CodeFile.id) & (Symbol.snapshot_id == snapshot_id))
                       .where(CodeFile.snapshot_id == snapshot_id).group_by(CodeFile.path)
                       .order_by(CodeFile.path).limit(3001)).all()
    dependencies = db.execute(select(Dependency.source_path, Dependency.target_path)
                              .where(Dependency.snapshot_id == snapshot_id)
                              .order_by(Dependency.source_path, Dependency.target_path).limit(20001)).all()
    return {"algorithm": "personalized_pagerank_static_roles", "partial": len(files) > 3000 or len(dependencies) > 20000,
            "files": rank_files((IndexedFile(*row) for row in files[:3000]), dependencies[:20000], limit)}
