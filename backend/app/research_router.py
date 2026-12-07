"""Authenticated, read-only dataset preparation using existing indexed snapshots."""
from __future__ import annotations
import hashlib
import random
import re
from pathlib import PurePosixPath
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from .auth import get_current_user
from .auth_models import User
from .database import get_db
from .hardening import repo_access
from .models import Repository, Snapshot, CodeFile, Symbol
from .research_data import (
    eligible,
    describe,
    evidence,
    make_candidate,
    make_adversarial_candidates,
    compute_dataset_stats,
)

router = APIRouter(prefix="/api/research", tags=["research"])


@router.get("/{repo_id}/candidates")
def candidates(
    repo_id: str,
    commit_sha: str,
    project_name: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=40, ge=1, le=200),
    include_adversarial: bool = Query(default=True),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(404, "Repository not found")
    repo_access(repo, user)
    snap = db.scalar(
        select(Snapshot).where(Snapshot.repository_id == repo.id, Snapshot.commit_sha == commit_sha, Snapshot.status == "ready")
    )
    if not snap:
        raise HTTPException(409, "Complete repository analysis first")

    docs = []
    licenses = []
    paths = []
    for path in db.scalars(select(CodeFile.path).where(CodeFile.snapshot_id == snap.id).order_by(CodeFile.path)):
        if describe(path):
            paths.append(path)
        if PurePosixPath(path.lower()).name.startswith(("license", "copying")):
            licenses.append(path)
    paths.sort(key=lambda p: (not PurePosixPath(p.lower()).name.startswith("readme"), len(PurePosixPath(p).parts), p))
    for path in paths[:40]:
        content = db.scalar(select(CodeFile.content).where(CodeFile.snapshot_id == snap.id, CodeFile.path == path)) or ""
        if content.strip() and eligible(path, content):
            docs.append(evidence(path, content, 1, min(28, len(content.splitlines()))))
    if not docs:
        raise HTTPException(422, "No readable description (README/docs) in indexed snapshot")

    rows = db.execute(
        select(Symbol, CodeFile.path, CodeFile.content)
        .join(CodeFile, Symbol.file_id == CodeFile.id)
        .where(Symbol.snapshot_id == snap.id, CodeFile.snapshot_id == snap.id)
        .order_by(CodeFile.path, Symbol.line_start)
        .limit(limit * 8)
    ).all()

    result = []
    seen = set()
    first_pair = None
    for sym, path, content in rows:
        if path in seen or not eligible(path, content) or describe(path):
            continue
        lines = content.splitlines()
        a = sym.line_start
        b = sym.line_end
        if not 1 <= a <= b <= len(lines) or b - a > 100:
            continue
        code = evidence(path, content, a, b)
        if len(code["content"]) > 12000:
            continue
        result.append(make_candidate(repo.canonical_url, snap.commit_sha, project_name, code, docs[0], sym.qualified_name))
        if first_pair is None:
            first_pair = (code, docs[0], sym.qualified_name)
        seen.add(path)
        if len(result) >= limit:
            break

    if include_adversarial and first_pair is not None:
        code0, doc0, sym0 = first_pair
        result.extend(make_adversarial_candidates(repo.canonical_url, snap.commit_sha, project_name, code0, doc0, sym0))

    return {
        "repository": repo.canonical_url,
        "project_name": project_name,
        "commit_sha": snap.commit_sha,
        "description_files": [d["path"] for d in docs],
        "license_files": licenses,
        "candidates": result,
        "stats": compute_dataset_stats(result),
        "notice": "Candidates only. Review source/description alignment, license and secret content before export.",
    }


@router.post("/split-preview")
async def split_preview(request: Request, user: User = Depends(get_current_user)):
    """Validate reviewed two-repo rows and split into disjoint train/validation/test by repo+file."""
    body = await request.json()
    rows = body.get("rows") if isinstance(body, dict) else None
    if not isinstance(rows, list) or not rows:
        raise HTTPException(422, "Provide a non-empty list of reviewed rows")

    groups: dict[str, dict[str, list[dict]]] = {}
    seen_exact: set[str] = set()
    seen_norm: set[str] = set()
    for r in rows:
        if not isinstance(r, dict):
            raise HTTPException(422, "Invalid row format")
        if r.get("reviewed") is not True or not str(r.get("license") or "").strip():
            raise HTTPException(422, "All exported rows must be reviewed and have a verified license")
        ev = r.get("evidence") or []
        if not isinstance(ev, list) or len(ev) < 2:
            raise HTTPException(422, "Each row must have [source_code, description] evidence")
        src, doc = ev[0], ev[1]
        if not eligible(src.get("path", ""), src.get("content", "")) or not eligible(doc.get("path", ""), doc.get("content", "")):
            raise HTTPException(422, "Potential secret or excluded path in evidence")
        cites = [int(i) for i in re.findall(r"\[E(\d+)\]", str(r.get("answer") or ""))]
        if not cites or any(i < 1 or i > len(ev) for i in cites):
            raise HTTPException(422, f"Invalid citations in row {r.get('id', '')}")
        key = hashlib.sha256(src["content"].encode("utf-8", errors="replace")).hexdigest()
        nkey = hashlib.sha256(re.sub(r"\s+", " ", src["content"].strip()).encode("utf-8", errors="replace")).hexdigest()
        if key in seen_exact or nkey in seen_norm:
            continue
        seen_exact.add(key)
        seen_norm.add(nkey)
        repo_key = str(r.get("repository") or "").lower().removesuffix(".git")
        groups.setdefault(repo_key, {}).setdefault(src["path"], []).append(r)

    if len(groups) != 2:
        raise HTTPException(422, "Exactly two reviewed repositories are required")

    splits: dict[str, list[dict]] = {"train": [], "validation": [], "test": []}
    for repo_key, files in groups.items():
        paths = sorted(files)
        if len(paths) < 3:
            raise HTTPException(422, f"Need at least 3 distinct reviewed source files for {repo_key}")
        random.Random(42).shuffle(paths)
        n = max(1, round(len(paths) * 0.15))
        for i, path in enumerate(paths):
            bucket = "test" if i < n else "validation" if i < 2 * n else "train"
            splits[bucket].extend(files[path])

    return {
        "splits": splits,
        "stats": {
            "total": compute_dataset_stats(sum(splits.values(), [])),
            "train": compute_dataset_stats(splits["train"]),
            "validation": compute_dataset_stats(splits["validation"]),
            "test": compute_dataset_stats(splits["test"]),
        },
    }
