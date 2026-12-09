from __future__ import annotations
import hashlib
import json
import shutil
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import get_settings
from .git_ops import clone_repository, fetch_and_checkout_branch, list_remote_branches, read_history
from .scanner import scan_repository
from .parser import parse_file
from .dependencies import build_dependencies, parse_ts_aliases
from .chunking import make_chunks
from .vectorizer import hash_vector
from .semantic import embed_batch, model_name, pack
from .findings import build_findings
from .models import Repository, Snapshot, AnalysisJob, CodeFile, Symbol, Dependency, Chunk, CommitChangeStat, CommitRecord, Finding


def update_job(db: Session, job: AnalysisJob, phase: str, progress: int, log_msg: str | None = None, current_file: str | None = None):
    db.refresh(job)
    if job.status == "cancelled":
        raise RuntimeError(f"Job cancelled ({job.cancelled_mode or 'abort'})")
    job.phase = phase
    job.progress = progress
    job.status = "running"
    if current_file is not None:
        job.current_file = current_file[:500]
    if log_msg:
        try:
            logs = json.loads(job.logs_json or "[]")
            if not isinstance(logs, list):
                logs = []
        except Exception:
            logs = []
        ts = datetime.utcnow().strftime("%H:%M:%S")
        logs.append(f"[{ts}] {log_msg}")
        job.logs_json = json.dumps(logs[-40:], ensure_ascii=False)
    db.commit()


def store_history(db: Session, repo_id: str, workdir: Path, limit: int):
    history = read_history(workdir, limit)
    hashes = [item.sha for item in history]
    records = {record.sha: record for record in db.scalars(select(CommitRecord).where(
        CommitRecord.repository_id == repo_id, CommitRecord.sha.in_(hashes)
    ))}
    for item in history:
        if item.sha not in records:
            record = CommitRecord(repository_id=repo_id, sha=item.sha, author_name=item.author_name,
                                  message=item.message, committed_at=item.committed_at)
            db.add(record)
            records[item.sha] = record
    db.flush()
    existing = set(db.scalars(select(CommitChangeStat.commit_id).where(
        CommitChangeStat.commit_id.in_([record.id for record in records.values()])
    )))
    for item in history:
        commit_id = records[item.sha].id
        if commit_id not in existing and item.additions is not None and item.deletions is not None:
            db.add(CommitChangeStat(commit_id=commit_id, additions=item.additions, deletions=item.deletions))


def run_job(db: Session, job: AnalysisJob):
    settings = get_settings()
    repo = db.get(Repository, job.repository_id)
    if not repo:
        raise RuntimeError("Repository no longer exists")
    workdir = Path(settings.repo_workdir) / job.id
    try:
        update_job(db, job, "cloning", 8, f"Cloning {repo.canonical_url} (ref={job.requested_ref or 'default'})")
        sha, branch = clone_repository(repo.canonical_url, workdir, job.requested_ref)

        snapshot = db.scalar(select(Snapshot).where(Snapshot.repository_id == repo.id, Snapshot.commit_sha == sha))
        if snapshot and snapshot.status == "ready":
            # Existing installations can populate line counts on their first re-sync.
            has_stats = db.scalar(select(CommitChangeStat.commit_id).join(
                CommitRecord, CommitRecord.id == CommitChangeStat.commit_id
            ).where(CommitRecord.repository_id == repo.id).limit(1))
            if not has_stats:
                store_history(db, repo.id, workdir, settings.max_history_commits)
            job.snapshot_id = snapshot.id
            job.status = "completed"
            job.phase = "snapshot_reused"
            job.progress = 100
            repo.status = "ready"
            db.commit()
            return

        if snapshot:
            active = db.scalar(select(AnalysisJob.id).where(
                AnalysisJob.snapshot_id == snapshot.id, AnalysisJob.status == "running", AnalysisJob.id != job.id
            ).limit(1))
            if active:
                raise RuntimeError("Another job is building this revision")
            # A previous failed attempt can leave rows committed before indexing finished.
            db.delete(snapshot)
            db.flush()
        snapshot = Snapshot(repository_id=repo.id, commit_sha=sha, branch=branch, status="building")
        db.add(snapshot)
        db.flush()
        job.snapshot_id = snapshot.id
        db.commit()

        update_job(db, job, "scanning", 20, f"Scanning repository tree at {sha[:10]}")
        scanned, skipped = scan_repository(workdir)
        if not scanned and not job.requested_ref:
            try:
                candidates = [b for b in list_remote_branches(repo.canonical_url) if b != branch]
                for candidate in candidates[:5]:
                    sha_cand, branch_cand = fetch_and_checkout_branch(workdir, candidate)
                    cand_scanned, cand_skipped = scan_repository(workdir)
                    if cand_scanned:
                        # Clean up the empty-branch building snapshot before switching to the populated branch
                        job.snapshot_id = None
                        db.flush()
                        db.delete(snapshot)
                        db.flush()
                        sha, branch = sha_cand, branch_cand
                        scanned, skipped = cand_scanned, cand_skipped

                        existing_ready = db.scalar(
                            select(Snapshot).where(Snapshot.repository_id == repo.id, Snapshot.commit_sha == sha)
                        )
                        if existing_ready and existing_ready.status == "ready":
                            job.snapshot_id = existing_ready.id
                            job.status = "completed"
                            job.phase = "snapshot_reused"
                            job.progress = 100
                            repo.status = "ready"
                            db.commit()
                            return
                        if existing_ready:
                            db.delete(existing_ready)
                            db.flush()

                        snapshot = Snapshot(repository_id=repo.id, commit_sha=sha, branch=branch, status="building")
                        db.add(snapshot)
                        db.flush()
                        job.snapshot_id = snapshot.id
                        db.commit()
                        break
            except Exception:
                pass

        job.skipped_files_json = json.dumps(skipped)
        job.files_total = len(scanned)
        job.files_processed = 0
        db.commit()
        if not scanned:
            raise RuntimeError(
                f"No supported text source files were found within configured limits (branch: {branch or 'HEAD'})"
            )

        file_rows: dict[str, CodeFile] = {}
        parsed_by_path = {}
        for idx, f in enumerate(scanned, start=1):
            row = CodeFile(
                snapshot_id=snapshot.id, path=f.path, language=f.language, size_bytes=f.size_bytes,
                line_count=f.line_count, content_hash=f.content_hash, content=f.content,
            )
            db.add(row)
            file_rows[f.path] = row
            if idx % 20 == 0 or idx == len(scanned):
                job.files_processed = idx
                job.current_file = f.path[:500]
                job.progress = 20 + int((idx / max(len(scanned), 1)) * 20)
                db.commit()
        db.flush()

        update_job(db, job, "parsing", 42, f"Parsing AST & imports for {len(scanned)} files")
        all_symbol_rows = []
        available = set(file_rows)
        alias_map = parse_ts_aliases(scanned)
        dependency_edges: list[tuple[str, str]] = []
        for f in scanned:
            parsed = parse_file(f.path, f.language, f.content)
            parsed_by_path[f.path] = parsed
            for s in parsed.symbols:
                row = Symbol(
                    file_id=file_rows[f.path].id, snapshot_id=snapshot.id, kind=s.kind, name=s.name,
                    qualified_name=s.qualified_name, line_start=s.line_start, line_end=s.line_end,
                )
                # convenience attribute used only while building findings
                row.path = f.path
                db.add(row)
                all_symbol_rows.append(row)
            for target, kind in build_dependencies(f.path, parsed.imports, available, alias_map=alias_map):
                db.add(Dependency(
                    snapshot_id=snapshot.id, source_path=f.path, target_path=target,
                    kind=kind, evidence_type="static", confidence=1.0,
                ))
                dependency_edges.append((f.path, target))
        db.flush()

        update_job(db, job, "indexing", 63, f"Indexing chunks & vectors ({len(all_symbol_rows)} symbols, {len(dependency_edges)} edges)")
        chunk_count = 0
        embedding_model = model_name()
        pending = []
        def flush_chunks():
            nonlocal chunk_count
            if not pending:return
            vectors=embed_batch([ch.content for f,ch in pending],embedding_model) if embedding_model else [None]*len(pending)
            for (f,ch),vec in zip(pending,vectors):
                raw=ch.content.encode('utf-8',errors='replace')
                db.add(Chunk(snapshot_id=snapshot.id,file_id=file_rows[f.path].id,path=f.path,symbol_name=ch.symbol_name,line_start=ch.line_start,line_end=ch.line_end,content_hash=hashlib.sha256(raw).hexdigest(),content=ch.content,vector_json=json.dumps(pack(hash_vector(ch.content),vec,embedding_model),separators=(',',':'))))
                chunk_count+=1
            pending.clear()
        for f in scanned:
            for ch in make_chunks(f.content,parsed_by_path[f.path].symbols):
                if ch.content.strip():pending.append((f,ch))
                if len(pending)>=16:flush_chunks()
        flush_chunks()
        db.flush()

        update_job(db, job, "history_mapping", 78, f"Mapping Git commit history & PR metadata ({chunk_count} chunks)")
        store_history(db, repo.id, workdir, settings.max_history_commits)
        db.commit()
        try:
            from .pr_metadata import collect_prs
            with db.begin_nested():
                snapshot.pr_count=collect_prs(db,repo)
                job.pr_count=snapshot.pr_count
                job.pr_status='completed'
        except Exception:
            job.pr_status='unavailable'
        db.commit()

        update_job(db, job, "findings", 90, "Running static quality & technical debt checks")
        # findings use in-memory data so they are reproducible without an LLM
        finding_drafts = build_findings(scanned, all_symbol_rows, dependency_edges)
        for d in finding_drafts:
            db.add(Finding(
                snapshot_id=snapshot.id, kind=d.kind, severity=d.severity, title=d.title,
                description=d.description, evidence_path=d.evidence_path,
                line_start=d.line_start, line_end=d.line_end,
                meta_json=json.dumps(d.meta or {}, ensure_ascii=False),
            ))

        snapshot.file_count = len(scanned)
        snapshot.symbol_count = len(all_symbol_rows)
        snapshot.dependency_count = len(dependency_edges)
        snapshot.chunk_count = chunk_count
        snapshot.status = "ready"
        repo.status = "ready"
        job.status = "completed"
        job.phase = "completed"
        job.progress = 100
        job.error = None
        db.commit()
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
