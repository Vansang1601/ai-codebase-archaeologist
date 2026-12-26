from __future__ import annotations
import asyncio
import hashlib
import hmac
import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime, timedelta, timezone
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select, func, inspect, or_, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from .hardening import CURRENT_SHARE_TOKEN, has_valid_share_token, repo_access, job_access, require_owned_repo, require_owned_job, allowed_llm_config, read_upload, safe_zip_path, check_archive
from .access_policy import PUBLIC_TENANTS, owned
from typing import Optional

from .access_policy import PUBLIC_TENANT_ID
from .config import get_settings
from .database import Base, SessionLocal, engine, get_db
from .models import Repository, Snapshot, AnalysisJob, CodeFile, Symbol, Dependency, CommitChangeStat, CommitRecord, Finding, Chunk, ChatMessage, PullRequest, EvidenceNote
from .schemas import RepositoryCreate, SyncRequest, QuestionRequest, ImpactRequest, AnswerOut, EvidenceOut, CodeEditRequest, EvidenceNoteCreate, EvidenceNoteUpdate, AITaskRequest
from .security import canonicalize_github_url, RepositoryUrlError
from .rate_limit import check_daily_quota
from .retrieval import retrieve, evidence_url, latest_snapshot, hash_vector
from .llm import synthesize, propose_edit, provider_error, get_llm_status, set_runtime_llm_config, complete
from .code_edit import prepare_edit
from .auth import get_current_user, get_current_user_optional, get_sse_user_optional, get_user_tenant_id, require_repo_access, require_job_access
from .auth_models import User, Tenant, TenantMember, AuthAccount, GitHubInstallation, AuthSession, AuthAuditLog  # ensure tables are registered
from .auth_routes import router as auth_router
from .chat_router import router as chat_router
from .uploads import router as uploads_router

settings = get_settings()


def _hard_delete_repo(db: Session, repo: Repository) -> None:
    """Xóa vĩnh viễn dự án cùng toàn bộ chunk, lịch sử chat và dữ liệu liên quan."""
    db.execute(delete(ChatMessage).where(ChatMessage.project_id == repo.id))
    db.delete(repo)
    db.commit()


def _purge_expired_trash(db: Session) -> int:
    now_dt = datetime.now(timezone.utc)
    expired = list(
        db.scalars(
            select(Repository).where(
                Repository.deleted_at.is_not(None),
                Repository.purge_at.is_not(None),
                Repository.purge_at <= now_dt,
            )
        ).all()
    )
    count = 0
    for r in expired:
        _hard_delete_repo(db, r)
        count += 1
    return count


async def _trash_cleanup_loop():
    while True:
        try:
            with SessionLocal() as db:
                _purge_expired_trash(db)
        except Exception:
            pass
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        for stmt in (
            "ALTER TABLE analysis_jobs ADD COLUMN IF NOT EXISTS files_processed INTEGER DEFAULT 0",
            "ALTER TABLE analysis_jobs ADD COLUMN IF NOT EXISTS files_total INTEGER DEFAULT 0",
            "ALTER TABLE analysis_jobs ADD COLUMN IF NOT EXISTS current_file VARCHAR(500)",
            "ALTER TABLE analysis_jobs ADD COLUMN IF NOT EXISTS logs_json TEXT DEFAULT '[]'",
            "ALTER TABLE analysis_jobs ADD COLUMN IF NOT EXISTS cancelled_mode VARCHAR(32)",
            "ALTER TABLE snapshots ADD COLUMN IF NOT EXISTS summary_json TEXT",
            "ALTER TABLE repositories ADD COLUMN IF NOT EXISTS primary_language VARCHAR(64)",
            "ALTER TABLE repositories ADD COLUMN IF NOT EXISTS tags_json TEXT DEFAULT '[]'",
            "ALTER TABLE repositories ADD COLUMN IF NOT EXISTS share_token VARCHAR(64)",
            "ALTER TABLE repositories ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ",
            "ALTER TABLE repositories ADD COLUMN IF NOT EXISTS purge_at TIMESTAMPTZ",
            "ALTER TABLE repositories ADD COLUMN IF NOT EXISTS display_name VARCHAR(200)",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT",
        ):
            try:
                conn.execute(text(stmt))
            except Exception:
                pass
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text("ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS commit_sha VARCHAR(64)"))
            conn.execute(text("ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS session_id VARCHAR(64)"))
            conn.execute(text("ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS title VARCHAR(120)"))
            conn.execute(text("ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS provenance VARCHAR(24)"))
        else:
            columns = {col["name"] for col in inspect(conn).get_columns("chat_messages")}
            for name in ("commit_sha", "session_id","title","provenance"):
                if name not in columns:
                    conn.execute(text(f"ALTER TABLE chat_messages ADD COLUMN {name} VARCHAR(64)"))
    with engine.begin() as conn:
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chat_owner_revision_time ON chat_messages(user_id,project_id,commit_sha,created_at,id)"))
    if engine.dialect.name == "postgresql":
        migration = Path(__file__).resolve().parents[1] / "migrations" / "V006__repository_scope.sql"
        with engine.begin() as conn:
            conn.exec_driver_sql(migration.read_text(encoding="utf-8"))
    task = asyncio.create_task(_trash_cleanup_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(docs_url="/api/docs", redoc_url="/api/redoc", openapi_url="/api/openapi.json", title="AI Codebase Archaeologist API", version="0.2.0", lifespan=lifespan)

cors_origins = list(set([
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
] + settings.cors_origin_list))

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _bind_share_token_middleware(request: Request, call_next):
    if (settings.environment.lower()=="production" and request.method not in ("GET","HEAD","OPTIONS")
            and request.cookies.get("session_token") and request.headers.get("origin")
            and request.headers["origin"].rstrip("/") not in {settings.public_url.rstrip("/"), *settings.cors_origin_list}):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail":"Untrusted origin"}, status_code=403)
    tok = (request.headers.get("x-share-token") or request.query_params.get("share") or "").strip()
    token_reset = CURRENT_SHARE_TOKEN.set(tok)
    try:
        return await call_next(request)
    finally:
        CURRENT_SHARE_TOKEN.reset(token_reset)


app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(uploads_router)
from .research_router import router as research_router
def require_research_access(request: Request,user: Optional[User]=Depends(get_current_user_optional)):
    if request.url.path.startswith("/api/research/deep-audit/"):
        return user  # Handler validates repository access, including share tokens.
    if not user:
        raise HTTPException(401,"Sign in required")
    if settings.environment.lower() == "production":
        import os
        admins = {x.strip() for x in os.getenv("LLM_CONFIG_ADMIN_IDS","").split(",") if x.strip()}
        if user.id not in admins:
            raise HTTPException(403,"Restricted")
    return user


app.include_router(research_router, dependencies=[Depends(require_research_access)])


@app.api_route("/api/sample",methods=["GET","HEAD"])
def sample_archive():
    import os
    from fastapi.responses import FileResponse
    path = Path(os.getenv("SAMPLE_ARCHIVE", ""))
    if path.suffix.lower() != ".zip" or not path.is_file():
        raise HTTPException(404, "Sample not configured")
    return FileResponse(path, media_type="application/zip", filename="Lop-hoc.zip")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/health/ready")
def readiness():
    from fastapi.responses import JSONResponse
    try:
        with engine.connect() as db:
            db.execute(text("SELECT 1"))
            worker = None
            if engine.dialect.name=="sqlite" and engine.url.database and engine.url.database!=":memory:":
                import time
                marker=Path(engine.url.database+".heartbeat")
                worker = marker.is_file() and time.time()-marker.stat().st_mtime < 35
            if engine.dialect.name == "postgresql":
                worker = bool(db.scalar(text("SELECT EXISTS (SELECT 1 FROM pg_locks WHERE locktype='advisory' AND classid=0 AND objid=13022543 AND granted AND database=(SELECT oid FROM pg_database WHERE datname=current_database()))")))
    except Exception:
        return JSONResponse({"database": False}, status_code=503)
    return JSONResponse({"database": True, "worker": worker, "model": llm_health()["available"]},
                        status_code=503 if worker is False else 200)


@app.get("/api/llm/status")
def llm_status():
    return get_llm_status()


@app.get("/api/llm/health")
def llm_health():
    status = get_llm_status("chat")
    from .llm import get_llm_client
    from .llm.openai_compatible import OpenAICompatibleClient
    client = get_llm_client(task="chat")
    if isinstance(client, OpenAICompatibleClient):
        hc = client.health_check(timeout=3.0)
        return {**status, "available": hc["reachable"] and hc["model_available"], **hc}
    return {**status, "available": False, "reachable": False, "models": [], "model_available": False}


@app.get("/api/llm/profiles")
def list_llm_profiles(user: User = Depends(get_current_user)):
    return {
        "profiles": [
            {"id": key, "label": profile.label, "model": profile.model, "local": profile.local,
             "allows_source": profile.local or profile.allow_source_data,
             "tasks": [task for task, name in settings.llm_task_profiles.items() if name == key]}
            for key, profile in settings.llm_profiles.items()
        ],
        "default_model": get_llm_status().get("model"),
    }


@app.post("/api/llm/config")
async def configure_llm(request: Request, user: User = Depends(get_current_user)):
    body = await request.json()
    base_url = str(body.get("base_url") or "").strip()
    api_key = str(body.get("api_key") or "").strip()
    model = str(body.get("model") or "").strip()
    test_conn = bool(body.get("test", True))
    if not base_url or not api_key or not model:
        raise HTTPException(status_code=400, detail="Vui lòng nhập đầy đủ Base URL, API Key và Model.")
    if not (base_url.startswith("https://") or base_url.startswith(("http://localhost", "http://127.0.0.1"))):
        raise HTTPException(status_code=400, detail="Base URL phải dùng https (hoặc localhost).")
    allowed_llm_config(user, base_url)
    if test_conn:
        try:
            from .llm.openai_compatible import OpenAICompatibleClient
            probe = OpenAICompatibleClient(base_url=base_url, api_key=api_key, model=model, temperature=settings.llm_temperature, max_tokens=16, timeout=settings.llm_timeout)
            reply = probe.chat([{"role": "user", "content": "Reply with OK"}], stream=False)
            if not isinstance(reply, str):
                raise ValueError("Invalid provider reply")
            set_runtime_llm_config(base_url, api_key, model)
            return {"status": "connected", "reply": reply[:60], **get_llm_status()}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=provider_error(exc)) from exc
    set_runtime_llm_config(base_url, api_key, model)
    return {"status": "saved", **get_llm_status()}

@app.get("/api/repos")
def list_repositories(
    include_trash: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tenant_id = get_user_tenant_id(user)
    q = select(Repository).where(
        Repository.tenant_id.in_([tenant_id, "00000000-0000-0000-0000-000000000001"])
    )
    if not include_trash:
        q = q.where(Repository.deleted_at.is_(None))
    repos = db.scalars(q.order_by(Repository.created_at.desc())).all()
    now_dt = datetime.now(timezone.utc)
    out = []
    for repo in repos:
        snap = latest_snapshot(db, repo.id)
        latest_job = db.scalar(
            select(AnalysisJob)
            .where(AnalysisJob.repository_id == repo.id)
            .order_by(AnalysisJob.created_at.desc())
            .limit(1)
        )
        days_remaining = None
        if repo.purge_at is not None:
            purge_utc = repo.purge_at if repo.purge_at.tzinfo else repo.purge_at.replace(tzinfo=timezone.utc)
            days_remaining = max(0, (purge_utc - now_dt).days)
        try:
            tags = json.loads(repo.tags_json or "[]")
        except Exception:
            tags = []

        # Suy ra ngôn ngữ chính nếu chưa lưu
        prim_lang = repo.primary_language
        if not prim_lang and snap:
            prim_lang = db.scalar(
                select(CodeFile.language)
                .where(CodeFile.snapshot_id == snap.id, CodeFile.language.notin_(["text", "markdown", "json", "unknown"]))
                .group_by(CodeFile.language)
                .order_by(func.count(CodeFile.id).desc())
                .limit(1)
            )

        out.append({
            "id": repo.id,
            "owner": repo.owner,
            "name": repo.name,
            "display_name": getattr(repo, "display_name", None),
            "canonical_url": repo.canonical_url,
            "status": repo.status,
            "primary_language": prim_lang,
            "tags": tags,
            "deleted_at": repo.deleted_at,
            "purge_at": repo.purge_at,
            "days_remaining": days_remaining,
            "created_at": repo.created_at,
            "active_job": _job_dict(latest_job, db) if latest_job else None,
            "snapshot": _snapshot_dict(snap) if snap else None,
        })
    return out


@app.post("/api/repos")
def create_repository(payload: RepositoryCreate, request: Request, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    actor = user.id if user else (request.client.host if request.client else "anon")
    check_daily_quota(actor, "repo", "RATE_LIMIT_REPOS_PER_DAY", 20, "phân tích kho mã")
    try:
        canonical = canonicalize_github_url(payload.url)
    except RepositoryUrlError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    tenant_id = get_user_tenant_id(user) if user else None
    # Legacy public scans use the default tenant; newer guest scans use NULL.
    scope = Repository.tenant_id == tenant_id
    if tenant_id is None:
        scope = Repository.tenant_id.is_(None) | (Repository.tenant_id == PUBLIC_TENANT_ID)
    lookup = select(Repository).where(Repository.canonical_url == canonical.url, scope)
    repo = db.scalar(lookup)
    if repo is None:
        clean_display = (payload.display_name or "").strip()[:200] or None
        repo = Repository(
            canonical_url=canonical.url,
            owner=canonical.owner,
            name=canonical.name,
            display_name=clean_display,
            default_branch=payload.branch,
            tenant_id=tenant_id,
        )
        db.add(repo)
        try:
            db.commit()
            db.refresh(repo)
        except IntegrityError:
            db.rollback()
            repo = db.scalar(lookup)
            if repo is None:
                raise
    repo_access(repo, user)
    if payload.display_name and payload.display_name.strip() and user is not None and repo.tenant_id == tenant_id:
        repo.display_name = payload.display_name.strip()[:200]
        db.commit()
    return {"id": repo.id, "owner": repo.owner, "name": repo.name, "display_name": getattr(repo, "display_name", None), "canonical_url": repo.canonical_url, "status": repo.status}


@app.delete("/api/repos/{repo_id}")
def delete_repository(repo_id: str, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    """Xóa mềm dự án: dừng tác vụ đang chạy nếu có và chuyển vào Thùng rác (giữ theo TRASH_RETENTION_DAYS)."""
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    require_owned_repo(repo, user)
    # Dừng các job đang chạy hoặc đang chờ trước khi đưa vào thùng rác
    active_jobs = db.scalars(
        select(AnalysisJob).where(
            AnalysisJob.repository_id == repo.id,
            AnalysisJob.status.in_(["queued", "running"]),
        )
    ).all()
    for j in active_jobs:
        j.status = "cancelled"
        j.phase = "cancelled_abort"
        j.cancelled_mode = "abort"

    now_dt = datetime.now(timezone.utc)
    repo.deleted_at = now_dt
    repo.purge_at = now_dt + timedelta(days=max(1, settings.trash_retention_days))
    db.commit()
    return {
        "status": "trashed",
        "id": repo_id,
        "deleted_at": repo.deleted_at,
        "purge_at": repo.purge_at,
        "retention_days": settings.trash_retention_days,
    }


@app.post("/api/repos/{repo_id}/restore")
def restore_repository(repo_id: str, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    """Khôi phục dự án từ Thùng rác."""
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    require_owned_repo(repo, user)
    repo.deleted_at = None
    repo.purge_at = None
    db.commit()
    return {"status": "restored", "id": repo_id}


@app.delete("/api/repos/trash/empty")
def empty_trash(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Dọn sạch toàn bộ dự án trong Thùng rác của người dùng hiện tại."""
    tenant_id = get_user_tenant_id(user)
    trashed = list(
        db.scalars(
            select(Repository).where(
                Repository.tenant_id == tenant_id,
                Repository.deleted_at.is_not(None),
            )
        ).all()
    )
    purged = 0
    for r in trashed:
        _hard_delete_repo(db, r)
        purged += 1
    return {"status": "emptied", "purged_count": purged}


@app.delete("/api/repos/{repo_id}/permanent")
def permanent_delete_repository(repo_id: str, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    """Xóa vĩnh viễn dự án cùng toàn bộ chunk, lịch sử chat và dữ liệu liên quan."""
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    require_owned_repo(repo, user)
    _hard_delete_repo(db, repo)
    return {"status": "permanently_deleted", "id": repo_id}


@app.patch("/api/repos/{repo_id}")
async def update_repository_meta(
    repo_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    require_owned_repo(repo, user)
    body = await request.json()
    if "display_name" in body:
        dn = str(body.get("display_name") or "").strip()[:200]
        repo.display_name = dn or None
        snap = latest_snapshot(db, repo.id)
        if snap is not None:
            try:
                snap_meta = json.loads(snap.summary_json) if snap.summary_json else {}
                if not isinstance(snap_meta, dict):
                    snap_meta = {}
            except Exception:
                snap_meta = {}
            snap_meta["custom_display_name"] = bool(dn)
            if not dn:
                snap_meta.pop("auto_display_name", None)
            snap.summary_json = json.dumps(snap_meta, ensure_ascii=False)
    db.commit()
    return {"id": repo.id, "display_name": repo.display_name}


@app.patch("/api/repos/{repo_id}/tags")
async def update_repository_tags(
    repo_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    require_owned_repo(repo, user)
    body = await request.json()
    raw_tags = body.get("tags") or []
    clean_tags = list(dict.fromkeys(str(t).strip()[:32] for t in raw_tags if str(t).strip()))[:8]
    repo.tags_json = json.dumps(clean_tags, ensure_ascii=False)
    db.commit()
    return {"id": repo.id, "tags": clean_tags}


@app.post("/api/repos/{repo_id}/resume")
def resume_repository(repo_id: str, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    """Tiếp tục phân tích dự án đã dừng hoặc bị lỗi."""
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    if repo.tenant_id not in PUBLIC_TENANTS:
        require_owned_repo(repo, user)
    else:
        repo_access(repo, user)
    job = _queue_repo_sync(db, repo, repo.default_branch)
    return _job_dict(job, db)


def _queue_repo_sync(db: Session, repo: Repository, requested_ref: str | None = None) -> AnalysisJob:
    """Return an active queued/running job or enqueue a new analysis job for the repository."""
    db.scalar(select(Repository.id).where(Repository.id == repo.id).with_for_update())
    active = db.scalar(
        select(AnalysisJob).where(
            AnalysisJob.repository_id == repo.id,
            AnalysisJob.status.in_(["queued", "running"]),
        ).order_by(AnalysisJob.created_at.desc()).limit(1)
    )
    if active:
        return active
    job = AnalysisJob(
        repository_id=repo.id,
        requested_ref=requested_ref,
        status="queued",
        phase="queued",
        progress=0,
        tenant_id=repo.tenant_id,
    )
    repo.status = "queued"
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@app.post("/api/repos/upload-zip")
async def upload_zip_repository(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        raise HTTPException(401, "Sign in before uploading a ZIP archive")
    raw_bytes = await read_upload(request)
    from starlette.concurrency import run_in_threadpool

    return await run_in_threadpool(_index_legacy_archive, raw_bytes, request, db, user)


def _python_archive_facts(path, source, paths):
    """Read declarations and local imports without importing the uploaded package."""
    import ast
    import posixpath

    try:
        tree = ast.parse(source.removeprefix("\ufeff"))
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        return None
    declarations = []
    targets = set()

    def resolve(module, level=0):
        parts = path.split("/")[:-1]
        if level > len(parts):
            return
        roots = ["/".join(parts[:len(parts) - level + 1])] if level else ["", "src", "backend"]
        for root in roots:
            base = posixpath.join(root, module.replace(".", "/"))
            for candidate in (base + ".py", base + "/__init__.py"):
                if candidate in paths:
                    targets.add(candidate)
                    return

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            declarations.append((kind, node.name, node.lineno, node.end_lineno))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                resolve(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                resolve(node.module, node.level)
            for alias in node.names:
                if alias.name != "*":
                    resolve(f"{node.module}.{alias.name}" if node.module else alias.name, node.level)
    return declarations, sorted(targets)


def _index_legacy_archive(raw_bytes: bytes, request: Request, db: Session, user: User):
    """Compatibility endpoint for existing API clients; browser uploads use background jobs."""
    import io
    import re as _re
    import urllib.parse
    import uuid
    import zipfile

    raw_name = request.headers.get("x-filename", "uploaded-project.zip")
    filename = urllib.parse.unquote(raw_name)
    raw_project_name = urllib.parse.unquote(request.headers.get("x-project-name", "")).strip()
    source_mode = (request.headers.get("x-source-mode", "zip") or "zip").strip().lower()
    if source_mode not in ("zip", "folder", "snippet"):
        source_mode = "zip"
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty .zip file")

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Invalid .zip archive")

    check_archive(zf)
    skip_dirs = {
        "node_modules", ".git", "dist", "build", ".next", "__pycache__",
        "venv", ".venv", ".idea", ".vscode", ".vs", "target", "vendor", "coverage",
        ".turbo", ".cache", "out", "__macosx", "obj", "bin", "packages",
    }
    skip_exts = {
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".mp4", ".mp3",
        ".woff", ".woff2", ".ttf", ".eot", ".pdf", ".zip", ".tar", ".gz",
        ".exe", ".dll", ".so", ".dylib", ".pyc", ".class", ".jar", ".lock",
        ".pem", ".key", ".p12", ".pfx", ".sqlite", ".db",
    }
    sensitive_names = {".env", ".env.local", ".env.production", "credentials.json", "secrets.json", "id_rsa"}
    ext_lang = {
        ".py": "python", ".ts": "typescript", ".tsx": "typescript", ".js": "javascript",
        ".jsx": "javascript", ".html": "html", ".htm": "html", ".css": "css",
        ".scss": "css", ".json": "json", ".md": "markdown", ".sql": "sql",
        ".yml": "yaml", ".yaml": "yaml", ".vue": "vue", ".go": "go",
        ".rs": "rust", ".java": "java", ".jsp": "jsp", ".jspx": "jsp", ".php": "php", ".rb": "ruby",
        ".sh": "shell", ".ps1": "shell", ".txt": "text", ".cs": "csharp",
        ".cshtml": "html", ".razor": "html", ".xml": "xml", ".csproj": "xml",
        ".cpp": "cpp", ".c": "c",
    }

    candidates: list[tuple[str, bytes]] = []
    skipped_files: dict[str, str] = {}
    for info in zf.infolist():
        if info.is_dir():
            continue
        norm = safe_zip_path(info)
        if not norm:
            continue
        parts = [p for p in norm.split("/") if p]
        if not parts or any(p.lower() in skip_dirs for p in parts):
            continue
        low = norm.lower()
        base_low = parts[-1].lower()
        if (base_low in sensitive_names or base_low.startswith(".env.")) and base_low not in {".env.example", ".env.sample", ".env.template"}:
            skipped_files[norm] = "Sensitive credential/env file excluded for security"
            continue
        if any(low.endswith(ext) for ext in skip_exts):
            skipped_files[norm] = "Binary, lock, or media asset excluded"
            continue
        if info.file_size > 512_000:
            skipped_files[norm] = "File exceeds 512 KB static analysis limit"
            continue
        try:
            data = zf.read(info)
        except Exception:
            continue
        if b"\x00" in data[:4096]:
            skipped_files[norm] = "Binary content detected"
            continue
        candidates.append((norm, data))
        if len(candidates) >= 1200:
            break

    if not candidates:
        raise HTTPException(status_code=400, detail="No readable source files found in archive")

    # Strip common root folder (e.g. "MyProject-main/...") if all entries share it
    first_parts = {p.split("/", 1)[0] for p, _ in candidates if "/" in p}
    if len(first_parts) == 1 and all("/" in p for p, _ in candidates):
        prefix = next(iter(first_parts)) + "/"
        candidates = [(p[len(prefix):], d) for p, d in candidates if p.startswith(prefix)]

    base_name = raw_project_name or (filename or "uploaded-project").rsplit(".", 1)[0]
    safe_name = _re.sub(r"[^A-Za-z0-9._-]+", "-", base_name).strip("-") or "uploaded-project"
    short_uid = uuid.uuid4().hex[:8]
    tenant_id = get_user_tenant_id(user)
    sha = hashlib.sha256(raw_bytes).hexdigest()
    owner_tag = {"zip": "local-zip", "folder": "local-folder", "snippet": "code-snippet"}[source_mode]
    branch_tag = {"zip": "zip-upload", "folder": "folder-upload", "snippet": "code-snippet"}[source_mode]

    # Count primary language before saving
    lang_tally: dict[str, int] = {}
    for path, _data in candidates:
        ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""
        lg = ext_lang.get(ext, "text")
        if lg not in ("text", "markdown", "json", "yaml"):
            lang_tally[lg] = lang_tally.get(lg, 0) + 1
    primary_lang = max(lang_tally.items(), key=lambda kv: kv[1])[0] if lang_tally else "text"

    repo = Repository(
        tenant_id=tenant_id,
        canonical_url=f"{source_mode}://local/{safe_name}-{short_uid}",
        owner=owner_tag,
        name=safe_name[:200],
        display_name=(raw_project_name or base_name)[:200],
        default_branch=branch_tag,
        primary_language=primary_lang,
        status="ready",
    )
    db.add(repo)
    db.flush()

    snapshot = Snapshot(
        repository_id=repo.id,
        commit_sha=sha,
        branch=branch_tag,
        status="ready",
    )
    db.add(snapshot)
    db.flush()

    sym_re = _re.compile(
        r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:(def|class|function|interface|type|func|struct)\s+([A-Za-z_][A-Za-z0-9_]*)|const\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_][A-Za-z0-9_]*)\s*=>)",
        _re.M,
    )
    oo_type_re = _re.compile(
        r"^\s*(?:public|private|protected|internal)?\s*(?:abstract|sealed|static|partial|final)?\s*(class|interface|record|enum)\s+([A-Za-z_][A-Za-z0-9_]*)",
        _re.M,
    )
    oo_method_re = _re.compile(
        r"^\s*(?:public|private|protected|internal)\s+(?:static\s+|async\s+|virtual\s+|override\s+|synchronized\s+)*(?:[A-Za-z0-9_<>\[\].,?]+\s+)+([A-Za-z_][A-Za-z0-9_]*)\s*\(",
        _re.M,
    )
    sql_table_re = _re.compile(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[A-Za-z_][A-Za-z0-9_]*\.)?[\[\]`\"]?([A-Za-z_][A-Za-z0-9_]*)[\[\]`\"]?",
        _re.I,
    )
    py_import_re = _re.compile(r"^\s*(?:from\s+([.\w]+)\s+import|import\s+([\w.]+))", _re.M)
    js_import_re = _re.compile(r"""(?:import\s+[^'"]*?\s+from\s+|require\s*\(\s*|import\s*\(\s*)['"]([^'"]+)['"]""")
    php_use_re = _re.compile(r"(?m)^\s*use\s+(?!function\b|const\b)([A-Za-z_][A-Za-z0-9_\\]*)\s*(?:as\s+\w+\s*)?;")
    php_include_re = _re.compile(r"\b(?:require_once|require|include_once|include)\s*(?:\(\s*)?(?:__DIR__\s*\.\s*)?['\"]([^'\"]+\.php)['\"]", _re.I)
    java_import_re = _re.compile(r"(?m)^\s*import\s+(?:static\s+)?([A-Za-z_][A-Za-z0-9_.]+)\s*;")
    csharp_using_re = _re.compile(r"(?m)^\s*using\s+([A-Za-z_][A-Za-z0-9_.]*)\s*;")
    csharp_namespace_re = _re.compile(r"\bnamespace\s+([A-Za-z_][A-Za-z0-9_.]*)\s*[;{]")

    total_symbols = 0
    total_chunks = 0
    decoded_files: list[tuple[str, str, str]] = []
    all_paths_set = {p for p, _ in candidates}
    python_targets = {}

    for path, data in candidates:
        text_content = data.decode("utf-8", errors="replace")
        lines = text_content.splitlines()
        ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""
        lang = ext_lang.get(ext, "text")
        c_hash = hashlib.sha256(data).hexdigest()
        decoded_files.append((path, lang, text_content))

        cf = CodeFile(
            snapshot_id=snapshot.id,
            path=path[:1000],
            language=lang,
            size_bytes=len(data),
            line_count=len(lines),
            content_hash=c_hash,
            content=text_content,
        )
        db.add(cf)
        db.flush()

        seen_syms_in_file: set[tuple[str, int]] = set()
        facts = _python_archive_facts(path, text_content, all_paths_set) if lang == "python" else None
        if facts is not None:
            declarations, python_targets[path] = facts
            for kind, name, first, last in declarations:
                db.add(Symbol(file_id=cf.id, snapshot_id=snapshot.id, kind=kind, name=name[:500],
                              qualified_name=f"{path}:{name}"[:1000], line_start=first, line_end=last))
            total_symbols += len(declarations)
        elif lang in ("java", "csharp", "php"):
            for m in oo_type_re.finditer(text_content):
                line_no = text_content[:m.start()].count("\n") + 1
                sym_kind = (m.group(1) or "class").lower()
                sym_name = (m.group(2) or "")[:500]
                if sym_name and (sym_name, line_no) not in seen_syms_in_file:
                    seen_syms_in_file.add((sym_name, line_no))
                    db.add(Symbol(
                        file_id=cf.id, snapshot_id=snapshot.id, kind=sym_kind, name=sym_name,
                        qualified_name=f"{path}:{sym_name}"[:1000], line_start=line_no,
                        line_end=min(len(lines), line_no + 20),
                    ))
                    total_symbols += 1
            if lang == "php":
                # PHP also permits top-level functions; class/method matches
                # above are de-duplicated by (name, line).
                for m in sym_re.finditer(text_content):
                    line_no = text_content[:m.start()].count("\n") + 1
                    sym_kind = (m.group(1) or "function").lower()
                    sym_name = (m.group(2) or m.group(3) or "")[:500]
                    if not sym_name or (sym_name, line_no) in seen_syms_in_file:
                        continue
                    seen_syms_in_file.add((sym_name, line_no))
                    db.add(Symbol(file_id=cf.id, snapshot_id=snapshot.id, kind=sym_kind, name=sym_name,
                                  qualified_name=f"{path}:{sym_name}"[:1000], line_start=line_no,
                                  line_end=min(len(lines), line_no + 20)))
                    total_symbols += 1
            for m in oo_method_re.finditer(text_content):
                line_no = text_content[:m.start()].count("\n") + 1
                sym_name = (m.group(1) or "")[:500]
                if sym_name and sym_name not in ("if", "for", "while", "switch", "catch", "using", "return") and (sym_name, line_no) not in seen_syms_in_file:
                    seen_syms_in_file.add((sym_name, line_no))
                    db.add(Symbol(
                        file_id=cf.id, snapshot_id=snapshot.id, kind="function", name=sym_name,
                        qualified_name=f"{path}:{sym_name}"[:1000], line_start=line_no,
                        line_end=min(len(lines), line_no + 12),
                    ))
                    total_symbols += 1
        elif lang == "sql":
            for m in sql_table_re.finditer(text_content):
                line_no = text_content[:m.start()].count("\n") + 1
                sym_name = (m.group(1) or "")[:500]
                if sym_name and (sym_name, line_no) not in seen_syms_in_file:
                    seen_syms_in_file.add((sym_name, line_no))
                    db.add(Symbol(
                        file_id=cf.id, snapshot_id=snapshot.id, kind="table", name=sym_name,
                        qualified_name=f"{path}:{sym_name}"[:1000], line_start=line_no,
                        line_end=min(len(lines), line_no + 12),
                    ))
                    total_symbols += 1
        else:
            for m in sym_re.finditer(text_content):
                line_no = text_content[:m.start()].count("\n") + 1
                sym_kind = (m.group(1) or "function").lower()
                if sym_kind == "def" or sym_kind == "func":
                    sym_kind = "function"
                sym_name = (m.group(2) or m.group(3) or "")[:500]
                if not sym_name or (sym_name, line_no) in seen_syms_in_file:
                    continue
                seen_syms_in_file.add((sym_name, line_no))
                db.add(Symbol(
                    file_id=cf.id,
                    snapshot_id=snapshot.id,
                    kind=sym_kind,
                    name=sym_name,
                    qualified_name=f"{path}:{sym_name}"[:1000],
                    line_start=line_no,
                    line_end=min(len(lines), line_no + 12),
                ))
                total_symbols += 1

        step = 80
        for start_idx in range(0, max(1, len(lines)), step):
            chunk_lines = lines[start_idx:start_idx + step]
            chunk_txt = "\n".join(chunk_lines) or path
            vec = hash_vector(chunk_txt)
            db.add(Chunk(
                snapshot_id=snapshot.id,
                file_id=cf.id,
                path=path[:1000],
                symbol_name=None,
                line_start=start_idx + 1,
                line_end=max(start_idx + 1, start_idx + len(chunk_lines)),
                content_hash=hashlib.sha256(chunk_txt.encode("utf-8", errors="replace")).hexdigest(),
                content=chunk_txt,
                vector_json=json.dumps(vec),
            ))
            total_chunks += 1

    # Extract static import dependencies (with tsconfig @/ alias resolution + cross-layer API edges)
    import posixpath
    from .essential_intel import extract_e2e_flows, parse_ts_aliases_from_map, resolve_js_ts_import

    file_text_map = {p: tc for p, _lg, tc in decoded_files}
    alias_map = parse_ts_aliases_from_map(file_text_map)
    dep_seen: set[tuple[str, str]] = set()
    for path, lang, text_content in decoded_files:
        base_dir = posixpath.dirname(path)
        targets: list[str] = []
        if path in python_targets:
            targets = python_targets[path]
        elif lang == "python":
            for m in py_import_re.finditer(text_content):
                mod = (m.group(1) or m.group(2) or "").strip()
                if not mod:
                    continue
                if mod.startswith("."):
                    dots = len(mod) - len(mod.lstrip("."))
                    rel = mod.lstrip(".").replace(".", "/")
                    cur = base_dir
                    for _ in range(dots - 1):
                        cur = posixpath.dirname(cur)
                    cand_base = posixpath.normpath(posixpath.join(cur, rel)) if rel else cur
                    for suffix in (".py", "/__init__.py"):
                        if (cand_base + suffix) in all_paths_set:
                            targets.append(cand_base + suffix)
                            break
                else:
                    mod_path = mod.replace(".", "/")
                    for cand in (f"{mod_path}.py", f"{mod_path}/__init__.py", f"src/{mod_path}.py", f"backend/{mod_path}.py"):
                        if cand in all_paths_set:
                            targets.append(cand)
                            break
        elif lang in ("javascript", "typescript", "vue"):
            for m in js_import_re.finditer(text_content):
                spec = m.group(1).strip()
                resolved_target = resolve_js_ts_import(path, spec, all_paths_set, alias_map=alias_map)
                if resolved_target:
                    targets.append(resolved_target)
        elif lang == "php":
            for m in php_include_re.finditer(text_content):
                raw = m.group(1).replace("\\", "/")
                candidate = posixpath.normpath(posixpath.join(base_dir, raw))
                if candidate in all_paths_set and candidate != path:
                    targets.append(candidate)
                else:
                    tail = raw.lstrip("./").casefold()
                    matches = sorted(p for p in all_paths_set if p.casefold().endswith("/" + tail))
                    if len(matches) == 1 and matches[0] != path:
                        targets.append(matches[0])
            for m in php_use_re.finditer(text_content):
                tail = m.group(1).replace("\\", "/").strip("/").casefold() + ".php"
                matches = sorted(p for p in all_paths_set if p.casefold().endswith("/" + tail))
                if len(matches) == 1 and matches[0] != path:
                    targets.append(matches[0])
        elif lang == "java":
            for m in java_import_re.finditer(text_content):
                tail = m.group(1).replace(".", "/").casefold() + ".java"
                matches = sorted(p for p in all_paths_set if p.casefold().endswith("/" + tail))
                if len(matches) == 1 and matches[0] != path:
                    targets.append(matches[0])
        elif lang == "csharp":
            namespaces = {m.group(1) for m in csharp_using_re.finditer(text_content)}
            if namespaces:
                declared = []
                for target_path, target_lang, target_text in decoded_files:
                    if target_path == path or target_lang != "csharp":
                        continue
                    found_namespaces = {m.group(1) for m in csharp_namespace_re.finditer(target_text)}
                    if not namespaces.intersection(found_namespaces):
                        continue
                    type_names = _re.findall(
                        r"\b(?:class|interface|struct|record|enum)\s+([A-Za-z_][A-Za-z0-9_]*)", target_text
                    )
                    if any(_re.search(r"\b" + _re.escape(name) + r"\b", text_content) for name in type_names):
                        declared.append(target_path)
                targets.extend(declared)
        for tgt in targets:
            if tgt != path and (path, tgt) not in dep_seen:
                dep_seen.add((path, tgt))
                db.add(Dependency(
                    snapshot_id=snapshot.id,
                    source_path=path[:1000],
                    target_path=tgt[:1000],
                    kind="import",
                    evidence_type="static",
                    confidence=1.0,
                ))

    e2e_pack = extract_e2e_flows(decoded_files, list(dep_seen), sha)
    for edge in e2e_pack.get("cross_layer_edges", []):
        src, tgt = edge["source"], edge["target"]
        if src != tgt and (src, tgt) not in dep_seen:
            dep_seen.add((src, tgt))
            db.add(Dependency(
                snapshot_id=snapshot.id,
                source_path=src[:1000],
                target_path=tgt[:1000],
                kind=edge["kind"],
                evidence_type="static",
                confidence=0.9,
            ))

    snapshot.file_count = len(candidates)
    snapshot.symbol_count = total_symbols
    snapshot.dependency_count = len(dep_seen)
    snapshot.chunk_count = total_chunks

    job = AnalysisJob(
        repository_id=repo.id,
        tenant_id=tenant_id,
        requested_ref=branch_tag,
        status="completed",
        phase="completed",
        progress=100,
        files_processed=len(candidates),
        files_total=len(candidates) + len(skipped_files),
        skipped_files_json=json.dumps(skipped_files, ensure_ascii=False),
        snapshot_id=snapshot.id,
    )
    db.add(job)
    db.commit()

    return {
        "repository_id": repo.id,
        "job_id": job.id,
        "file_count": len(candidates),
        "symbol_count": total_symbols,
        "dependency_count": len(dep_seen),
    }


@app.post("/api/repos/{repo_id}/sync")
def sync_repository(repo_id: str, payload: SyncRequest, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    if repo.tenant_id not in PUBLIC_TENANTS:
        require_owned_repo(repo, user)
    else:
        repo_access(repo, user)
    return _job_dict(_queue_repo_sync(db, repo, payload.ref))


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    job = db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job_access(job, user)
    return _job_dict(job, db)


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_job(
    job_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Dừng phân tích (mode='keep': giữ kết quả đã có; mode='abort': hủy toàn bộ)."""
    job = db.scalar(select(AnalysisJob).where(AnalysisJob.id == job_id).with_for_update())
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    require_owned_job(job, user)
    if job.status not in ("queued", "running"):
        return _job_dict(job, db)
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass
    mode = str(body.get("mode") or "keep").strip().lower()
    if mode not in ("keep", "abort"):
        mode = "keep"

    repo = db.get(Repository, job.repository_id)
    job.status = "cancelled"
    job.cancelled_mode = mode
    job.phase = "cancelled_keep" if mode == "keep" else "cancelled_abort"
    if repo:
        repo.status = "partial" if mode == "keep" else "cancelled"
    db.commit()
    return _job_dict(job, db)


@app.get("/api/jobs/{job_id}/stream")
async def stream_job_progress(
    job_id: str,
    user: Optional[User] = Depends(get_sse_user_optional),
):
    """Luồng SSE cập nhật tiến độ phân tích realtime."""
    async def _gen():
        last_payload = ""
        for _ in range(180):
            with SessionLocal() as db:
                job = db.get(AnalysisJob, job_id)
                if not job:
                    yield f"event: error\ndata: {json.dumps({'detail': 'Job not found'})}\n\n"
                    return
                job_access(job, user)
                data = _job_dict(job, db)
                # Serialize datetimes
                for k in ("created_at", "updated_at"):
                    if data.get(k) is not None and hasattr(data[k], "isoformat"):
                        data[k] = data[k].isoformat()
                encoded = json.dumps(data, ensure_ascii=False)
                if encoded != last_payload:
                    yield f"event: progress\ndata: {encoded}\n\n"
                    last_payload = encoded
                if job.status in ("completed", "failed", "cancelled"):
                    return
            await asyncio.sleep(1.0)

    return StreamingResponse(_gen(), media_type="text/event-stream")


@app.get("/api/repos/{repo_id}")
def get_repository(repo_id: str, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshots = db.scalars(select(Snapshot).where(
        Snapshot.repository_id == repo_id, Snapshot.status == "ready"
    ).order_by(Snapshot.created_at.desc(), Snapshot.id.desc()).limit(12)).all()
    active = db.scalar(select(AnalysisJob).where(AnalysisJob.repository_id == repo_id,
        AnalysisJob.status.in_(["running", "queued"])).order_by(AnalysisJob.created_at.desc()).limit(1)) if repo.status in ("queued", "running") else None
    snap = snapshots[0] if snapshots else None
    is_owner = bool(user and owned(repo.tenant_id, getattr(user, "_current_tenant_id", None)))
    is_shared_view = bool(has_valid_share_token(repo) and not is_owner)
    return {
        "active_job": _job_dict(active) if active else None,
        "snapshot_history": [_snapshot_dict(row) for row in reversed(snapshots)],
        "id": repo.id,
        "owner": repo.owner,
        "name": repo.name,
        "display_name": getattr(repo, "display_name", None),
        "canonical_url": repo.canonical_url,
        "status": repo.status,
        "is_owner": is_owner,
        "is_shared_view": is_shared_view,
        "share_enabled": bool(getattr(repo, "share_token", None)),
        "share_token": getattr(repo, "share_token", None) if is_owner else None,
        "snapshot": _snapshot_dict(snap) if snap else None,
    }


def _read_snapshot(db: Session, repo_id: str, commit_sha: str | None) -> Snapshot:
    snapshot = latest_snapshot(db, repo_id) if commit_sha is None else db.scalar(
        select(Snapshot).where(Snapshot.repository_id == repo_id, Snapshot.commit_sha == commit_sha, Snapshot.status == "ready")
    )
    if commit_sha is not None and not snapshot:
        raise HTTPException(status_code=404, detail="Cited revision not found")
    if not snapshot:
        raise HTTPException(status_code=409, detail="Repository has no completed snapshot")
    return snapshot


@app.get("/api/repos/{repo_id}/files")
def get_files(repo_id: str, limit: int = Query(default=200, ge=1, le=1000), offset: int = Query(default=0, ge=0),
              commit_sha: str | None = None, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot = _read_snapshot(db, repo_id, commit_sha)
    rows = db.execute(select(CodeFile.id, CodeFile.path, CodeFile.language, CodeFile.size_bytes, CodeFile.line_count,
        CodeFile.content_hash).where(CodeFile.snapshot_id == snapshot.id).order_by(CodeFile.path).offset(offset).limit(limit)).all()
    return [{
        "id": f.id, "path": f.path, "language": f.language, "size_bytes": f.size_bytes,
        "line_count": f.line_count, "content_hash": f.content_hash,
    } for f in rows]


@app.get("/api/repos/{repo_id}/search")
def search_snapshot(repo_id: str, q:str=Query(min_length=2,max_length=160), commit_sha:str=Query(min_length=1),
                    db:Session=Depends(get_db),user:Optional[User]=Depends(get_current_user_optional)):
    repo=db.get(Repository,repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(404,"Repository not found")
    repo_access(repo,user)
    snap=_read_snapshot(db,repo_id,commit_sha)
    query=select(CodeFile.path,CodeFile.content).where(CodeFile.snapshot_id==snap.id,
        CodeFile.content.icontains(q,autoescape=True)).order_by(CodeFile.path).execution_options(yield_per=20)
    results=[]
    term=q.casefold()
    for path,source in db.execute(query):
        for i,line in enumerate(source.splitlines(),1):
            if term in line.casefold():
                results.append({"path":path,"line_start":i,"line_end":i,"commit_sha":snap.commit_sha})
                if len(results)==101:
                    return {"hits":results[:100],"more":True}
    return {"hits":results,"more":False}


@app.get("/api/repos/{repo_id}/file")
def get_file(repo_id: str, path: str = Query(min_length=1, max_length=1000), commit_sha: str | None = None, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot = _read_snapshot(db, repo_id, commit_sha)
    # Database lookup only: user input is never interpreted as a filesystem path.
    row = db.scalar(select(CodeFile).where(CodeFile.snapshot_id == snapshot.id, CodeFile.path == path).limit(1))
    if not row:
        raise HTTPException(status_code=404, detail="File not found in analyzed snapshot")
    return {
        "path": row.path,
        "language": row.language,
        "content": row.content,
        "line_count": row.line_count,
        "commit_sha": snapshot.commit_sha,
    }


@app.get("/api/repos/{repo_id}/summary")
def repo_summary(
    repo_id: str,
    lang: str = Query(default="vi"),
    enrich: bool = Query(default=False),
    commit_sha: str | None = None,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot = _read_snapshot(db, repo_id, commit_sha)

    return snapshot_summary(db, repo, snapshot, lang, enrich)


def snapshot_summary(db, repo, snapshot, lang="vi", enrich=False):
    repo_id = repo.id
    if not enrich and snapshot.summary_json:
        try:
            cached = json.loads(snapshot.summary_json)
            if cached.get("schema_version") == 5 and cached.get("lang") == lang:
                return cached
        except (ValueError, AttributeError):
            pass
    files = list(db.scalars(select(CodeFile).where(CodeFile.snapshot_id == snapshot.id)).all())
    lang_counts: dict[str, int] = {}
    dir_counts: dict[str, int] = {}
    readme_text = ""
    readme_path: Optional[str] = None
    manifest_desc = ""
    manifest_source: Optional[str] = None
    tech_stack: set[str] = set()
    key_files: list[str] = []
    package_deps: list[str] = []
    tech_categories: dict[str, list[str]] = {
        "frontend": [],
        "mobile_desktop": [],
        "backend": [],
        "database": [],
        "devops_testing": [],
    }

    def _add_cat(cat: str, name: str):
        tech_stack.add(name)
        if name not in tech_categories[cat]:
            tech_categories[cat].append(name)

    from .architecture_layers import (
        TECH_DISPLAY_LANGS,
        classify_architecture_layers,
        display_language,
        infer_file_language,
    )
    for f in files:
        l = infer_file_language(f.path, f.language)
        if l and l != "unknown":
            lang_counts[l] = lang_counts.get(l, 0) + 1
        if l in ("css", "scss", "sass", "less"):
            _add_cat("frontend", display_language(l))
        elif l in ("html", "vue", "svelte", "astro", "razor", "jsp", "aspnet", "blade"):
            _add_cat("frontend", display_language(l))
        elif l == "php" and ("/views/" in f"/{f.path.lower()}" or "<html" in (f.content or "")[:1500].lower()):
            _add_cat("frontend", "HTML")
        parts = f.path.split("/")
        if len(parts) > 1:
            dir_counts[parts[0]] = dir_counts.get(parts[0], 0) + 1
        lower = f.path.lower()
        if lower in ("readme.md", "readme.rst", "readme.txt") and not readme_text:
            readme_text = (f.content or "")[:1500]
            readme_path = f.path
        if lower.endswith((
            "package.json", "composer.json", "gemfile", "requirements.txt", "pyproject.toml", "dockerfile",
            "docker-compose.yml", "go.mod", "cargo.toml", "pubspec.yaml", "androidmanifest.xml",
            "pom.xml", "build.gradle", "appsettings.json", "web.xml", ".csproj", ".sln",
        )):
            key_files.append(f.path)
            content_low = (f.content or "").lower()
            import re as _re_kw
            for kw, label, cat in (
                ("next", "Next.js", "frontend"),
                ("react-native", "React Native", "mobile_desktop"),
                ("expo", "Expo", "mobile_desktop"),
                ("flutter", "Flutter", "mobile_desktop"),
                ("electron", "Electron", "mobile_desktop"),
                ("tauri", "Tauri", "mobile_desktop"),
                ("react", "React", "frontend"),
                ("vue", "Vue.js", "frontend"),
                ("angular", "Angular", "frontend"),
                ("svelte", "Svelte", "frontend"),
                ("vite", "Vite", "frontend"),
                ("tailwind", "Tailwind CSS", "frontend"),
                ("bootstrap", "Bootstrap", "frontend"),
                ("typescript", "TypeScript", "frontend"),
                ("laravel", "Laravel", "backend"),
                ("symfony", "Symfony", "backend"),
                ("codeigniter", "CodeIgniter", "backend"),
                ("wordpress", "WordPress", "backend"),
                ("fastapi", "FastAPI", "backend"),
                ("django", "Django", "backend"),
                ("flask", "Flask", "backend"),
                ("express", "Express.js", "backend"),
                ("nestjs", "NestJS", "backend"),
                ("uvicorn", "Uvicorn", "backend"),
                ("pydantic", "Pydantic", "backend"),
                ("aspnetcore", "ASP.NET Core", "backend"),
                ("microsoft.aspnetcore", "ASP.NET Core", "backend"),
                ("spring", "Spring Boot", "backend"),
                ("servlet", "Java Servlet", "backend"),
                ("jsp", "JSP", "frontend"),
                ("entityframework", "Entity Framework", "database"),
                ("sqlalchemy", "SQLAlchemy", "database"),
                ("prisma", "Prisma", "database"),
                ("mongoose", "Mongoose", "database"),
                ("postgres", "PostgreSQL", "database"),
                ("mysql", "MySQL", "database"),
                ("mariadb", "MariaDB", "database"),
                ("sqlserver", "SQL Server", "database"),
                ("sqlite", "SQLite", "database"),
                ("redis", "Redis", "database"),
                ("pytest", "Pytest", "devops_testing"),
                ("jest", "Jest", "devops_testing"),
                ("vitest", "Vitest", "devops_testing"),
                ("phpunit", "PHPUnit", "devops_testing"),
                ("docker", "Docker", "devops_testing"),
            ):
                if _re_kw.search(rf'(?:^|[^a-z0-9]){_re_kw.escape(kw)}(?:[^a-z0-9]|$)', content_low):
                    _add_cat(cat, label)
            if lower.endswith("pom.xml"):
                _add_cat("devops_testing", "Maven")
                _add_cat("backend", "Java")
            elif lower.endswith("composer.json"):
                _add_cat("backend", "PHP")
            elif lower.endswith(".csproj"):
                _add_cat("backend", "C# / .NET")
                if "razor" in content_low or "mvc" in content_low or "web" in content_low:
                    _add_cat("backend", "ASP.NET Core")
        if lower.endswith(".php"):
            _add_cat("backend", "PHP")
            c_low = (f.content or "").lower()
            if "mysqli" in c_low or "mysql:" in c_low or "pdo(" in c_low:
                _add_cat("database", "MySQL / PDO")
            if "bootstrap" in c_low:
                _add_cat("frontend", "Bootstrap")
            if lower.endswith(".blade.php"):
                _add_cat("backend", "Laravel")
                _add_cat("frontend", "Blade")
            elif "<html" in c_low or "<form" in c_low or "/views/" in f"/{lower}" or "/pages/" in f"/{lower}":
                _add_cat("frontend", "HTML/PHP Views")
        elif lower.endswith(".jsp"):
            _add_cat("frontend", "JSP")
            _add_cat("backend", "Java")
        elif lower.endswith((".cshtml", ".razor")):
            _add_cat("frontend", "Razor / CSHTML")
            _add_cat("backend", "ASP.NET Core")
        elif lower.endswith(".cs"):
            _add_cat("backend", "C#")
        elif lower.endswith(".sql"):
            c_low = (f.content or "").lower()
            if "auto_increment" in c_low or "engine=innodb" in c_low or "mysql" in c_low:
                _add_cat("database", "MySQL")
            elif "serial primary key" in c_low or "jsonb" in c_low:
                _add_cat("database", "PostgreSQL")

            if lower.endswith("package.json"):
                try:
                    pkg = json.loads(f.content or "{}")
                    if not manifest_desc and isinstance(pkg.get("description"), str) and pkg["description"].strip():
                        manifest_desc = pkg["description"].strip()[:360]
                        manifest_source = f.path
                    for dep_key in ("dependencies", "devDependencies"):
                        for dep_name in (pkg.get(dep_key) or {}).keys():
                            if dep_name not in package_deps:
                                package_deps.append(dep_name)
                except Exception:
                    pass
            elif lower.endswith(("pyproject.toml", "cargo.toml")) and not manifest_desc:
                m_desc = _re_kw.search(r'(?m)^description\s*=\s*["\']([^"\']+)["\']', f.content or "")
                if m_desc:
                    manifest_desc = m_desc.group(1).strip()[:360]
                    manifest_source = f.path
            elif lower.endswith("requirements.txt"):
                for line in (f.content or "").splitlines():
                    ln = line.strip().split("==")[0].split(">=")[0].split("<=")[0].split("[")[0].strip()
                    if ln and not ln.startswith("#") and ln not in package_deps:
                        package_deps.append(ln)

    total_lang_files = sum(v for k, v in lang_counts.items() if k.lower() != "text") or sum(lang_counts.values()) or 1
    filtered_langs = [(k, v) for k, v in lang_counts.items() if k.lower() != "text"] or list(lang_counts.items())
    top_langs = sorted(filtered_langs, key=lambda x: x[1], reverse=True)[:12]
    languages_out = [
        {"name": display_language(k), "files": v, "percent": round((v * 100.0) / total_lang_files, 1)}
        for k, v in top_langs
    ]
    tech_lower_seen = {t.lower() for t in tech_stack}
    for l_name, _ in top_langs[:6]:
        disp = display_language(l_name)
        if l_name.lower() in TECH_DISPLAY_LANGS:
            if disp.lower() not in tech_lower_seen:
                tech_stack.add(disp)
                tech_lower_seen.add(disp.lower())

    top_dirs = sorted(dir_counts.items(), key=lambda x: x[1], reverse=True)[:8]
    symbols = list(db.scalars(select(Symbol).where(Symbol.snapshot_id == snapshot.id).limit(40)).all())
    symbol_names = [s.name for s in symbols[:12]]

    # Extract concrete features / endpoints / pages from scanned files
    import re as _re
    detected_features: list[str] = []
    ui_pages: list[dict] = []
    api_endpoints: list[str] = []
    has_html_pages = False
    is_example_path = lambda p: any(seg in p.lower().split("/") for seg in ("examples", "example", "tests", "test", "docs", "fixtures"))
    for f in files:
        content = f.content or ""
        if is_example_path(f.path):
            continue
        for m in _re.finditer(r'@(?:app|router)\.(get|post|put|patch|delete)\(\s*["\']([^"\']+)["\']', content):
            ep = f"{m.group(1).upper()} {m.group(2)}"
            if ep not in api_endpoints:
                api_endpoints.append(ep)
            detected_features.append(f"API {ep}")
        for m in _re.finditer(r'(?:app|router)\.(get|post|put|patch|delete)\(\s*["\']([^"\']+)["\']', content):
            ep = f"{m.group(1).upper()} {m.group(2)}"
            if ep not in api_endpoints:
                api_endpoints.append(ep)
            detected_features.append(f"API {ep}")
        for m in _re.finditer(r'@(?:WebServlet|RequestMapping|GetMapping|PostMapping|PutMapping|DeleteMapping)\(\s*(?:value\s*=\s*)?["\']([^"\']+)["\']', content):
            ep = f"ROUTE {m.group(1)}"
            if ep not in api_endpoints:
                api_endpoints.append(ep)
            detected_features.append(f"Servlet/API {m.group(1)}")
        for m in _re.finditer(r'\[(HttpGet|HttpPost|HttpPut|HttpDelete|HttpPatch|Route)\(\s*["\']([^"\']+)["\']\s*\)\]', content):
            verb = "ROUTE" if m.group(1) == "Route" else m.group(1).replace("Http", "").upper()
            ep = f"{verb} {m.group(2)}"
            if ep not in api_endpoints:
                api_endpoints.append(ep)
            detected_features.append(f"API {ep}")
        if f.path.lower().endswith(".php"):
            for m in _re.finditer(r"Route::(get|post|put|patch|delete|any)\(\s*['\"]([^'\"]+)['\"]", content, _re.I):
                ep = f"{m.group(1).upper()} {m.group(2)}"
                if ep not in api_endpoints:
                    api_endpoints.append(ep)
                detected_features.append(f"Route {ep}")
            p_low_php = f.path.lower()
            base_php = p_low_php.rsplit("/", 1)[-1]
            if not base_php.startswith("_") and ("controller" in p_low_php or "/api/" in f"/{p_low_php}" or "/admin/" in f"/{p_low_php}" or "/auth/" in f"/{p_low_php}"):
                route_php = "/" + p_low_php
                ep = f"PHP {route_php}"
                if ep not in api_endpoints:
                    api_endpoints.append(ep)
            if not base_php.startswith("_") and ("<html" in content.lower() or "<form" in content.lower() or "/views/" in f"/{p_low_php}" or "/pages/" in f"/{p_low_php}" or base_php in ("index.php", "login.php", "register.php", "checkout.php", "cart.php", "product.php")):
                has_html_pages = True
                ui_pages.append({"route": "/" + f.path, "file_path": f.path})
        if f.path.endswith(("page.tsx", "page.jsx", "page.ts", "page.js")):
            route = "/" + _re.sub(r"^(?:frontend/)?(?:src/)?app/", "", f.path)
            route = _re.sub(r"/?page\.(tsx|jsx|ts|js)$", "", route) or "/"
            if not route.startswith("/"):
                route = "/" + route
            ui_pages.append({"route": route, "file_path": f.path})
            detected_features.append(f"Trang giao diện {route}" if lang != "en" else f"UI Page {route}")
        elif f.path.endswith((".jsp", ".cshtml", ".razor")) and not f.path.split("/")[-1].startswith("_"):
            has_html_pages = True
            route = "/" + f.path.split("/")[-1]
            ui_pages.append({"route": route, "file_path": f.path})
            detected_features.append(f"Trang giao diện {route}" if lang != "en" else f"UI Page {route}")
        elif f.path.endswith(".html") and "node_modules" not in f.path:
            has_html_pages = True
            route = "/" + f.path.split("/")[-1]
            ui_pages.append({"route": route, "file_path": f.path})
            detected_features.append(f"Trang web {route}" if lang != "en" else f"Web Page {route}")

    # Domain capability detection (specific business domains require >= 2 distinct domain signals to avoid false positives like library/ or doctor.py)
    domain_capabilities: list[dict] = []
    cap_rules = [
        (
            "code_intel",
            ("archaeologist", "codefile", "qlora", "chunking", "security_audit", "erd_extractor"),
            "Phân tích & Khảo cổ Mã nguồn AI" if lang != "en" else "AI Codebase Intelligence",
            "Quét kho GitHub và tệp ZIP/RAR, bóc tách AST, dựng đồ thị phụ thuộc, kiểm định bảo mật và hỏi đáp AI có dẫn chứng."
            if lang != "en"
            else "Scans GitHub repositories and ZIP/RAR archives, parses AST, maps dependencies, audits security, and runs cited AI Q&A.",
            2,
        ),
        (
            "todo_task",
            ("todo", "todomvc", "task", "checklist", "kanban", "sprint"),
            "Quản lý Công việc & Danh sách Việc cần làm (Todo)" if lang != "en" else "Task & Todo Management",
            "Tạo mới, đánh dấu hoàn thành, lọc trạng thái và quản lý danh sách công việc cần làm."
            if lang != "en"
            else "Create, toggle completion, filter, and manage todo/task items.",
            1,
        ),
        (
            "repair_warranty",
            ("repair", "quotation", "stockmovement", "stock", "invoice", "warranty", "technician", "ticket"),
            "Tiếp nhận Sửa chữa, Báo giá & Kho linh kiện" if lang != "en" else "Repair Tickets, Quotations & Inventory",
            "Quản lý phiếu tiếp nhận sửa chữa, lập báo giá, điều chuyển kho linh kiện và xuất hóa đơn."
            if lang != "en"
            else "Manages repair tickets, quotations, spare-part stock movements, and invoice printing.",
            2,
        ),
        (
            "library",
            ("book", "borrow", "loan", "isbn", "reader", "return_book", "librarian"),
            "Quản lý Thư viện & Mượn/Trả sách" if lang != "en" else "Library & Book Lending",
            "Quản lý đầu sách, tra cứu danh mục, đăng ký mượn/trả sách và theo dõi độc giả."
            if lang != "en"
            else "Manages books, catalog search, borrow/return workflows, and reader records.",
            2,
        ),
        (
            "commerce",
            ("cake", "bakery", "product", "cart", "checkout", "shopping", "payment", "stripe", "paypal", "vnpay", "momo", "wishlist", "invoice", "storefront", "ecommerce", "add_to_cart", "order_item", "category"),
            "Sản phẩm, Giỏ hàng & Đặt hàng" if lang != "en" else "Products, Cart & Orders",
            "Quản lý danh mục sản phẩm, giỏ hàng, đặt đơn hàng và thanh toán."
            if lang != "en"
            else "Manages product catalogs, shopping cart, orders, and checkout.",
            2,
        ),
        (
            "language_learning",
            ("korean", "hangul", "haneul", "topik", "vocab", "vocabulary", "flashcard", "grammar", "pronunciation", "listening", "speaking", "kanji", "jlpt", "ielts", "toeic", "dictionary", "word", "alphabet"),
            "Học Ngoại ngữ, Từ vựng & Ngữ pháp" if lang != "en" else "Language Learning, Vocabulary & Grammar",
            "Cung cấp bài học từ vựng, ngữ pháp, luyện nghe/phát âm, flashcard và bài luyện tập ngoại ngữ."
            if lang != "en"
            else "Provides vocabulary lessons, grammar guides, flashcards, pronunciation/listening practice, and drills.",
            2,
        ),
        (
            "education",
            ("course", "lesson", "student", "quiz", "enrollment", "classroom", "assignment", "grade", "exam", "exercise"),
            "Khóa học, Bài giảng & Học viên" if lang != "en" else "Courses, Lessons & Learning",
            "Quản lý khóa học, bài giảng, học viên đăng ký và chấm điểm bài kiểm tra."
            if lang != "en"
            else "Manages courses, lessons, student enrollments, and quizzes/grading.",
            2,
        ),
        (
            "healthcare",
            ("patient", "clinic", "medical", "prescription", "diagnosis", "appointment"),
            "Phòng khám, Bệnh nhân & Đặt lịch" if lang != "en" else "Clinic, Patients & Appointments",
            "Quản lý hồ sơ bệnh nhân, bác sĩ, đơn thuốc và đặt lịch khám."
            if lang != "en"
            else "Manages patient records, doctors, prescriptions, and appointments.",
            2,
        ),
        (
            "cms_blog",
            ("article", "post", "blog", "comment", "publish", "editorial", "newsletter"),
            "Bài viết, Tin tức & Bình luận" if lang != "en" else "Articles, Posts & CMS",
            "Đăng tải bài viết/tin tức, phân loại chuyên mục và quản lý bình luận."
            if lang != "en"
            else "Publishes articles/posts, manages categories, and handles comments.",
            2,
        ),
        (
            "booking",
            ("booking", "reservation", "hotel", "flight", "schedule", "room"),
            "Đặt lịch, Đặt phòng & Vé" if lang != "en" else "Booking & Reservations",
            "Tìm kiếm lịch trống, đặt chỗ/vé và quản lý trạng thái đặt lịch."
            if lang != "en"
            else "Handles availability search, reservations, and booking management.",
            2,
        ),
        (
            "auth",
            ("auth", "login", "register", "signup", "signin", "logout", "oauth", "jwt", "session", "password"),
            "Đăng nhập, Đăng ký & Xác thực" if lang != "en" else "Login, Registration & Auth",
            "Quản lý đăng nhập, đăng ký tài khoản, phiên làm việc và phân quyền truy cập."
            if lang != "en"
            else "Handles user login, sign-up, session tokens, and access control.",
            1,
        ),
        (
            "ai_search",
            ("analyze", "analysis", "retrieval", "rag", "embedding", "llm", "chat", "vector", "recommend", "predict"),
            "Tìm kiếm Thông minh & Trợ lý AI" if lang != "en" else "Smart Search & AI Assistant",
            "Tìm kiếm dữ liệu/mã nguồn thông minh và hỏi đáp trực tiếp với trợ lý AI."
            if lang != "en"
            else "Smart search and interactive AI assistant workflows.",
            1,
        ),
        (
            "admin_report",
            ("admin", "dashboard", "analytics", "report", "export", "docx", "audit", "metrics"),
            "Quản trị, Thống kê & Xuất báo cáo" if lang != "en" else "Dashboard, Analytics & Reports",
            "Bảng điều khiển quản trị, tổng hợp số liệu và xuất báo cáo."
            if lang != "en"
            else "Admin dashboards, metrics tracking, and report generation.",
            1,
        ),
        (
            "user_profile",
            ("profile", "account", "member", "notification", "user_settings"),
            "Tài khoản & Hồ sơ người dùng" if lang != "en" else "User Profile & Settings",
            "Quản lý thông tin người dùng, hồ sơ cá nhân và cấu hình hệ thống."
            if lang != "en"
            else "Manages user profiles, account details, and system settings.",
            1,
        ),
        (
            "cli",
            ("cli", "command", "option", "argument", "terminal", "console", "shell_completion"),
            "Giao diện dòng lệnh (CLI)" if lang != "en" else "Command-Line Interface (CLI)",
            "Cung cấp lệnh terminal, tham số dòng lệnh và công cụ chạy tự động."
            if lang != "en"
            else "Provides CLI commands, options, and terminal automation.",
            1,
        ),
    ]
    symbols_by_file: dict[str, list[str]] = {}
    for sym in symbols:
        sym_path = sym.qualified_name.split(":")[0] if ":" in sym.qualified_name else ""
        if sym_path:
            symbols_by_file.setdefault(sym_path, []).append(sym.name.lower())

    doc_skip_exts = (".md", ".rst", ".txt", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".sql")
    for cid, kws, label, desc, min_distinct_kws in cap_rules:
        matched: list[str] = []
        matched_kws_repo: set[str] = set()
        for f in files:
            if is_example_path(f.path):
                continue
            p_low = f.path.lower()
            if p_low.endswith(doc_skip_exts) or "/docs/" in f"/{p_low}" or "/tests/" in f"/{p_low}" or "/migrations/" in f"/{p_low}":
                continue
            if min_distinct_kws >= 2 and p_low.startswith("scripts/"):
                continue
            path_tokens = set(_re.split(r"[/._\-]+", p_low))
            sym_text = " ".join(symbols_by_file.get(f.path, []))
            file_hits = [
                k for k in kws
                if (k in path_tokens or (len(k) >= 6 and k in p_low) or _re.search(rf"\b{_re.escape(k)}\w*\b", sym_text))
            ]
            if file_hits:
                matched.append(f.path)
                matched_kws_repo.update(file_hits)
        if matched and len(matched_kws_repo) >= min_distinct_kws:
            # Prefer backend/logic files first so users see real code handlers, not just UI layouts
            matched.sort(key=lambda p: (
                0 if any(k in p.lower() for k in ("backend/", "api/", "server/", "routes", "service", "controller", "servlet", "worker/", "core/", "main.py")) else 1,
                p.endswith((".css", ".scss")),
                p,
            ))
            domain_capabilities.append({
                "id": cid,
                "title": label,
                "desc": desc,
                "files": matched[:12],
                "count": len(matched),
            })
    if domain_capabilities:
        from .feature_detail import enrich_capabilities
        domain_capabilities = enrich_capabilities(
            domain_capabilities,
            {f.path: f.content or "" for f in files},
            {f.path: f.language or "text" for f in files},
            vi=(lang != "en"),
        )
    if not detected_features and symbol_names:
        detected_features = [f"Module / hàm `{name}`" for name in symbol_names[:8]]
    detected_features = list(dict.fromkeys(detected_features))[:16]

    # Classify whether this is Web, Mobile App, Desktop App, Backend API, or Library/CLI
    is_vi = lang != "en"
    web_cap_ids = {"commerce", "language_learning", "education", "library", "repair_warranty", "healthcare", "booking", "cms_blog", "auth", "admin_report", "todo_task"}
    has_web_caps = any(c["id"] in web_cap_ids for c in domain_capabilities)
    if tech_categories["mobile_desktop"]:
        if any(x in tech_categories["mobile_desktop"] for x in ("Flutter", "React Native", "Expo")):
            app_kind = "mobile"
            app_kind_label = "Ứng dụng Di động (Mobile App)" if is_vi else "Mobile Application"
        else:
            app_kind = "desktop"
            app_kind_label = "Ứng dụng Desktop" if is_vi else "Desktop Application"
    elif ui_pages or has_html_pages or tech_categories["frontend"]:
        if api_endpoints or tech_categories["backend"] or has_web_caps:
            app_kind = "web_fullstack"
            app_kind_label = "Ứng dụng Web" if is_vi else "Web Application"
        else:
            app_kind = "web_frontend"
            app_kind_label = "Ứng dụng Web Giao diện" if is_vi else "Web Frontend"
    elif api_endpoints or tech_categories["backend"] or has_web_caps:
        app_kind = "web_fullstack" if has_web_caps else "backend_api"
        app_kind_label = ("Ứng dụng Web" if is_vi else "Web Application") if has_web_caps else ("Dịch vụ Backend API" if is_vi else "Backend API Service")
    else:
        app_kind = "library"
        app_kind_label = "Thư viện / Công cụ CLI" if is_vi else "Library / CLI Tool"

    # Summarize previous contributors' work
    commits = list(
        db.scalars(
            select(CommitRecord)
            .where(CommitRecord.repository_id == repo_id)
            .order_by(CommitRecord.committed_at.desc().nullslast())
            .limit(80)
        ).all()
    )
    author_map: dict[str, dict] = {}
    for c in commits:
        name = c.author_name or "Unknown"
        entry = author_map.setdefault(name, {"name": name, "commits": 0, "latest_msg": c.message or ""})
        entry["commits"] += 1
    previous_work = sorted(author_map.values(), key=lambda x: x["commits"], reverse=True)[:5]

    is_vi = lang != "en"
    clean_readme = _re.sub(r"```[\s\S]*?```", " ", readme_text)
    clean_readme = _re.sub(r"<[^>]+>", " ", clean_readme)
    clean_readme = _re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", clean_readme)
    clean_readme = _re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", clean_readme)
    clean_readme = _re.sub(r"`([^`]+)`", r"\1", clean_readme)
    clean_readme = _re.sub(r"\*\*([^*]+)\*\*", r"\1", clean_readme)
    clean_readme = _re.sub(r"__([^_]+)__", r"\1", clean_readme)
    clean_readme = clean_readme.replace("**", "").replace("__", "")
    readme_lines: list[str] = []
    for raw_ln in clean_readme.splitlines():
        s = _re.sub(r"\s+", " ", raw_ln).strip()
        if not s or s.startswith(("#", ">", "---", "===", "|")):
            if readme_lines:
                break
            continue
        if _re.match(r"^(?:[-*+]|\d+[.)])\s+", s):
            if readme_lines:
                break
            s = _re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", s).strip()
        if len(s) > 20:
            readme_lines.append(s)
    readme_lead = " ".join(readme_lines)[:320]
    if len(readme_lead) >= 315 and "." in readme_lead:
        readme_lead = readme_lead[: readme_lead.rfind(".") + 1]
    readme_lead = _re.sub(r"\s+\d+\.$", "", readme_lead).strip()

    # Extract concrete entity/model names from model/schema files, PHP/ORM classes, and SQL CREATE TABLE BEFORE domain matching
    entity_names: list[str] = []
    view_titles: list[str] = []
    for f in files:
        fl = f.path.lower()
        if any(k in fl for k in ("model", "schema", "entity", "prisma")):
            for m in _re.finditer(r"^\s*(?:public\s+|internal\s+|final\s+|abstract\s+)?(?:class|model)\s+([A-Z][A-Za-z0-9_]{2,30})\b", f.content or "", _re.M):
                ename = m.group(1)
                if ename not in ("Base", "BaseModel", "Config", "Meta", "Program", "Startup", "Model", "Controller") and ename not in entity_names:
                    entity_names.append(ename)
        if fl.endswith(".sql"):
            for m in _re.finditer(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[A-Za-z_][A-Za-z0-9_]*\.)?[\[\]`\"]?([A-Za-z_][A-Za-z0-9_]*)[\[\]`\"]?", f.content or "", _re.I):
                tname = m.group(1)
                if tname and tname not in entity_names:
                    entity_names.append(tname)
        if fl.endswith((".html", ".htm", ".php", ".cshtml", ".jsp", ".jsx", ".tsx")) and len(view_titles) < 12 and not is_example_path(f.path):
            m_t = _re.search(r"<(?:title|h1)\b[^>]*>(.*?)</(?:title|h1)>", f.content or "", _re.I | _re.S)
            if m_t:
                cleaned_t = " ".join(_re.sub(r"<[^>]+>|\{\{[^}]*\}\}|<\?[\s\S]*?\?>", " ", m_t.group(1)).split()).strip()
                if 3 <= len(cleaned_t) <= 80 and cleaned_t not in view_titles:
                    view_titles.append(cleaned_t)

    # Build specific, concrete domain summary from ALL real code signals (works even with NO README & any language!)
    path_corpus = " ".join(
        f.path.lower() for f in files[:220]
        if not is_example_path(f.path) and not f.path.lower().endswith((".md", ".txt", ".lock", ".json"))
    )
    domain_corpus = " ".join([
        (repo.display_name or "").lower(),
        (repo.name or "").lower(),
        path_corpus,
        " ".join(e.lower() for e in entity_names[:30]),
        " ".join(ep.lower() for ep in api_endpoints[:50]),
        " ".join(s.name.lower() for s in symbols[:60]),
        " ".join(t.lower() for t in view_titles[:12]),
    ])
    domain_profiles = [
        (
            ("archaeologist", "snapshot", "codefile", "dependency", "chunking", "qlora", "retrieval"),
            "nền tảng AI phân tích & khảo cổ mã nguồn, giúp đọc cấu trúc dự án từ GitHub/ZIP/thư mục, nhận diện chức năng, quét bảo mật, hỏi đáp kèm dẫn chứng dòng code và tinh chỉnh mô hình AI",
            "AI codebase intelligence platform for analyzing repositories, mapping features, auditing security, and running cited AI Q&A",
            "Nền tảng Phân tích Mã nguồn",
            "Codebase Intelligence Platform",
        ),
        (
            ("korean", "hangul", "haneul", "topik", "vocab", "vocabulary", "flashcard", "grammar", "pronunciation", "listening", "speaking", "tiếng hàn", "từ vựng", "ngữ pháp"),
            "ứng dụng học ngoại ngữ (tiếng Hàn / từ vựng & ngữ pháp), hỗ trợ học bài giảng, luyện từ vựng, flashcard, ngữ pháp và làm bài tập kiểm tra",
            "language learning platform for studying vocabulary, grammar, flashcards, listening/speaking drills, and quizzes",
            "Nền tảng Học Ngoại ngữ",
            "Language Learning Platform",
        ),
        (
            ("repair", "quotation", "stockmovement", "printinvoice", "warranty", "technician"),
            "hệ thống quản lý sửa chữa, bảo hành, lập báo giá, xuất nhập kho linh kiện và in hóa đơn",
            "repair and warranty management web app for handling tickets, quotations, spare-part stock movements, and invoices",
            "Hệ thống Quản lý Sửa chữa & Kho",
            "Repair & Inventory System",
        ),
        (
            ("cake", "bakery", "cakeshop", "cart", "checkout", "order_detail"),
            "website bán hàng & quản lý tiệm bánh trực tuyến, hỗ trợ xem danh mục bánh, thêm vào giỏ hàng, đặt đơn và quản trị sản phẩm/đơn hàng",
            "online bakery and e-commerce storefront for browsing cakes, managing shopping carts, placing orders, and admin catalog management",
            "Website Bán hàng & Tiệm bánh",
            "Online Bakery & Storefront",
        ),
        (
            ("book", "borrow", "loan", "isbn", "reader", "librarian"),
            "hệ thống quản lý thư viện & mượn/trả sách, cho phép tra cứu đầu sách, quản lý độc giả và theo dõi phiếu mượn trả",
            "library and book lending management web app for cataloging books, reader accounts, and borrow/return tracking",
            "Hệ thống Quản lý Thư viện",
            "Library Management System",
        ),
        (
            ("product", "cart", "checkout", "order", "category", "banner", "review", "ecommerce", "storefront", "payment", "add_to_cart", "coupon", "voucher", "shop"),
            "website thương mại điện tử (bán hàng trực tuyến), hỗ trợ duyệt danh mục sản phẩm, quản lý giỏ hàng, đặt đơn, đánh giá sản phẩm và trang quản trị cửa hàng",
            "e-commerce web application for browsing product catalogs, managing shopping carts, placing orders, reviews, and store administration",
            "Website Thương mại Điện tử",
            "E-Commerce Storefront",
        ),
        (
            ("course", "lesson", "student", "quiz", "enrollment", "classroom", "exam", "exercise"),
            "hệ thống học trực tuyến (LMS), cho phép quản lý khóa học, bài giảng, học viên đăng ký và làm bài kiểm tra",
            "online learning management system (LMS) for managing courses, lessons, student enrollments, and quizzes",
            "Hệ thống Học trực tuyến (LMS)",
            "Learning Management System",
        ),
        (
            ("patient", "clinic", "medical", "prescription", "diagnosis", "appointment"),
            "hệ thống quản lý phòng khám & đặt lịch khám bệnh, theo dõi hồ sơ bệnh nhân, bác sĩ và đơn thuốc",
            "healthcare/clinic web app for managing patient records, doctors, prescriptions, and appointments",
            "Hệ thống Quản lý Phòng khám",
            "Healthcare & Clinic System",
        ),
        (
            ("booking", "reservation", "hotel", "flight", "schedule"),
            "hệ thống đặt phòng / đặt vé trực tuyến, hỗ trợ tra cứu lịch trống, đặt chỗ và quản lý đơn đặt",
            "online booking and reservation system for availability lookup and ticket/room management",
            "Hệ thống Đặt lịch & Đặt chỗ",
            "Booking & Reservation System",
        ),
        (
            ("article", "blog", "post", "comment", "editorial", "cms"),
            "website tin tức / Blog & quản trị nội dung (CMS), cho phép xuất bản bài viết, phân loại chuyên mục và quản lý bình luận",
            "blog/news content management system (CMS) for publishing articles, categories, and comments",
            "Website Tin tức & Blog (CMS)",
            "Blog & Content Management",
        ),
        (
            ("todo", "todomvc", "todomodel", "task", "kanban", "sprint"),
            "ứng dụng quản lý công việc & danh sách việc cần làm (Todo / Task), hỗ trợ thêm, lọc, đánh dấu hoàn thành và so sánh triển khai trên các framework",
            "todo and task management web application for creating, filtering, and completing task items",
            "Ứng dụng Quản lý Công việc (Todo)",
            "Todo & Task Application",
        ),
        (
            ("expense", "budget", "wallet", "transaction", "invoice"),
            "ứng dụng quản lý tài chính cá nhân / thu chi và hóa đơn giao dịch",
            "personal finance and transaction/invoice management application",
            "Ứng dụng Quản lý Tài chính",
            "Personal Finance App",
        ),
    ]
    matched_domain_vi = ""
    matched_domain_en = ""
    best_hits = 0
    for kws, desc_vi, desc_en, badge_vi, badge_en in domain_profiles:
        hits = sum(1 for k in kws if k in domain_corpus)
        if hits >= 2 and hits > best_hits:
            best_hits = hits
            matched_domain_vi = desc_vi
            matched_domain_en = desc_en
            app_kind_label = badge_vi if is_vi else badge_en

    # Secondary domain alignment from detected business capabilities when keyword score tied/missed
    if not matched_domain_vi and domain_capabilities:
        cap_fallback_map = {
            "commerce": ("website thương mại điện tử & bán hàng trực tuyến", "e-commerce web application", "Website Thương mại Điện tử", "E-Commerce Storefront"),
            "language_learning": ("ứng dụng học ngoại ngữ, từ vựng và ngữ pháp", "language learning web application", "Nền tảng Học Ngoại ngữ", "Language Learning Platform"),
            "education": ("hệ thống học trực tuyến & quản lý khóa học", "online learning management system", "Hệ thống Học trực tuyến (LMS)", "Learning Management System"),
            "library": ("hệ thống quản lý thư viện & mượn/trả sách", "library management system", "Hệ thống Quản lý Thư viện", "Library Management System"),
            "repair_warranty": ("hệ thống quản lý sửa chữa, bảo hành và kho linh kiện", "repair and inventory management system", "Hệ thống Quản lý Sửa chữa & Kho", "Repair & Inventory System"),
            "healthcare": ("hệ thống quản lý phòng khám & lịch hẹn", "healthcare and clinic system", "Hệ thống Quản lý Phòng khám", "Healthcare & Clinic System"),
            "booking": ("hệ thống đặt lịch & đặt chỗ trực tuyến", "booking and reservation system", "Hệ thống Đặt lịch & Đặt chỗ", "Booking & Reservation System"),
            "cms_blog": ("website tin tức & quản trị nội dung (CMS)", "blog and content management system", "Website Tin tức & Blog (CMS)", "Blog & Content Management"),
        }
        for cap in domain_capabilities:
            if cap["id"] in cap_fallback_map:
                d_vi, d_en, b_vi, b_en = cap_fallback_map[cap["id"]]
                matched_domain_vi = d_vi
                matched_domain_en = d_en
                app_kind_label = b_vi if is_vi else b_en
                break

    entity_note_vi = f" Dữ liệu chính quản lý gồm: {', '.join(entity_names[:6])}." if entity_names else ""
    entity_note_en = f" Primary managed entities: {', '.join(entity_names[:6])}." if entity_names else ""

    cap_titles = [c["title"] for c in domain_capabilities[:5]]
    tech_preview = ", ".join(sorted(tech_stack)[:5]) or ("đa module" if is_vi else "multi-module architecture")
    cap_sentence = (
        f" Chức năng chính: {', '.join(cap_titles)}."
        if (is_vi and cap_titles)
        else (f" Core capabilities: {', '.join(cap_titles)}." if cap_titles else "")
    )
    if matched_domain_vi:
        inferred_summary = (
            f"{repo.display_name or repo.name} là {matched_domain_vi} (công nghệ {tech_preview}).{cap_sentence}{entity_note_vi}"
            if is_vi
            else f"{repo.display_name or repo.name} is a {matched_domain_en} built with {tech_preview}.{cap_sentence}{entity_note_en}"
        )
    else:
        route_sample = ", ".join(api_endpoints[:4])
        route_txt_vi = f" Các đường dẫn xử lý chính gồm {route_sample}." if route_sample else ""
        route_txt_en = f" Main routes include {route_sample}." if route_sample else ""
        inferred_summary = (
            f"{repo.display_name or repo.name} là {app_kind_label.lower()} xây dựng trên {tech_preview}.{cap_sentence}{entity_note_vi}{route_txt_vi}"
            if is_vi
            else f"{repo.display_name or repo.name} is a {app_kind_label.lower()} built with {tech_preview}.{cap_sentence}{entity_note_en}{route_txt_en}"
        )

    def _looks_english(text: str) -> bool:
        if not text:
            return False
        vi_chars = sum(1 for ch in text if ord(ch) > 127)
        if vi_chars >= 3:
            return False
        low_t = f" {text.lower()} "
        return any(w in low_t for w in (" is ", " the ", " for ", " with ", " that ", " allows ", " provides ", " creates ", " builds ", " based on "))

    readme_original: Optional[str] = None
    if readme_lead:
        what_it_does = readme_lead
        purpose_source = readme_path or "README.md"
        if is_vi and _looks_english(readme_lead):
            readme_original = readme_lead
    elif manifest_desc:
        what_it_does = manifest_desc
        purpose_source = manifest_source
        if is_vi and _looks_english(manifest_desc):
            readme_original = manifest_desc
    else:
        purpose_source = None
        what_it_does = inferred_summary

    # Deep Code Insights (always computed from real files — especially vital when README is absent)
    dir_role_map_vi = {
        "frontend": "Giao diện người dùng (Frontend / UI)",
        "web": "Giao diện web & thành phần hiển thị",
        "client": "Ứng dụng phía khách (Client UI)",
        "ui": "Thư viện thành phần giao diện",
        "backend": "Máy chủ xử lý nghiệp vụ & API",
        "server": "Máy chủ backend & điều phối dữ liệu",
        "api": "Định tuyến & endpoint API",
        "src": "Mã nguồn cốt lõi của ứng dụng",
        "app": "Tầng ứng dụng chính, màn hình & route",
        "components": "Các thành phần giao diện tái sử dụng",
        "pages": "Các trang màn hình ứng dụng",
        "models": "Định nghĩa mô hình dữ liệu / ORM",
        "db": "Kết nối & truy vấn cơ sở dữ liệu",
        "database": "Cấu trúc bảng & quản lý CSDL",
        "migrations": "Kịch bản nâng cấp lược đồ CSDL",
        "services": "Tầng logic nghiệp vụ & tích hợp dịch vụ",
        "controllers": "Bộ điều khiển tiếp nhận yêu cầu",
        "routers": "Định tuyến API & phân luồng request",
        "utils": "Hàm tiện ích dùng chung",
        "lib": "Thư viện hỗ trợ & cấu hình dùng chung",
        "core": "Lõi xử lý trung tâm của hệ thống",
        "worker": "Tiến trình chạy nền (Background Worker)",
        "parser-worker": "Worker phân tích cú pháp & lập chỉ mục",
        "tests": "Bộ kiểm thử tự động (Unit / Integration Tests)",
        "test": "Tệp kiểm thử phần mềm",
        "scripts": "Kịch bản tự động hóa, cài đặt & vận hành",
        "docs": "Tài liệu thiết kế & hướng dẫn kỹ thuật",
        "config": "Tệp cấu hình môi trường & hệ thống",
        "public": "Tài nguyên tĩnh (ảnh, icon, font)",
        "wwwroot": "Tài nguyên tĩnh web (CSS, JS, ảnh)",
        "views": "Giao diện màn hình (Razor / HTML Templates)",
        "controllers": "Bộ điều khiển tiếp nhận yêu cầu & điều phối",
        "servlet": "Bộ xử lý HTTP Servlet (Java Web)",
        "webapp": "Giao diện trang JSP & tài nguyên web",
        "dao": "Truy xuất & thao tác dữ liệu (DAO)",
        "properties": "Cấu hình dự án & thông số khởi chạy",
        "data": "Ngữ cảnh dữ liệu (DbContext / Seed / Dữ liệu mẫu)",
        "areas": "Phân vùng module giao diện & quản trị",
        "examples": "Mã ví dụ minh họa cách sử dụng",
    }
    dir_role_map_en = {
        "frontend": "Frontend user interface",
        "backend": "Backend business logic & APIs",
        "api": "API routes and handlers",
        "src": "Core application source code",
        "app": "Main app pages & routes",
        "models": "Data models & ORM definitions",
        "db": "Database access & queries",
        "views": "UI templates & views",
        "controllers": "Request controllers & routing",
        "servlet": "Java HTTP Servlets",
        "webapp": "JSP pages & web resources",
        "wwwroot": "Static web assets",
        "tests": "Automated test suite",
        "scripts": "Automation & operations scripts",
        "docs": "Technical documentation",
        "public": "Static assets",
    }
    # If >75% of files sit under a single wrapper root (e.g. RepairFlowAI/ or src/), expand one/two levels deeper
    effective_dirs: dict[str, int] = dict(dir_counts)
    if effective_dirs:
        top_dir_name, top_dir_cnt = max(effective_dirs.items(), key=lambda x: x[1])
        if len(effective_dirs) <= 2 or top_dir_cnt >= len(files) * 0.75:
            nested_counts: dict[str, int] = {}
            for f in files:
                parts_p = f.path.split("/")
                if len(parts_p) >= 3 and parts_p[0] == top_dir_name:
                    key_d = f"{parts_p[0]}/{parts_p[1]}"
                    if parts_p[1].lower() == "main" and len(parts_p) >= 4:
                        key_d = f"{parts_p[0]}/{parts_p[1]}/{parts_p[2]}"
                    nested_counts[key_d] = nested_counts.get(key_d, 0) + 1
                elif len(parts_p) >= 2:
                    nested_counts[parts_p[0]] = nested_counts.get(parts_p[0], 0) + 1
            if len(nested_counts) >= 2:
                effective_dirs = nested_counts
    display_top_dirs = sorted(effective_dirs.items(), key=lambda x: x[1], reverse=True)[:8]

    dir_samples: dict[str, str] = {}
    dir_subdirs: dict[str, set[str]] = {}
    for f in files:
        if "/" in f.path:
            parts_p = f.path.split("/")
            for d_key, _ in display_top_dirs:
                if f.path.startswith(d_key + "/"):
                    if d_key not in dir_samples or any(k in f.path.lower() for k in ("main.py", "page.tsx", "index.", "app.py", "controller", "servlet")):
                        dir_samples[d_key] = f.path
                    rest = f.path[len(d_key) + 1:]
                    if "/" in rest:
                        dir_subdirs.setdefault(d_key, set()).add(rest.split("/")[0])
    directory_roles = []
    for d_name, d_cnt in display_top_dirs[:8]:
        dk = d_name.split("/")[-1].lower()
        role_txt = (
            dir_role_map_vi.get(dk, f"Phân hệ {d_name} ({d_cnt} tệp mã nguồn)")
            if is_vi
            else dir_role_map_en.get(dk, f"{d_name} module ({d_cnt} files)")
        )
        directory_roles.append({
            "name": d_name,
            "files": d_cnt,
            "role": role_txt,
            "sample": dir_samples.get(d_name, ""),
            "sub_dirs": sorted(dir_subdirs.get(d_name, set()))[:5],
        })

    run_hints: list[dict] = []
    entrypoints: list[dict] = []
    entry_names = {"main.py", "app.py", "server.py", "manage.py", "cli.py", "index.ts", "index.js", "server.ts", "server.js", "main.go", "main.rs", "page.tsx", "layout.tsx", "program.cs", "startup.cs", "index.jsp", "home.jsp"}
    for f in files:
        base = f.path.split("/")[-1].lower()
        if base in entry_names and len(entrypoints) < 8:
            entrypoints.append({
                "path": f.path,
                "label": f"{f.path.split('/')[-2]}/{f.path.split('/')[-1]}" if "/" in f.path else f.path,
                "language": f.language,
            })
        if base == "docker-compose.yml" or base == "docker-compose.yaml":
            run_hints.append({"label": "Docker Compose", "command": "docker compose up -d", "file": f.path})
        elif base == "package.json" and len(run_hints) < 6:
            try:
                pkg = json.loads(f.content or "{}")
                scripts = pkg.get("scripts") or {}
                for sk in ("dev", "start", "build", "test"):
                    if sk in scripts:
                        run_hints.append({"label": f"Node ({sk})", "command": f"npm run {sk}", "file": f.path})
                        break
            except Exception:
                pass
        elif base == "requirements.txt":
            run_hints.append({"label": "Python deps", "command": f"pip install -r {f.path}", "file": f.path})
        elif base == "pyproject.toml":
            run_hints.append({"label": "Python package", "command": "pip install -e .", "file": f.path})
        elif base == "go.mod":
            run_hints.append({"label": "Go build", "command": "go run .", "file": f.path})
        elif base == "cargo.toml":
            run_hints.append({"label": "Rust Cargo", "command": "cargo run", "file": f.path})
        elif base == "pom.xml":
            run_hints.append({"label": "Maven build", "command": "mvn clean package", "file": f.path})
        elif base.endswith(".csproj"):
            run_hints.append({"label": ".NET run", "command": f"dotnet run --project {f.path}", "file": f.path})

    # Key modules ranked by number of extracted symbols
    syms_by_path_detail: dict[str, list[str]] = {}
    for s in symbols:
        sp = s.qualified_name.split(":")[0] if ":" in s.qualified_name else ""
        if sp:
            syms_by_path_detail.setdefault(sp, []).append(s.name)
    file_line_map = {f.path: f.line_count for f in files}
    key_modules = []
    for sp, snames in sorted(syms_by_path_detail.items(), key=lambda kv: len(kv[1]), reverse=True)[:6]:
        if is_example_path(sp):
            continue
        key_modules.append({
            "path": sp,
            "symbols": len(snames),
            "lines": file_line_map.get(sp, 0),
            "top_symbols": snames[:4],
        })

    code_insights = {
        "has_readme": bool(readme_lead),
        "directory_roles": directory_roles,
        "run_hints": run_hints[:5],
        "entrypoints": entrypoints[:6],
        "key_modules": key_modules,
        "readme_original": readme_original,
    }

    # Try AI / LLM deep overview & feature synthesis (directly calls archaeologist-ai:v1 / configured LLM, works on ANY repo even with NO README!)
    ai_used = False
    ai_text = ""
    ai_badge = ""
    ai_summary = ""
    ai_features: list[dict] = []
    _summary_cache = globals().setdefault("_SUMMARY_AI_CACHE", {})
    from .llm.registry import get_llm_status as _get_llm_status, get_llm_client as _get_llm_client
    from .llm.mock import MockLLMClient as _MockLLMClient

    _llm_st = _get_llm_status("overview")
    _llm_client = _get_llm_client(task="overview")
    _cur_model = _llm_st.get("model") or "none"
    file_by_path = {f.path: f for f in files}
    _cache_key = (snapshot.id, lang, _cur_model)
    # Restore persistent AI summary from PostgreSQL if server restarted so cached repos load in <0.2s
    if _cache_key not in _summary_cache and snapshot.summary_json:
        try:
            _saved = json.loads(snapshot.summary_json)
            if (
                isinstance(_saved, dict)
                and _saved.get("ai_generated") is True
                and _saved.get("lang") == lang
                and _saved.get("ai_model") == _cur_model
                and _saved.get("what_it_does")
            ):
                _saved_feats = [
                    c for c in (_saved.get("domain_capabilities") or [])
                    if isinstance(c, dict) and str(c.get("id", "")).startswith("ai-cap-")
                ]
                _summary_cache[_cache_key] = (
                    str(_saved.get("summary") or _saved.get("what_it_does")),
                    True,
                    str(_saved.get("app_kind_label") or ""),
                    str(_saved.get("what_it_does") or ""),
                    _saved_feats,
                )
        except Exception:
            pass
    if _cache_key in _summary_cache:
        ai_text, ai_used, ai_badge, ai_summary, ai_features = _summary_cache[_cache_key]
    elif enrich and not isinstance(_llm_client, _MockLLMClient):
        subsystems_str = ", ".join(
            f"{d['name']}/ ({d['files']} files)" for d in directory_roles[:6]
        )
        source_file_list = [
            f.path for f in files
            if not f.path.lower().endswith((".css", ".scss", ".png", ".jpg", ".svg", ".ico", ".lock", ".map", ".min.js", ".txt"))
            and "polyfill" not in f.path.lower()
        ][:30]
        # Attach up to 2 concise core source snippets (keeps cold latency fast on 4GB GPUs)
        snippet_parts: list[str] = []
        picked_paths: set[str] = set()
        for pp in ([m["path"] for m in key_modules[:2]] + [ep["path"] for ep in entrypoints[:2]] + source_file_list[:4]):
            if len(snippet_parts) >= 2:
                break
            if pp in file_by_path and pp not in picked_paths and not pp.lower().endswith((".md", ".html", ".json")):
                cf = file_by_path[pp]
                slines = (cf.content or "").splitlines()[:16]
                if slines:
                    snippet_parts.append(f"--- {pp} ---\n" + "\n".join(slines)[:420])
                    picked_paths.add(pp)

        repo_brief = (
            f"Repo: {repo.owner}/{repo.name} (tên hiển thị: {repo.display_name or repo.name})\n"
            f"Công nghệ: {', '.join(sorted(tech_stack)[:10]) or 'N/A'}\n"
            f"Phân hệ: {subsystems_str or 'root'}\n"
            f"Danh sách tệp mã nguồn thật: {', '.join(source_file_list)}\n"
            f"Bảng CSDL / Entities: {', '.join(entity_names[:10]) or 'Không có'}\n"
            f"API/Routes: {', '.join(api_endpoints[:10]) or 'Không có'}\n"
            + (
                f"README ({readme_path}):\n{readme_text[:550]}\n"
                if readme_text
                else "README: Không có README — suy luận trực tiếp từ danh sách tệp và đoạn code thật bên dưới.\n"
            )
            + ("\nTrích đoạn code thật:\n" + "\n\n".join(snippet_parts) if snippet_parts else "")
        )
        need_ai_features = len(domain_capabilities) < 3
        if is_vi:
            sys_msg = (
                "Bạn là chuyên gia phân tích mã nguồn. Chỉ dựa trên dữ liệu tệp thật được cung cấp, tuyệt đối không bịa tên tệp. "
                "Trả về DUY NHẤT một đối tượng JSON hợp lệ (không bọc markdown ```) theo mẫu:\n"
                '{"domain_badge": "nhãn ngắn 2-5 từ đúng thể loại dự án (VD: Trò chơi Giải đố Web, Website Bán hàng, Thư viện CLI)", '
                '"summary": "2-3 câu tiếng Việt rõ ràng mô tả cụ thể dự án làm về gì, đối tượng dùng và tính năng chính", '
                '"features": [{"title": "Tên chức năng nghiệp vụ/xử lý (không ghi tên giao diện)", "desc": "1 câu ngắn chức năng này làm gì", "files": ["duong/dan/tep/that.js"]}]}'
            )
            user_msg = (
                f"Phân tích dự án sau và trả về JSON (liệt kê {'3 đến 5' if need_ai_features else '2 đến 4'} chức năng xử lý chính chỉ dùng đường dẫn có trong Danh sách tệp mã nguồn thật):\n\n{repo_brief}"
            )
        else:
            sys_msg = (
                "You are a codebase intelligence expert. Rely ONLY on the provided files; never invent paths. "
                "Return ONLY a valid JSON object (no markdown fences):\n"
                '{"domain_badge": "short 2-5 word domain label", "summary": "2-3 clear sentences explaining specifically what this project does", '
                '"features": [{"title": "Business/core capability name", "desc": "1 sentence explaining what it does", "files": ["exact/existing/path"]}]}'
            )
            user_msg = f"Analyze this repository and return JSON using ONLY real file paths from the list:\n\n{repo_brief}"

        try:
            raw_ai = _llm_client.chat(
                [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
                stream=False,
                temperature=0.1,
                max_tokens=380,
            )
            if isinstance(raw_ai, str) and raw_ai.strip():
                cleaned_raw = raw_ai.strip()
                if cleaned_raw.startswith("```"):
                    cleaned_raw = _re.sub(r"^```(?:json)?\s*", "", cleaned_raw)
                    cleaned_raw = _re.sub(r"\s*```$", "", cleaned_raw)
                parsed_obj = None
                m_json = _re.search(r"\{[\s\S]*\}", cleaned_raw)
                if m_json:
                    try:
                        parsed_obj = json.loads(m_json.group(0))
                    except Exception:
                        parsed_obj = None
                if isinstance(parsed_obj, dict):
                    ai_badge = str(parsed_obj.get("domain_badge") or "").strip()[:60]
                    ai_summary = str(parsed_obj.get("summary") or "").strip()[:480]
                    raw_feats = parsed_obj.get("features") or []
                    if isinstance(raw_feats, list):
                        for fi, rf in enumerate(raw_feats[:6]):
                            if not isinstance(rf, dict):
                                continue
                            ftitle = str(rf.get("title") or "").strip()[:90]
                            fdesc = str(rf.get("desc") or "").strip()[:220]
                            rfiles = rf.get("files") if isinstance(rf.get("files"), list) else []
                            # Strictly verify every cited file path exists in this snapshot!
                            verified_files: list[str] = []
                            for p_cand in rfiles:
                                p_str = str(p_cand).strip().lstrip("/")
                                if p_str in file_by_path:
                                    verified_files.append(p_str)
                                else:
                                    # Try suffix match for short basenames like "game_manager.js"
                                    hit = next((fp for fp in file_by_path if fp.endswith("/" + p_str) or fp == p_str), None)
                                    if hit and hit not in verified_files:
                                        verified_files.append(hit)
                            if ftitle and verified_files:
                                ai_features.append({
                                    "id": f"ai-cap-{fi}",
                                    "title": ftitle,
                                    "desc": fdesc or ftitle,
                                    "files": verified_files[:6],
                                    "count": len(verified_files),
                                })
                    if ai_summary:
                        ai_text = ai_summary
                        ai_used = True
                else:
                    # Plain-text fallback if model answered directly without JSON
                    plain = _re.sub(r"\[E\d+\]", "", cleaned_raw).strip()
                    if len(plain) >= 35:
                        ai_summary = plain[:420]
                        ai_text = ai_summary
                        ai_used = True
                if ai_used:
                    if len(_summary_cache) > 128:
                        _summary_cache.clear()
                    _summary_cache[_cache_key] = (ai_text, True, ai_badge, ai_summary, ai_features)
        except Exception:
            ai_used = False

    # Bounded evidence from declared routes takes priority over generic domain keywords.
    from .static_features import summarize_read_routes
    read_profile = summarize_read_routes(
        ((f.path, f.content or "") for f in files if not is_example_path(f.path)), vi=is_vi,
    )

    # Apply the AI overview when the static evidence is generic.
    if ai_used and ai_summary:
        if not readme_lead or (is_vi and readme_original) or not matched_domain_vi:
            what_it_does = ai_summary
    elif is_vi and readme_original:
        what_it_does = inferred_summary

    if ai_used and ai_badge and not matched_domain_vi:
        app_kind_label = ai_badge

    if len(domain_capabilities) < 3 and ai_features:
        existing_titles = {c["title"].lower() for c in domain_capabilities}
        for af in ai_features:
            if af["title"].lower() not in existing_titles:
                domain_capabilities.append(af)
                existing_titles.add(af["title"].lower())

    has_write_web_signal = any(
        (not is_example_path(f.path))
        and any(tok in (f.content or "").lower() for tok in ("method='post'", 'method="post"', "$_post", "insert into ", "update ", "delete from "))
        and not f.path.lower().endswith(".sql")
        for f in files
    )
    if read_profile and not has_write_web_signal:
        what_it_does, read_capabilities, purpose_source = read_profile
        domain_capabilities = read_capabilities
        if not matched_domain_vi:
            app_kind_label = "Ứng dụng Web" if is_vi and read_capabilities else (
                "Web Application" if read_capabilities else ("Dịch vụ API" if is_vi else "API Service")
            )
        ai_text = ""
        ai_used = False

    if not ai_text:
        lang_str = ", ".join(f"{lg['name']} ({lg['percent']}%)" for lg in languages_out[:4]) or "—"
        dir_str = ", ".join(f"{k}/" for k, _ in top_dirs[:5]) or ("Thư mục gốc" if is_vi else "Root directory")
        tech_str = ", ".join(sorted(tech_stack)[:8]) or "—"
        if is_vi:
            ai_text = (
                f"Mục tiêu hệ thống: {what_it_does}\n"
                f"Kiến trúc & Công nghệ: Tổ chức theo các phân hệ {dir_str}; sử dụng {tech_str} với ngôn ngữ chủ đạo {lang_str}."
            )
        else:
            ai_text = (
                f"System Purpose: {what_it_does}\n"
                f"Architecture & Stack: Organized into {dir_str}; powered by {tech_str} ({lang_str})."
            )

    # Tính toán KPI, 4 mục phân tích chính, sơ đồ kiến trúc & dòng thời gian Git (PHẦN 5)
    latest_job_row = db.scalar(
        select(AnalysisJob).where(AnalysisJob.repository_id == repo_id).order_by(AnalysisJob.created_at.desc()).limit(1)
    )
    skipped_raw = {}
    if latest_job_row and latest_job_row.skipped_files_json:
        try:
            skipped_raw = json.loads(latest_job_row.skipped_files_json or "{}")
        except Exception:
            skipped_raw = {}
    skipped_list = [
        {"path": k, "reason": str(v)}
        for k, v in (skipped_raw.items() if isinstance(skipped_raw, dict) else [])
    ][:12]
    total_files_est = max(snapshot.file_count, (latest_job_row.files_total or snapshot.file_count) if latest_job_row else snapshot.file_count)

    findings_rows = list(db.scalars(select(Finding).where(Finding.snapshot_id == snapshot.id).limit(50)).all())
    architecture_layers, layer_groups = classify_architecture_layers(files, tech_stack, is_vi=is_vi, max_samples=6)
    fe_files = layer_groups["frontend"]
    api_files = layer_groups["backend"]
    db_files = layer_groups["database"]
    sec_files = [f for f in files if any(x in f.path.lower() for x in ("auth", "security", "test", ".env", "config"))]

    def _pillar(pid: str, title: str, subset: list[CodeFile], extracted: int, ev_list: list[dict]):
        f_total = max(len(subset), 1) if subset else 0
        f_read = len(subset)
        cov = round((f_read * 100.0) / max(1, f_total), 1) if f_total > 0 else 0.0
        # Nếu có tệp bị bỏ qua thuộc nhóm này hoặc độ phủ < 80% -> cảnh báo chưa đọc đủ
        low_cov = (cov < 80.0) or (len(skipped_list) > 0 and f_read == 0)
        return {
            "id": pid,
            "title": title,
            "files_read": f_read,
            "files_total": f_total,
            "coverage_pct": cov,
            "extracted_count": extracted,
            "evidence_count": len(ev_list),
            "highlights": ev_list[:4],
            "low_coverage_warning": low_cov,
            "skipped_files": skipped_list[:5] if low_cov else [],
        }

    arch_highlights = [{"label": f"{s.name}", "path": s.qualified_name.split(":")[0] if ":" in s.qualified_name else (fe_files[0].path if fe_files else ""), "line": s.line_start} for s in symbols[:4]]
    api_highlights = [{"label": ep, "path": api_files[0].path if api_files else "chưa xác định", "line": 1} for ep in api_endpoints[:4]]
    db_highlights = [{"label": f.path.split("/")[-1], "path": f.path, "line": 1} for f in db_files[:4]]
    sec_highlights = [{"label": fn.title, "path": fn.evidence_path or (sec_files[0].path if sec_files else "chưa xác định"), "line": fn.line_start or 1} for fn in findings_rows[:4]]

    four_pillars = [
        _pillar("architecture", "1. Kiến trúc & Module" if is_vi else "1. Architecture & Modules", files, snapshot.symbol_count, arch_highlights),
        _pillar("api_flow", "2. API & Luồng dữ liệu" if is_vi else "2. API & Data Flow", api_files, len(api_endpoints) + len(ui_pages), api_highlights),
        _pillar("database", "3. Cơ sở dữ liệu & Mô hình" if is_vi else "3. Database & Models", db_files, len(db_files), db_highlights),
        _pillar("security_debt", "4. Bảo mật & Nợ kỹ thuật" if is_vi else "4. Security & Tech Debt", sec_files, len(findings_rows), sec_highlights),
    ]

    # Sơ đồ kiến trúc 4 lớp đã được phân tách chính xác bằng classify_architecture_layers ở trên

    # Lưới thẻ chức năng chính có bằng chứng (ưu tiên không sinh thẻ endpoint rỗng khi đã có phân tích chức năng chi tiết)
    feature_cards = []
    for cap in domain_capabilities[:6]:
        acts = cap.get("actions") or []
        first_act = acts[0] if acts else None
        feature_cards.append({
            "title": cap["title"],
            "desc": cap["desc"],
            "path": (first_act["path"] if first_act else (cap["files"][0] if cap.get("files") else "chưa xác định")),
            "line": (first_act.get("line", 1) if first_act else 1),
        })
    if not feature_cards:
        for pg in ui_pages[:3]:
            feature_cards.append({
                "title": f"Giao diện {pg['route']}",
                "desc": f"Xử lý hiển thị & tương tác người dùng tại route {pg['route']}.",
                "path": pg["file_path"],
                "line": 1,
            })
        for s in symbols[:4]:
            p_path = s.qualified_name.split(":")[0] if ":" in s.qualified_name else "chưa xác định"
            feature_cards.append({
                "title": s.name,
                "desc": f"Thành phần xử lý {s.kind} được trích xuất từ mã nguồn.",
                "path": p_path,
                "line": s.line_start,
            })

    # Dòng thời gian Git theo ngày
    day_counts: dict[str, int] = {}
    for c in commits:
        if c.committed_at:
            d_str = c.committed_at.strftime("%Y-%m-%d")
            day_counts[d_str] = day_counts.get(d_str, 0) + 1
    git_timeline = [{"date": k, "commits": v} for k, v in sorted(day_counts.items())[-14:]]

    total_commits_count = db.scalar(select(func.count()).select_from(CommitRecord).where(CommitRecord.repository_id == repo_id)) or len(commits)
    kpi = {
        "total_files": total_files_est,
        "files_read": snapshot.file_count,
        "symbols": snapshot.symbol_count,
        "endpoints": len(api_endpoints),
        "dependencies": snapshot.dependency_count,
        "commits": int(total_commits_count),
        "contributors": len(author_map),
    }

    project_profile = {
        "topic": app_kind_label,
        "purpose": what_it_does,
        "audience": "Chưa xác minh vai trò người dùng trong mã đã đọc" if is_vi else "User roles were not verified in the indexed source",
        "problem_solved": f"Tổ chức và vận hành hệ thống {repo.name} với {snapshot.file_count} tệp, {len(api_endpoints)} API và {len(ui_pages)} màn hình." if is_vi else f"Powers {repo.name} across {snapshot.file_count} files.",
    }

    summary_payload = {
        "summary": ai_text,
        "analyzed_at": snapshot.created_at.isoformat() if snapshot.created_at else None,
        "app_kind": app_kind,
        "app_kind_label": app_kind_label,
        "what_it_does": what_it_does,
        "purpose_source": purpose_source,
        "kpi": kpi,
        "project_profile": project_profile,
        "feature_cards": feature_cards[:6],
        "architecture_layers": architecture_layers,
        "four_pillars": four_pillars,
        "git_timeline": git_timeline,
        "main_features": detected_features,
        "domain_capabilities": domain_capabilities,
        "ui_pages": ui_pages[:20],
        "api_endpoints": api_endpoints[:20],
        "previous_work": previous_work,
        "ai_generated": ai_used,
        "lang": lang,
        "ai_model": _cur_model,
        "technologies": sorted(tech_stack),
        "tech_categories": tech_categories,
        "package_deps": package_deps[:30],
        "languages": languages_out,
        "directories": [{"name": k, "files": v} for k, v in top_dirs],
        "key_files": key_files[:8],
        "code_insights": code_insights,
    }
    try:
        summary_payload.update(schema_version=5, lang=lang)
        snapshot.summary_json = json.dumps(summary_payload, ensure_ascii=False)
        db.commit()
    except Exception:
        db.rollback()
    return summary_payload


@app.get("/api/repos/{repo_id}/ui-preview")
def repo_ui_preview(
    repo_id: str,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    import re as _re

    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot = _read_snapshot(db, repo_id, None)
    files = list(db.scalars(select(CodeFile).where(CodeFile.snapshot_id == snapshot.id)).all())

    ui_files = [
        f for f in files
        if f.path.endswith(("page.tsx", "page.jsx", "page.ts", "page.js", ".html", "App.tsx", "App.jsx", "App.vue"))
        and "node_modules" not in f.path
    ]
    component_map = {
        f.path.split("/")[-1].rsplit(".", 1)[0]: f
        for f in files
        if f.path.endswith((".tsx", ".jsx", ".vue"))
        and not f.path.endswith(("page.tsx", "page.jsx", "layout.tsx", "layout.jsx"))
    }

    def _clean_text(s: str) -> str:
        # Preserve quoted strings inside JSX expressions like {vi ? "Trang chủ" : "Home"} or {t("title")}
        def _keep_quoted(m: _re.Match) -> str:
            expr = m.group(0)
            q = _re.findall(r'["\']([^"\']{2,60})["\']', expr)
            return (" " + q[0] + " ") if q else " "
        s = _re.sub(r"\{[^}]{0,160}\}", _keep_quoted, s)
        s = _re.sub(r"<[^>]+>", " ", s)
        return _re.sub(r"\s+", " ", s).strip()

    def _extract_ui_elements(content: str, file_path: str):
        # Follow imported local components (1 level) so pages like Home -> HomeHero show full UI
        combined = content
        for m in _re.finditer(r'import\s+\w+\s+from\s+["\']([^"\']+)["\']', content):
            imp = m.group(1).split("/")[-1]
            if imp in component_map:
                combined += "\n" + (component_map[imp].content or "")

        headings: list[str] = []
        for m in _re.finditer(r"<h[1-3][^>]*>(.*?)</h[1-3]>", combined, _re.S | _re.I):
            txt = _clean_text(m.group(1))
            if txt and len(txt) > 2 and txt not in headings:
                headings.append(txt[:90])

        buttons: list[str] = []
        for m in _re.finditer(r"<button[^>]*>(.*?)</button>", combined, _re.S | _re.I):
            txt = _clean_text(m.group(1))
            if txt and 1 < len(txt) <= 45 and txt not in buttons:
                buttons.append(txt)

        inputs: list[str] = []
        for m in _re.finditer(r'<input[^>]*placeholder=["\']([^"\']+)["\']', combined, _re.I):
            ph = m.group(1).strip()
            if ph and ph not in inputs:
                inputs.append(ph[:60])
        for m in _re.finditer(r'<textarea[^>]*placeholder=["\']([^"\']+)["\']', combined, _re.I):
            ph = m.group(1).strip()
            if ph and ph not in inputs:
                inputs.append(ph[:60])
        if not inputs:
            for m in _re.finditer(r'<input[^>]*type=["\']([^"\']+)["\']', combined, _re.I):
                t_name = m.group(1).strip()
                if t_name not in ("hidden", "submit") and t_name not in inputs:
                    inputs.append(t_name)

        links: list[str] = []
        for m in _re.finditer(r"<(?:Link|a)\b[^>]*>(.*?)</(?:Link|a)>", combined, _re.S | _re.I):
            txt = _clean_text(m.group(1))
            if txt and 1 < len(txt) <= 35 and txt not in links:
                links.append(txt)

        api_calls: list[str] = []
        for m in _re.finditer(r'(?:fetch|api\.\w+)\(\s*[`"\']?([^`"\'\)]+)', combined):
            call = m.group(1).strip()
            if call and ("/api/" in call or len(call) < 40) and call not in api_calls:
                api_calls.append(call)

        has_table = bool(_re.search(r"<table\b|<dl\b", combined, _re.I))
        has_chart = bool(_re.search(r"<svg\b|<canvas\b|chart", combined, _re.I))
        has_form = bool(_re.search(r"<form\b", combined, _re.I)) or len(inputs) > 0
        has_nav = bool(_re.search(r"<nav\b|navbar|header", combined, _re.I))

        return {
            "headings": headings[:5],
            "buttons": buttons[:8],
            "inputs": inputs[:6],
            "links": links[:8],
            "api_calls": api_calls[:6],
            "layout_blocks": {
                "nav": has_nav,
                "hero": bool(headings),
                "form": has_form,
                "table_or_metrics": has_table,
                "visual_or_chart": has_chart,
            },
        }

    pages = []
    for f in ui_files[:15]:
        p = f.path
        if p.endswith(("page.tsx", "page.jsx", "page.ts", "page.js")):
            route = "/" + _re.sub(r"^(?:frontend/)?(?:src/)?app/", "", p)
            route = _re.sub(r"/?page\.(tsx|jsx|ts|js)$", "", route) or "/"
            if not route.startswith("/"):
                route = "/" + route
        elif p.endswith(".html"):
            route = "/" + p.split("/")[-1]
        else:
            route = "/"

        extracted = _extract_ui_elements(f.content or "", p)
        title = extracted["headings"][0] if extracted["headings"] else (
            "Trang chủ" if route == "/" else route.strip("/").replace("-", " ").title()
        )
        # Generate concise human-readable purpose for each page
        purpose_parts: list[str] = []
        if route == "/":
            purpose_parts.append("Trang chính của ứng dụng")
        elif "login" in route or "auth" in route:
            purpose_parts.append("Trang xác thực & đăng nhập người dùng")
        elif "profile" in route or "setting" in route:
            purpose_parts.append("Trang quản lý hồ sơ & cấu hình")
        elif "library" in route or "repo" in route or "list" in route:
            purpose_parts.append("Trang danh sách & quản lý dữ liệu")
        elif "guide" in route or "doc" in route or "about" in route or "support" in route:
            purpose_parts.append("Trang hướng dẫn & thông tin hỗ trợ")
        else:
            purpose_parts.append(f"Trang chức năng {route}")
        if extracted["inputs"]:
            purpose_parts.append(f"có biểu mẫu nhập liệu ({len(extracted['inputs'])} trường)")
        if extracted["api_calls"]:
            purpose_parts.append(f"kết nối {len(extracted['api_calls'])} API")

        pages.append({
            "route": route,
            "title": title,
            "file_path": p,
            "language": f.language or "tsx",
            "purpose": ", ".join(purpose_parts) + ".",
            **extracted,
        })

    # Sort "/" first
    pages.sort(key=lambda x: (0 if x["route"] == "/" else 1, len(x["route"]), x["route"]))

    # Build self-contained live_html if repo has static .html entry (e.g., index.html)
    html_files = [f for f in files if f.path.endswith(".html") and "node_modules" not in f.path]
    live_html: Optional[str] = None
    live_html_path: Optional[str] = None
    if html_files:
        html_files.sort(key=lambda f: (0 if f.path.endswith("index.html") else 1, len(f.path)))
        entry = html_files[0]
        live_html_path = entry.path
        html_src = entry.content or ""
        by_path = {f.path: (f.content or "") for f in files}
        base_dir = entry.path.rsplit("/", 1)[0] if "/" in entry.path else ""

        def _resolve_asset(href: str) -> Optional[str]:
            clean = href.split("?")[0].split("#")[0].lstrip("./")
            candidates = [f"{base_dir}/{clean}".lstrip("/"), clean]
            for c in candidates:
                if c in by_path:
                    return by_path[c]
            return None

        def _inline_css(m: _re.Match) -> str:
            css = _resolve_asset(m.group(1))
            return f"<style>\n{css}\n</style>" if css is not None else m.group(0)

        def _inline_js(m: _re.Match) -> str:
            js = _resolve_asset(m.group(1))
            return f"<script>\n{js}\n</script>" if js is not None else m.group(0)

        html_src = _re.sub(
            r'<link[^>]+rel=["\']stylesheet["\'][^>]+href=["\']([^"\']+)["\'][^>]*>',
            _inline_css,
            html_src,
            flags=_re.I,
        )
        html_src = _re.sub(
            r'<script[^>]+src=["\']([^"\']+)["\'][^>]*>\s*</script>',
            _inline_js,
            html_src,
            flags=_re.I,
        )
        live_html = html_src[:180_000]

    has_backend_api = any(
        _re.search(r"@(?:app|router)\.(get|post|put|delete)", f.content or "")
        for f in files
    )
    if pages:
        app_type = "web"
        app_type_label = "Ứng dụng Web (Fullstack / Frontend)" if has_backend_api else "Ứng dụng Web (Frontend / Static)"
    elif has_backend_api:
        app_type = "api"
        app_type_label = "Dịch vụ Backend API"
    else:
        app_type = "library"
        app_type_label = "Thư viện / Công cụ CLI"

    return {
        "repo_name": f"{repo.owner}/{repo.name}",
        "app_type": app_type,
        "app_type_label": app_type_label,
        "live_html": live_html,
        "live_html_path": live_html_path,
        "pages": pages,
    }


@app.post("/api/repos/{repo_id}/export/edited.zip")
async def export_edited_zip(
    repo_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    import io, zipfile
    from fastapi.responses import StreamingResponse

    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot = _read_snapshot(db, repo_id, request.query_params.get("commit_sha"))

    body = {}
    try:
        body = await request.json()
    except Exception:
        body = {}
    edits: dict[str, str] = {}
    raw_edits = body.get("edits") if isinstance(body, dict) else None
    if isinstance(raw_edits, dict):
        for k, v in raw_edits.items():
            if isinstance(k, str) and isinstance(v, str):
                edits[k] = v

    import tempfile
    from pathlib import PurePosixPath
    if sum(len(data.encode("utf8")) for data in edits.values())>16*1024*1024:
        raise HTTPException(413,"Edited files exceed 16 MiB")
    for path in edits:
        if not path or path.startswith("/") or ".." in PurePosixPath(path).parts or "\\" in path or ":" in path:
            raise HTTPException(400,"Invalid archive path")
    files = db.execute(select(CodeFile.path,CodeFile.content).where(CodeFile.snapshot_id==snapshot.id)
                       .order_by(CodeFile.path).execution_options(yield_per=64))
    buf = tempfile.SpooledTemporaryFile(max_size=8*1024*1024)
    written_paths: set[str] = set()
    root_prefix = f"{repo.name}-edited/"
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            content = edits.get(f.path, f.content or "")
            zf.writestr(root_prefix + f.path.lstrip("/"), content.encode("utf-8", errors="replace"))
            written_paths.add(f.path)
        for path, content in edits.items():
            if path not in written_paths:
                zf.writestr(root_prefix + path.lstrip("/"), content.encode("utf-8", errors="replace"))
    buf.seek(0)
    filename = f"{repo.name}-edited.zip"
    def blocks():
        with buf:
            yield from iter(lambda: buf.read(128*1024), b"")
    return StreamingResponse(
        blocks(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/repos/{repo_id}/impact/targets")
def impact_targets(repo_id: str, payload: QuestionRequest, db: Session = Depends(get_db),
                   user: Optional[User] = Depends(get_current_user_optional)):
    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(404, "Repository not found")
    repo_access(repo, user)
    if not payload.commit_sha:
        raise HTTPException(422, "Revision required")
    snap = _read_snapshot(db, repo.id, payload.commit_sha)
    import re
    words = {w.lower() for w in re.findall(r"\b[A-Za-z_]\w{2,}\b",payload.question)}
    exact = db.execute(
        select(CodeFile.path, Symbol.line_start, Symbol.line_end, Symbol.name)
        .join(Symbol, Symbol.file_id == CodeFile.id)
        .where(CodeFile.snapshot_id == snap.id, Symbol.snapshot_id == snap.id,
               func.lower(Symbol.name).in_(words))
        .order_by(func.length(Symbol.name).desc(), CodeFile.path, Symbol.line_start)
        .limit(payload.top_k)
    ).all() if words else []
    if exact:
        return [dict(path=p, line_start=a, line_end=b, label=label) for p,a,b,label in exact]
    _, candidates = retrieve(db, repo.id, payload.question, payload.top_k, snapshot=snap)
    return [{"path": item.chunk.path, "line_start": item.chunk.line_start,
             "line_end": item.chunk.line_end, "label": item.chunk.symbol_name or item.chunk.path}
            for item in candidates if item.score >= settings.min_evidence_score]


@app.post("/api/repos/{repo_id}/questions", response_model=AnswerOut)
def ask_question(repo_id: str, payload: QuestionRequest, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot, scored = retrieve(db, repo_id, payload.question, payload.top_k, snapshot=_read_snapshot(db, repo_id, payload.commit_sha))
    if not snapshot:
        raise HTTPException(status_code=409, detail="Repository has no completed snapshot")
    kept = [x for x in scored if x.score >= settings.min_evidence_score]
    if not kept and scored:
        kept = scored[:3]
    blocks = [{
        "path": x.chunk.path,
        "line_start": x.chunk.line_start,
        "line_end": x.chunk.line_end,
        "commit_sha": snapshot.commit_sha,
        "content": x.chunk.content,
        "symbol_name": x.chunk.symbol_name,
        "score": x.score,
    } for x in kept[:4]]
    # Cross-language fallback (Vietnamese question on English repo): include README + core source files
    if not blocks:
        rd_row = db.scalar(
            select(CodeFile)
            .where(CodeFile.snapshot_id == snapshot.id, CodeFile.path.ilike("readme%"))
            .order_by(CodeFile.path)
            .limit(1)
        )
        if rd_row and rd_row.content:
            rd_lines = rd_row.content.splitlines()[:25]
            blocks.append({
                "path": rd_row.path,
                "line_start": 1,
                "line_end": max(1, len(rd_lines)),
                "commit_sha": snapshot.commit_sha,
                "content": "\n".join(rd_lines)[:900],
                "symbol_name": "README",
                "score": 1.0,
            })
        core_q = list(
            db.scalars(
                select(CodeFile)
                .where(CodeFile.snapshot_id == snapshot.id)
                .order_by(CodeFile.line_count.desc())
                .limit(8)
            ).all()
        )
        for cf in [
            f for f in core_q
            if not f.path.lower().endswith((".css", ".scss", ".lock", ".map", ".min.js", ".txt", ".md"))
            and "polyfill" not in f.path.lower()
        ][:2]:
            cf_lines = (cf.content or "").splitlines()[:25]
            blocks.append({
                "path": cf.path,
                "line_start": 1,
                "line_end": max(1, len(cf_lines)),
                "commit_sha": snapshot.commit_sha,
                "content": "\n".join(cf_lines)[:800],
                "symbol_name": cf.path.split("/")[-1],
                "score": 0.75,
            })
    if not blocks:
        return AnswerOut(
            answer="Không đủ bằng chứng trong snapshot hiện tại để trả lời câu hỏi này.",
            grounded=False,
            evidence=[],
            warnings=["No retrieved chunk passed the evidence threshold."],
        )
    try:
        history_turns = [{"role": h.role, "content": h.content} for h in payload.history]
        answer, warnings = synthesize(payload.question, blocks, history=history_turns)
    except Exception as exc:
        answer = "LLM không khả dụng; trả về evidence đã truy xuất."
        warnings = [provider_error(exc)]
    evidence = [EvidenceOut(
        path=b["path"],
        line_start=b["line_start"],
        line_end=b["line_end"],
        commit_sha=snapshot.commit_sha,
        github_url=evidence_url(repo, snapshot.commit_sha, b["path"], b["line_start"], b["line_end"]),
        score=round(float(b["score"]), 4),
        symbol_name=b["symbol_name"],
        repository_id=repo.id,
        tenant_id=repo.tenant_id,
    ) for b in blocks]
    return AnswerOut(answer=answer, grounded=not warnings, evidence=evidence, warnings=warnings)


@app.post("/api/repos/{repo_id}/inspect-selection", response_model=AnswerOut)
def inspect_selection(repo_id: str, payload: CodeEditRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot = _read_snapshot(db, repo_id, payload.commit_sha)
    row = db.scalar(select(CodeFile).where(CodeFile.snapshot_id == snapshot.id, CodeFile.path == payload.path))
    if not row:
        raise HTTPException(status_code=404, detail="File not found in snapshot")
    lines = row.content.splitlines()
    start, end = payload.line_start, payload.line_end
    if not 1 <= start <= end <= len(lines) or end - start >= 200:
        raise HTTPException(status_code=422, detail="Select 1–200 existing lines")
    content = "\n".join(lines[start-1:end])
    if len(content) > 50000:
        raise HTTPException(status_code=422, detail="Selected code is too large")
    block = {"path": row.path, "line_start": start, "line_end": end, "commit_sha": snapshot.commit_sha, "content": content}
    try:
        answer, warnings = synthesize(payload.instruction or "Explain this selected code, identify possible issues, and state what requires further verification.", [block])
    except Exception as exc:
        answer, warnings = "AI analysis unavailable; selected source remains available.", [provider_error(exc)]
    return AnswerOut(answer=answer, grounded=not warnings, warnings=warnings, evidence=[EvidenceOut(path=row.path, line_start=start, line_end=end, commit_sha=snapshot.commit_sha, score=1.0, github_url=evidence_url(repo,snapshot.commit_sha,row.path,start,end))])


@app.post("/api/repos/{repo_id}/code-edit")
def code_edit(repo_id: str, payload: CodeEditRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot = _read_snapshot(db, repo_id, payload.commit_sha)
    row = db.scalar(select(CodeFile).where(CodeFile.snapshot_id == snapshot.id, CodeFile.path == payload.path))
    if not row:
        raise HTTPException(status_code=404, detail="File not found in snapshot")
    if not 1 <= payload.line_start <= payload.line_end <= len(row.content.splitlines()) or payload.line_end - payload.line_start >= 200:
        raise HTTPException(status_code=422, detail="Select 1–200 existing lines")
    replacement = payload.replacement
    if replacement is None:
        if not payload.instruction.strip():
            raise HTTPException(status_code=422, detail="Enter an edit instruction")
        if not get_llm_status()["configured"]:
            raise HTTPException(status_code=503, detail="LLM not configured; manual replacement remains available")
        try:
            replacement = propose_edit(row.path, row.content, payload.line_start, payload.line_end, payload.instruction)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=provider_error(exc)) from None
    try:
        return {**prepare_edit(row.path, row.content, payload.line_start, payload.line_end, replacement), "commit_sha": snapshot.commit_sha, "path": row.path}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@app.get("/api/repos/{repo_id}/timeline")
def timeline(repo_id: str, limit: int = Query(default=200, ge=1, le=500), branch: str | None = None, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    commits = db.execute(
        select(CommitRecord, CommitChangeStat).outerjoin(CommitChangeStat, CommitChangeStat.commit_id == CommitRecord.id).where(CommitRecord.repository_id == repo_id)
        .order_by(CommitRecord.committed_at.desc()).limit(limit)
    ).all()
    return [{
        "sha": c.sha, "short_sha": c.sha[:8], "author_name": c.author_name,
        "message": c.message, "committed_at": c.committed_at.isoformat() if c.committed_at else None,
        "additions": stat.additions if stat else None, "deletions": stat.deletions if stat else None,
    } for c, stat in commits]


@app.get("/api/repos/{repo_id}/contributors")
def contributors(repo_id: str, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    """Return per-author commit contribution summary."""
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    commits = db.execute(
        select(CommitRecord, CommitChangeStat)
        .outerjoin(CommitChangeStat, CommitChangeStat.commit_id == CommitRecord.id)
        .where(CommitRecord.repository_id == repo_id)
        .order_by(CommitRecord.committed_at.desc())
    ).all()
    authors: dict[str, dict] = {}
    for c, stat in commits:
        name = c.author_name or "Unknown"
        if name not in authors:
            authors[name] = {"name": name, "commits": 0, "additions": 0, "deletions": 0, "first_commit": None, "last_commit": None}
        authors[name]["commits"] += 1
        if stat:
            authors[name]["additions"] += stat.additions or 0
            authors[name]["deletions"] += stat.deletions or 0
        if c.committed_at:
            ts = c.committed_at.isoformat()
            if authors[name]["last_commit"] is None:
                authors[name]["last_commit"] = ts
            authors[name]["first_commit"] = ts
    return sorted(authors.values(), key=lambda a: -a["commits"])


@app.get("/api/repos/{repo_id}/branches")
def list_branches(repo_id: str, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    """Return distinct branches available in snapshots."""
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    rows = db.scalars(
        select(Snapshot.branch).where(Snapshot.repository_id == repo_id, Snapshot.status == "ready").distinct()
    ).all()
    return {"branches": [b for b in rows if b], "canonical_url": repo.canonical_url}


@app.get("/api/repos/{repo_id}/export/report.docx")
def export_docx(repo_id: str, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    """Generate a simple DOCX analysis report for download."""
    from fastapi.responses import StreamingResponse
    import io
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snap = latest_snapshot(db, repo_id)
    if not snap:
        raise HTTPException(status_code=409, detail="No completed snapshot available")
    findings_rows = db.scalars(
        select(Finding).where(Finding.snapshot_id == snap.id).limit(50)
    ).all()
    commits = db.execute(
        select(CommitRecord, CommitChangeStat)
        .outerjoin(CommitChangeStat, CommitChangeStat.commit_id == CommitRecord.id)
        .where(CommitRecord.repository_id == repo_id)
        .order_by(CommitRecord.committed_at.desc()).limit(30)
    ).all()

    # Build plain-text DOCX using a minimal approach (no python-docx required)
    # Fallback: produce a UTF-8 text file wrapped as .docx using minimal ZIP+XML
    # We'll generate a real minimal OOXML .docx
    lines = [
        f"AI Codebase Archaeologist – Báo cáo Phân tích",
        f"Kho mã: {repo.owner}/{repo.name}",
        f"URL: {repo.canonical_url}",
        f"Commit SHA: {snap.commit_sha}",
        f"Nhánh: {snap.branch or 'N/A'}",
        f"",
        f"=== SỐ LIỆU TỔNG QUAN ===",
        f"Tệp: {snap.file_count}",
        f"Ký hiệu: {snap.symbol_count}",
        f"Phụ thuộc: {snap.dependency_count}",
        f"Chunk lập chỉ mục: {snap.chunk_count}",
        f"",
        f"=== NỢ KỸ THUẬT ({len(findings_rows)} mục) ===",
    ]
    for f in findings_rows:
        lines.append(f"[{f.severity.upper()}] {f.title}")
        if f.evidence_path:
            lines.append(f"  Tệp: {f.evidence_path}" + (f" L{f.line_start}" if f.line_start else ""))
        lines.append(f"  {f.description}")
    lines += ["", "=== LỊCH SỬ COMMIT (30 gần nhất) ==="]
    for c, stat in commits:
        dt = c.committed_at.strftime("%Y-%m-%d") if c.committed_at else "N/A"
        add = f"+{stat.additions}" if stat else ""
        lines.append(f"  {c.sha[:8]}  {dt}  {c.author_name}  {c.message[:80]}{('  ' + add) if add else ''}")

    text_content = "\r\n".join(lines)

    # Wrap in minimal OOXML .docx (ZIP)
    import zipfile
    content_types = '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
    rels = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
    word_rels = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>'

    def esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

    paragraphs = "".join(
        f'<w:p><w:r><w:t xml:space="preserve">{esc(line)}</w:t></w:r></w:p>'
        for line in lines
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>' + paragraphs + '</w:body></w:document>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/_rels/document.xml.rels", word_rels)
        zf.writestr("word/document.xml", doc_xml)
    buf.seek(0)
    filename = f"report_{repo.owner}_{repo.name}_{snap.commit_sha[:8]}.docx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/repos/{repo_id}/importance")
def file_importance(repo_id: str, commit_sha: str | None = None, limit: int = Query(default=10, ge=1, le=50),
                    db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    from .file_importance import snapshot_importance

    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot = _read_snapshot(db, repo_id, commit_sha)
    return {"commit_sha": snapshot.commit_sha, **snapshot_importance(db, snapshot.id, limit)}


@app.get("/api/repos/{repo_id}/graph")
def graph(repo_id: str, focus: str | None = None, commit_sha: str | None = None, limit: int = Query(default=500, ge=1, le=2000), db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot = _read_snapshot(db, repo_id, commit_sha)
    query = select(Dependency).where(Dependency.snapshot_id == snapshot.id)
    if focus:
        query = query.where((Dependency.source_path == focus) | (Dependency.target_path == focus))
    edge_count = db.scalar(select(func.count()).select_from(query.subquery()))
    deps = db.scalars(query.order_by(Dependency.source_path, Dependency.target_path, Dependency.id).limit(limit)).all()
    # Lightweight path index also covers isolated files and nodes outside the edge budget.
    paths = select(CodeFile.path).where(CodeFile.snapshot_id == snapshot.id).union(
        select(Dependency.source_path).where(Dependency.snapshot_id == snapshot.id),
        select(Dependency.target_path).where(Dependency.snapshot_id == snapshot.id))
    all_paths = sorted(db.scalars(paths).all())
    node_paths = sorted({d.source_path for d in deps} | {d.target_path for d in deps})
    if focus in all_paths and focus not in node_paths:
        node_paths.append(focus)
    nodes = [{"id": p, "label": p.split("/")[-1], "path": p} for p in node_paths]
    edges = [{
        "id": d.id, "source": d.source_path, "target": d.target_path,
        "kind": d.kind, "evidence_type": d.evidence_type, "confidence": d.confidence,
    } for d in deps]
    return {"snapshot_sha": snapshot.commit_sha, "nodes": nodes, "edges": edges, "all_paths": all_paths, "edge_count": edge_count}


@app.post("/api/repos/{repo_id}/impact")
def impact(repo_id: str, payload: ImpactRequest, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot = _read_snapshot(db, repo_id, payload.commit_sha)
    deps = db.scalars(select(Dependency).where(Dependency.snapshot_id == snapshot.id)).all()
    code_files = db.scalars(select(CodeFile).where(CodeFile.snapshot_id == snapshot.id)).all()
    known_paths = {f.path for f in code_files} | {d.source_path for d in deps} | {d.target_path for d in deps}
    if payload.target_path not in known_paths:
        raise HTTPException(status_code=404, detail="Target path does not exist in dependency graph")
    file_id_to_path = {f.id: f.path for f in code_files}
    syms = db.scalars(select(Symbol).where(Symbol.snapshot_id == snapshot.id)).all()
    stored_symbols = [
        {
            "path": file_id_to_path.get(s.file_id) or (s.qualified_name.split(":")[0] if ":" in s.qualified_name else ""),
            "name": s.name,
            "kind": s.kind,
            "line_start": s.line_start,
            "line_end": s.line_end,
        }
        for s in syms
    ]
    from .deep_impact import analyze_deep_impact
    return analyze_deep_impact(
        target_path=payload.target_path,
        depth=payload.depth,
        files=[(f.path, f.language or "text", f.content or "") for f in code_files],
        stored_deps=[(d.source_path, d.target_path, d.kind or "import") for d in deps],
        stored_symbols=stored_symbols,
        commit_sha=snapshot.commit_sha,
        line_start=payload.line_start,
        line_end=payload.line_end,
    )


@app.get("/api/repos/{repo_id}/findings")
def findings(repo_id: str, commit_sha: str | None = None, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snapshot = _read_snapshot(db, repo_id, commit_sha)
    rows = db.scalars(
        select(Finding).where(Finding.snapshot_id == snapshot.id).order_by(Finding.severity.desc(), Finding.kind.asc())
    ).all()
    # Keep only cited windows in memory, even when many findings reference large files.
    windows = {}
    for row in rows:
        if row.evidence_path and row.line_start:
            windows.setdefault(row.evidence_path, []).append(row)
    snippets = {}
    if windows:
        files = select(CodeFile.path, CodeFile.content).where(
            CodeFile.snapshot_id == snapshot.id, CodeFile.path.in_(windows)
        ).execution_options(yield_per=8)
        for path, content in db.execute(files):
            lines = content.splitlines()
            for row in windows[path]:
                end = min(row.line_start + 3, row.line_end or row.line_start)
                snippets[row.id] = [line[:240] for line in lines[row.line_start - 1:end]]
    return [{
        "excerpt": snippets.get(x.id, []), "commit_sha": snapshot.commit_sha,
        "id": x.id, "kind": x.kind, "severity": x.severity, "title": x.title,
        "description": x.description, "evidence_path": x.evidence_path,
        "line_start": x.line_start, "line_end": x.line_end,
        "meta": json.loads(x.meta_json or "{}"),
    } for x in rows]


def _snapshot_dict(s: Snapshot):
    summary = None
    if getattr(s, "summary_json", None):
        try:
            summary = json.loads(s.summary_json)
        except Exception:
            summary = None
    return {
        "id": s.id, "commit_sha": s.commit_sha, "branch": s.branch, "status": s.status,
        "file_count": s.file_count, "symbol_count": s.symbol_count,
        "dependency_count": s.dependency_count, "chunk_count": s.chunk_count,
        "summary": summary,
        "created_at": s.created_at,
    }


def _job_dict(job: AnalysisJob, db: Session | None = None):
    queue_position = None
    estimated_wait_seconds = None
    if db is not None and job.status == "queued":
        ahead = db.scalar(
            select(func.count())
            .select_from(AnalysisJob)
            .where(AnalysisJob.status == "queued", AnalysisJob.created_at < job.created_at)
        ) or 0
        running = db.scalar(
            select(func.count()).select_from(AnalysisJob).where(AnalysisJob.status == "running")
        ) or 0
        queue_position = int(ahead) + 1
        estimated_wait_seconds = (int(ahead) + int(running)) * 25

    elapsed_seconds = 0
    if job.created_at:
        end_dt = job.updated_at if job.status in ("completed", "failed", "cancelled") and job.updated_at else datetime.now(timezone.utc)
        c_dt = job.created_at if job.created_at.tzinfo else job.created_at.replace(tzinfo=timezone.utc)
        e_dt = end_dt if end_dt.tzinfo else end_dt.replace(tzinfo=timezone.utc)
        elapsed_seconds = max(0, int((e_dt - c_dt).total_seconds()))

    try:
        logs = json.loads(getattr(job, "logs_json", None) or "[]")
    except Exception:
        logs = []

    return {
        "id": job.id,
        "repository_id": job.repository_id,
        "requested_ref": job.requested_ref,
        "status": job.status,
        "phase": job.phase,
        "progress": job.progress,
        "files_processed": getattr(job, "files_processed", 0) or 0,
        "files_total": getattr(job, "files_total", 0) or 0,
        "current_file": getattr(job, "current_file", None),
        "logs": logs[-20:],
        "cancelled_mode": getattr(job, "cancelled_mode", None),
        "queue_position": queue_position,
        "estimated_wait_seconds": estimated_wait_seconds,
        "elapsed_seconds": elapsed_seconds,
        "snapshot_id": job.snapshot_id,
        "error": job.error,
        "skipped_files": json.loads(job.skipped_files_json or "{}"),
        "created_at": job.created_at,
        "updated_at": job.updated_at,
    }


def _verify_github_signature(raw_body: bytes, signature_header: str | None, secret: str) -> bool:
    """Verify GitHub X-Hub-Signature-256 HMAC header in constant time."""
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


@app.post("/api/webhooks/github")
async def github_webhook(request: Request, db: Session = Depends(get_db)):
    """Receive GitHub push / pull_request webhooks and enqueue re-analysis for tracked repos."""
    raw_body = await request.body()
    if settings.environment == "production" and not settings.github_webhook_secret:
        raise HTTPException(503,"Webhook is not configured")
    if settings.github_webhook_secret:
        sig = request.headers.get("x-hub-signature-256")
        if not _verify_github_signature(raw_body, sig, settings.github_webhook_secret):
            raise HTTPException(status_code=401, detail="Invalid webhook signature")

    event = request.headers.get("x-github-event", "ping")
    if event == "ping":
        return {"status": "pong"}

    try:
        payload = json.loads(raw_body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    if event not in ("push", "pull_request"):
        return {"status": "ignored", "event": event, "triggered_jobs": []}

    repo_info = payload.get("repository") or {}
    full_name = (repo_info.get("full_name") or "").strip()
    if "/" not in full_name:
        return {"status": "ignored", "event": event, "triggered_jobs": []}

    owner, name = full_name.split("/", 1)
    ref = payload.get("ref")
    branch = ref.removeprefix("refs/heads/") if isinstance(ref, str) and ref.startswith("refs/heads/") else None

    matching_repos = db.scalars(
        select(Repository).where(
            func.lower(Repository.owner) == owner.lower(),
            func.lower(Repository.name) == name.lower(),
        )
    ).all()

    triggered = [_job_dict(_queue_repo_sync(db, repo, branch)) for repo in matching_repos]
    return {"status": "ok", "event": event, "triggered_jobs": triggered}


@app.get("/api/metrics")
def get_metrics(db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    """Return aggregate indexing and quality metrics for M6 observability."""
    repo_filter = ((Repository.tenant_id.is_(None)) | (Repository.tenant_id == "00000000-0000-0000-0000-000000000001")) & Repository.canonical_url.startswith("https://github.com/")
    if user is not None:
        tenant_id = get_user_tenant_id(user)
        repo_filter = (Repository.tenant_id == tenant_id) | (Repository.tenant_id == "00000000-0000-0000-0000-000000000001")

    repo_ids = db.scalars(select(Repository.id).where(repo_filter)).all()
    if not repo_ids:
        return {
            "repositories_total": 0,
            "snapshots_completed": 0,
            "jobs": {"queued": 0, "running": 0, "completed": 0, "failed": 0},
            "indexed": {"files": 0, "symbols": 0, "dependencies": 0, "chunks": 0, "findings": 0, "pull_requests": 0},
            "llm_configured": bool(settings.llm_base_url and settings.llm_api_key and settings.llm_model),
        }

    job_rows = db.execute(
        select(AnalysisJob.status, func.count(AnalysisJob.id))
        .where(AnalysisJob.repository_id.in_(repo_ids))
        .group_by(AnalysisJob.status)
    ).all()
    job_counts = {"queued": 0, "running": 0, "completed": 0, "failed": 0}
    for status_name, count_val in job_rows:
        if status_name in job_counts:
            job_counts[status_name] = int(count_val)

    snapshot_ids = db.scalars(
        select(Snapshot.id).where(Snapshot.repository_id.in_(repo_ids), Snapshot.status == "ready")
    ).all()
    return {
        "repositories_total": len(repo_ids),
        "snapshots_completed": len(snapshot_ids),
        "jobs": job_counts,
        "indexed": {
            "files": int(db.scalar(select(func.count(CodeFile.id)).where(CodeFile.snapshot_id.in_(snapshot_ids))) or 0) if snapshot_ids else 0,
            "symbols": int(db.scalar(select(func.count(Symbol.id)).where(Symbol.snapshot_id.in_(snapshot_ids))) or 0) if snapshot_ids else 0,
            "dependencies": int(db.scalar(select(func.count(Dependency.id)).where(Dependency.snapshot_id.in_(snapshot_ids))) or 0) if snapshot_ids else 0,
            "chunks": int(db.scalar(select(func.count(Chunk.id)).where(Chunk.snapshot_id.in_(snapshot_ids))) or 0) if snapshot_ids else 0,
            "findings": int(db.scalar(select(func.count(Finding.id)).where(Finding.snapshot_id.in_(snapshot_ids))) or 0) if snapshot_ids else 0,
            "pull_requests": int(db.scalar(select(func.count(PullRequest.id)).where(PullRequest.repository_id.in_(repo_ids))) or 0),
        },
        "llm_configured": bool(settings.llm_base_url and settings.llm_api_key and settings.llm_model),
    }


def _pick_root_entry_path(files_list: list[str], fallback_path: str | None = None, important_files: list[dict] | None = None) -> str | None:
    if not files_list:
        return fallback_path
    preferred = (
        "index.php", "main.py", "app.py", "server.py", "manage.py", "index.ts", "index.js",
        "app/page.tsx", "src/app/page.tsx", "src/main/webapp/index.jsp", "index.html", "program.cs",
    )
    low_map = {p.lower(): p for p in files_list}
    for cand in preferred:
        if cand in low_map:
            return low_map[cand]
    root_match = next(
        (p for p in sorted(files_list, key=lambda x: (x.count("/"), x))
         if p.split("/")[-1].lower() in {"index.php", "main.py", "app.py", "server.py", "index.jsp", "index.html", "program.cs"}),
        None,
    )
    if root_match:
        return root_match
    if fallback_path and fallback_path in files_list:
        return fallback_path
    if important_files:
        for row in important_files:
            if row.get("path") in files_list:
                return row["path"]
    readme_hit = next((p for p in files_list if p.lower().startswith("readme.")), None)
    return readme_hit or files_list[0]


def _analysis_data(db, repo, snap):
    import re as _re
    from .analysis_view import analyze, is_generic_upload_name
    from .uploads import SourceUpload
    files = db.execute(select(CodeFile.path, CodeFile.language, CodeFile.content)
                       .where(CodeFile.snapshot_id == snap.id).order_by(CodeFile.path)).all()
    deps = db.execute(select(Dependency.source_path, Dependency.target_path, Dependency.kind)
                      .where(Dependency.snapshot_id == snap.id)).all()
    raw = db.scalar(select(AnalysisJob.skipped_files_json).where(
        AnalysisJob.snapshot_id == snap.id, AnalysisJob.repository_id == repo.id
    ).order_by(AnalysisJob.created_at.desc()).limit(1))
    count = None
    if raw:
        data = json.loads(raw)
        if isinstance(data, dict):
            count = sum(data.values()) if all(isinstance(v,int) for v in data.values()) else len(data)

    upload_row = db.execute(
        select(SourceUpload.filename, SourceUpload.source_mode)
        .join(AnalysisJob, SourceUpload.job_id == AnalysisJob.id)
        .where(AnalysisJob.repository_id == repo.id)
        .order_by(AnalysisJob.created_at.desc())
        .limit(1)
    ).first()
    url_low = (repo.canonical_url or "").lower()
    source_mode = (
        upload_row.source_mode
        if upload_row
        else (
            "zip" if url_low.startswith("zip://")
            else "rar" if url_low.startswith("rar://")
            else "folder" if url_low.startswith("folder://")
            else "snippet" if url_low.startswith("snippet://")
            else "git"
        )
    )
    if upload_row and upload_row.filename:
        archive_name = upload_row.filename
    elif source_mode == "zip":
        archive_name = repo.name if repo.name.lower().endswith(".zip") else f"{repo.name}.zip"
    elif source_mode == "rar":
        archive_name = repo.name if repo.name.lower().endswith(".rar") else f"{repo.name}.rar"
    elif source_mode == "git":
        archive_name = f"{repo.owner}/{repo.name}"
    else:
        archive_name = repo.name

    raw_display = (repo.display_name or "").strip()
    archive_stem = archive_name.rsplit(".", 1)[0] if archive_name.lower().endswith((".zip", ".rar")) else archive_name
    default_names = {repo.name.casefold(), archive_name.casefold(), archive_stem.casefold()}

    snap_meta: dict = {}
    if snap.summary_json:
        try:
            parsed_meta = json.loads(snap.summary_json)
            if isinstance(parsed_meta, dict):
                snap_meta = parsed_meta
        except Exception:
            snap_meta = {}
    explicit_custom = snap_meta.get("custom_display_name")
    prev_auto_name = (snap_meta.get("auto_display_name") or "").strip()

    facts = analyze(files, deps, raw_display or repo.name, count)
    try:
        rich = snapshot_summary(db, repo, snap, "vi", enrich=False) or {}
    except Exception:
        rich = {}

    ov = dict(facts.get("overview") or {})
    suggested_name = (ov.get("suggested_name") or "").strip() or None
    is_superseded_auto = bool(
        explicit_custom is not True
        and raw_display
        and suggested_name
        and raw_display != suggested_name
        and (
            (prev_auto_name and raw_display == prev_auto_name)
            or bool(_re.search(r"^(?:đồ\s*án|bài\s*tập|báo\s*cáo)\b.*\b\d{6,}\b", raw_display, _re.I))
            or (raw_display.casefold().endswith(" admin") and not suggested_name.casefold().endswith(" admin"))
        )
    )
    has_custom_name = (
        bool(raw_display)
        and (
            explicit_custom is True
            or (
                raw_display.casefold() not in default_names
                and not is_generic_upload_name(raw_display)
                and not is_superseded_auto
            )
        )
    )

    if has_custom_name:
        effective_name = raw_display
    elif suggested_name and ((ov.get("suggested_source") or {}).get("strong_title") or source_mode in ("zip", "rar", "folder", "snippet") or is_generic_upload_name(repo.name)):
        effective_name = suggested_name
        if source_mode in ("zip", "rar", "folder", "snippet") and (raw_display != suggested_name or prev_auto_name != suggested_name):
            try:
                repo.display_name = suggested_name[:200]
                snap_meta["auto_display_name"] = suggested_name[:200]
                snap_meta["custom_display_name"] = False
                snap.summary_json = json.dumps(snap_meta, ensure_ascii=False)
                db.commit()
            except Exception:
                db.rollback()
    else:
        effective_name = facts.get("name") or raw_display or repo.name

    facts["name"] = effective_name
    ov["title"] = effective_name
    ov["archive_name"] = archive_name
    ov["source_mode"] = source_mode
    ov["has_custom_name"] = has_custom_name

    if rich.get("app_kind_label"):
        ov["domain"] = rich["app_kind_label"]
    what_txt = rich.get("what_it_does") or ov.get("what_it_does") or ""
    if what_txt and effective_name:
        for old_prefix in (
            archive_name,
            archive_stem,
            repo.name,
            raw_display,
            suggested_name,
            rich.get("project_name"),
        ):
            if old_prefix and old_prefix != effective_name and what_txt.startswith(old_prefix + " "):
                what_txt = effective_name + what_txt[len(old_prefix):]
                break
    if what_txt:
        ov["what_it_does"] = what_txt
    caps = rich.get("domain_capabilities") or []
    if caps:
        ov["highlights"] = [c["title"] for c in caps[:6] if isinstance(c, dict) and c.get("title")]
    if rich.get("purpose_source") and not ov.get("suggested_source"):
        ov["source"] = {"path": rich["purpose_source"], "line_start": 1, "line_end": 1, "label": rich["purpose_source"]}

    # Use the exact AST and cross-file links already produced for this report.
    # The persisted ingestion tables can be sparse for older snapshots, so a
    # second query to /importance would otherwise misleadingly rank every file
    # with zero symbols and zero references.
    from collections import Counter
    from .file_importance import IndexedFile, rank_files

    symbol_count: Counter[str] = Counter()
    first_symbol: dict[str, int] = {}
    for symbol in facts.get("symbols", []):
        path = symbol.get("path")
        line = symbol.get("line_start")
        if path:
            symbol_count[path] += 1
            if isinstance(line, int):
                first_symbol[path] = min(line, first_symbol.get(path, line))
    source_edges = [(edge["source"], edge["target"]) for edge in facts.get("edges", [])
                    if edge.get("source") and edge.get("target")]
    ranked_files = rank_files(
        (IndexedFile(path, symbol_count[path], first_symbol.get(path)) for path in facts.get("files", [])),
        source_edges,
        limit=7,
    )
    facts["importance"] = {
        "algorithm": "source_ast_graph_personalized_pagerank",
        "partial": False,
        "files": ranked_files,
    }
    ov["root_entry_path"] = _pick_root_entry_path(
        facts.get("files", []),
        (ov.get("suggested_source") or ov.get("source") or {}).get("path"),
        ranked_files,
    )
    facts["overview"] = ov
    return facts


@app.get("/api/repos/{repo_id}/analysis")
def analysis_view(repo_id: str, commit_sha: str, db: Session = Depends(get_db),
                  user: Optional[User] = Depends(get_current_user_optional)):
    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(404, "Repository not found")
    repo_access(repo, user)
    snap = _read_snapshot(db, repo_id, commit_sha)
    return _analysis_data(db, repo, snap)


def _report_summary(db, repo, snap):
    summary = dict(snapshot_summary(db,repo,snap) or {})
    facts = _analysis_data(db,repo,snap)
    summary["analysis_name"] = facts["name"]
    summary["analysis_issues"] = facts["issues"]
    summary["analysis_metrics"] = (f"{len(facts['files'])} tệp · {facts['lines']} dòng · "
        f"{len(facts['features'])} nhóm chức năng · {facts['route_count']} route · "
        f"{facts['api_count']} API · {facts['tables']} bảng · {len(facts['issues'])} cảnh báo")
    ov = facts.get("overview") or {}
    existing_profile = dict(summary.get("project_profile") or {})
    best_purpose = ov.get("what_it_does") or summary.get("what_it_does") or existing_profile.get("purpose") or ""
    if not best_purpose and facts.get("summary"):
        entry = facts["summary"]
        best_purpose = f"{entry['label']} ({entry['path']}:{entry['line_start']})"
    summary["project_profile"] = {
        "topic": ov.get("domain") or existing_profile.get("topic") or summary.get("app_kind_label") or "Dự án phần mềm",
        "purpose": best_purpose,
        "audience": ", ".join(ov.get("audience") or []) or (", ".join(r["label"] for r in facts["roles"]) if facts["roles"] else existing_profile.get("audience") or "Người dùng & Nhóm phát triển"),
        "problem_solved": (
            f"{len(facts['features'])} nhóm chức năng · {facts['route_count']} route · "
            f"{facts['api_count']} API có bằng chứng · {facts['tables']} bảng dữ liệu."
        ),
    }
    if facts["features"]:
        summary["feature_cards"] = [
            dict(
                title=g["name"],
                desc=g["description"],
                path=(g["routes"][0]["path"] if g.get("routes") else (g["handlers"][0]["path"] if g.get("handlers") else "chưa xác định")),
                line=(g["routes"][0]["line_start"] if g.get("routes") else (g["handlers"][0]["line_start"] if g.get("handlers") else 1)),
                routes=[r["label"].replace("@WebServlet ", "").replace("PHP ", "") for r in g.get("routes", [])[:6]],
                calls=list(dict.fromkeys(v["label"] for v in g.get("calls", []) if v.get("label", "").endswith("()")))[:4],
                tables=list(dict.fromkeys(t["label"] for t in g.get("tables", [])))[:6],
            )
            for g in facts["features"]
        ]
    return summary


@app.get("/api/repos/{repo_id}/export/preview")
def export_report_preview(
    repo_id: str,
    template: str = Query(default="academic"),
    sections: str = Query(default=""),
    commit_sha: str | None = None,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Return the report sections for preview."""
    from .report_builder import build_report_data

    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snap = _read_snapshot(db, repo_id, commit_sha)
    sec_list = [s.strip() for s in sections.split(",") if s.strip()] if sections else None
    return build_report_data(db, repo, snap, template=template, selected_sections=sec_list, summary=_report_summary(db, repo, snap))


@app.get("/api/repos/{repo_id}/export/report")
def export_report_file(
    repo_id: str,
    format: str = Query(default="pdf", pattern="^(pdf|docx|md|markdown)$"),
    template: str = Query(default="academic"),
    sections: str = Query(default=""),
    commit_sha: str | None = None,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Xuất báo cáo chuẩn A4 theo định dạng DOCX, PDF hoặc Markdown."""
    import io
    from .report_builder import build_report_data, render_docx, render_markdown, render_pdf

    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snap = _read_snapshot(db, repo_id, commit_sha)
    sec_list = [s.strip() for s in sections.split(",") if s.strip()] if sections else None
    data = build_report_data(db, repo, snap, template=template, selected_sections=sec_list, summary=_report_summary(db, repo, snap))

    fmt = format.strip().lower()
    if fmt == "md" or fmt == "markdown":
        content = render_markdown(data)
        ext, media = "md", "text/markdown; charset=utf-8"
    elif fmt == "pdf":
        content = render_pdf(data)
        ext, media = "pdf", "application/pdf"
    else:
        content = render_docx(data)
        ext, media = "docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    filename = f"{data['filename_base']}.{ext}"
    return StreamingResponse(
        io.BytesIO(content),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/repos/{repo_id}/feature-evidence")
def feature_evidence(repo_id: str, commit_sha: str|None = None, db: Session = Depends(get_db), user: Optional[User] = Depends(get_current_user_optional)):
    from .static_features import build_view_inventory, extract_routes
    repo = db.get(Repository, repo_id)
    if not repo: raise HTTPException(404, "Repository not found")
    repo_access(repo, user)
    snap = _read_snapshot(db, repo_id, commit_sha)
    rows = db.execute(
        select(CodeFile.path, CodeFile.content)
        .where(CodeFile.snapshot_id == snap.id, CodeFile.language.in_(["python", "typescript", "javascript"]))
        .order_by(CodeFile.path)
        .limit(501)
    ).all()
    deps = db.execute(select(Dependency.source_path, Dependency.target_path).where(Dependency.snapshot_id == snap.id)).all()
    adj: dict[str, list[str]] = {}
    for src, dst in deps:
        adj.setdefault(src, []).append(dst)

    routes = []; scanned = 0; chars = 0
    for path, content in rows[:500]:
        if chars + len(content) > 8_000_000 or len(routes) >= 500: break
        chars += len(content); scanned += 1
        for r in extract_routes(path, content):
            imports = adj.get(path, [])[:6]
            db_targets = [p for p in imports if any(k in p.lower() for k in ("model", "schema", "database", "db", "prisma", "sql"))]
            r["journey"] = [
                {"stage": "route_declaration", "path": path, "line": r["line_start"], "verified": "static_confirmed"},
                {"stage": "handler", "symbol": r["handler"], "path": path, "line": r["handler_line_start"], "verified": "static_confirmed"},
                *[{"stage": "imported_module", "path": imp, "verified": "static_confirmed"} for imp in imports[:3]],
                *[{"stage": "data_layer_candidate", "path": dbp, "verified": "inferred"} for dbp in db_targets[:2]],
            ]
            routes.append(r)
    paths = db.scalars(select(CodeFile.path).where(CodeFile.snapshot_id == snap.id)).all()
    views = build_view_inventory(paths, routes)
    return {"commit_sha": snap.commit_sha, "files_scanned": scanned, "truncated": scanned < len(rows) or len(routes) > 500, "routes": routes[:500], "views": views, "scope": "static Python & JS/TS route extraction with import-resolved dependency hops"}


@app.get("/api/repos/{repo_id}/pulls")
def pull_requests(repo_id:str,db:Session=Depends(get_db),user:Optional[User]=Depends(get_current_user_optional)):
    repo=db.get(Repository,repo_id)
    if not repo:raise HTTPException(404,"Repository not found")
    repo_access(repo,user)
    rows=db.scalars(select(PullRequest).where(PullRequest.repository_id==repo_id).order_by(PullRequest.number.desc()).limit(200)).all()
    return [{"number":p.number,"title":p.title,"state":p.state,"author_name":p.author_name,"head_sha":p.head_sha,"base_branch":p.base_branch,"merged_at":p.merged_at,"closed_at":p.closed_at,"created_at":p.created_at_gh,"url":f"https://github.com/{repo.owner}/{repo.name}/pull/{p.number}"} for p in rows]


@app.get("/api/repos/{repo_id}/notes")
def list_evidence_notes(repo_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    rows = db.scalars(
        select(EvidenceNote)
        .where(EvidenceNote.repository_id == repo_id, EvidenceNote.user_id == user.id)
        .order_by(EvidenceNote.created_at.desc())
        .limit(200)
    ).all()
    return [
        {
            "id": n.id,
            "commit_sha": n.commit_sha,
            "path": n.path,
            "line_start": n.line_start,
            "line_end": n.line_end,
            "snippet": n.snippet,
            "url": n.url,
            "note": n.note,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@app.post("/api/repos/{repo_id}/notes")
def create_evidence_note(repo_id: str, payload: EvidenceNoteCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snap = _read_snapshot(db, repo_id, payload.commit_sha)
    row = db.scalar(select(CodeFile).where(CodeFile.snapshot_id == snap.id, CodeFile.path == payload.path))
    if not row:
        raise HTTPException(status_code=404, detail="File not found in analyzed snapshot")
    snippet = "\n".join(payload.excerpt(row.content or ""))
    url = evidence_url(repo, snap.commit_sha, row.path, payload.line_start, payload.line_end)
    item = EvidenceNote(
        repository_id=repo.id,
        user_id=user.id,
        commit_sha=snap.commit_sha,
        path=row.path,
        line_start=payload.line_start,
        line_end=payload.line_end,
        snippet=snippet,
        url=url,
        note=payload.note.strip(),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "commit_sha": item.commit_sha,
        "path": item.path,
        "line_start": item.line_start,
        "line_end": item.line_end,
        "snippet": item.snippet,
        "url": item.url,
        "note": item.note,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


@app.patch("/api/repos/{repo_id}/notes/{note_id}")
def edit_note(repo_id: str, note_id: str, payload: EvidenceNoteUpdate,
              db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = db.get(EvidenceNote, note_id)
    if not item or item.repository_id != repo_id or item.user_id != user.id:
        raise HTTPException(404, "Note not found")
    if not payload.note.strip():
        raise HTTPException(422, "Empty note")
    item.note = payload.note.strip()
    db.commit()
    return {"id": note_id, "note": item.note}


@app.delete("/api/repos/{repo_id}/notes/{note_id}")
def delete_evidence_note(repo_id: str, note_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = db.get(EvidenceNote, note_id)
    if not item or item.repository_id != repo_id or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Note not found")
    db.delete(item)
    db.commit()
    return {"status": "deleted", "id": note_id}


# ---------------------------------------------------------------------------
# Essential User Capabilities: Share Link, Onboarding, Security Audit, E2E Flows & Single-Model AI Tasks
# ---------------------------------------------------------------------------

def _load_snapshot_intel_data(db: Session, repo_id: str, commit_sha: str | None = None, *, with_symbols=True):
    snap = _read_snapshot(db, repo_id, commit_sha)
    file_rows = db.execute(
        select(CodeFile.path, CodeFile.language, CodeFile.content)
        .where(CodeFile.snapshot_id == snap.id)
        .order_by(CodeFile.path)
        .execution_options(yield_per=128)
    )
    files = [(p, lg or "text", c or "") for p, lg, c in file_rows]
    sym_rows = db.execute(
        select(Symbol, CodeFile.path)
        .join(CodeFile, Symbol.file_id == CodeFile.id)
        .where(Symbol.snapshot_id == snap.id)
        .limit(4000)
    ).all() if with_symbols else []
    symbols = []
    for sym, path in sym_rows:
        sym.path = path
        symbols.append(sym)
    deps = list(db.execute(select(Dependency.source_path, Dependency.target_path).where(Dependency.snapshot_id == snap.id)).all())
    return snap, files, symbols, [(s, t) for s, t in deps]


@app.post("/api/repos/{repo_id}/share")
def enable_share_link(
    repo_id: str,
    rotate: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Enable or rotate a read-only share token so teammates can inspect this project without 403."""
    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(status_code=404, detail="Repository not found")
    require_owned_repo(repo, user)
    if rotate or not repo.share_token:
        repo.share_token = secrets.token_urlsafe(24)
        db.commit()
        db.refresh(repo)
    return {"repo_id": repo.id, "share_enabled": True, "share_token": repo.share_token}


@app.delete("/api/repos/{repo_id}/share")
def revoke_share_link(
    repo_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Revoke active read-only share token for this repository."""
    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(status_code=404, detail="Repository not found")
    require_owned_repo(repo, user)
    repo.share_token = None
    db.commit()
    return {"repo_id": repo.id, "share_enabled": False}


@app.get("/api/repos/{repo_id}/onboarding")
def get_repo_onboarding(
    repo_id: str,
    lang: str = Query(default="vi"),
    commit_sha: str | None = None,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Ordered file reading path, .env inspector, and runbook commands for fast onboarding."""
    from .essential_intel import build_onboarding_pack

    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snap, files, symbols, deps = _load_snapshot_intel_data(db, repo_id, commit_sha)
    return build_onboarding_pack(files, symbols, deps, snap.commit_sha, lang=lang)


@app.get("/api/repos/{repo_id}/security-audit")
def get_repo_security_audit(
    repo_id: str,
    lang: str = Query(default="vi"),
    commit_sha: str | None = None,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Real-world secret exposure & static security vulnerability scan with strict masking."""
    from .essential_intel import scan_security_audit

    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snap, files, _symbols, _deps = _load_snapshot_intel_data(db, repo_id, commit_sha, with_symbols=False)
    return scan_security_audit(files, snap.commit_sha, lang=lang)


@app.get("/api/repos/{repo_id}/e2e-flows")
def get_repo_e2e_flows(
    repo_id: str,
    commit_sha: str | None = None,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Link Frontend API calls -> Backend route handlers -> Data models/tables."""
    from .essential_intel import extract_e2e_flows

    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snap, files, _symbols, deps = _load_snapshot_intel_data(db, repo_id, commit_sha, with_symbols=False)
    from .static_calculations import add_calculations
    return add_calculations(extract_e2e_flows(files, deps, snap.commit_sha),files)


@app.post("/api/repos/{repo_id}/ai-task")
def run_repo_ai_task(
    repo_id: str,
    payload: AITaskRequest,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Execute any single-model grounded AI workflow (onboarding, security, flow, impact)."""
    from .essential_intel import execute_single_model_task

    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snap, files, symbols, deps = _load_snapshot_intel_data(db, repo_id, payload.commit_sha)
    return execute_single_model_task(
        repo=repo,
        commit_sha=snap.commit_sha,
        files=files,
        symbols=symbols,
        deps=deps,
        task=payload.task,
        target_path=payload.target_path,
        line_start=payload.line_start,
        line_end=payload.line_end,
        finding_title=payload.finding_title,
        finding_kind=payload.finding_kind,
        route=payload.route,
        lang=payload.lang,
    )


@app.get("/api/repos/{repo_id}/docs-drift")
def get_repo_docs_drift(
    repo_id: str,
    lang: str = Query(default="vi"),
    commit_sha: str | None = None,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Detect semantic drift between README/docs claims and actual code routes, files, and env vars."""
    from .essential_intel import detect_docs_drift

    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snap, files, symbols, deps = _load_snapshot_intel_data(db, repo_id, commit_sha)
    return detect_docs_drift(files, symbols, deps, snap.commit_sha, lang=lang)


@app.get("/api/repos/{repo_id}/snapshot-diff")
def get_repo_snapshot_diff(
    repo_id: str,
    base_sha: str | None = None,
    head_sha: str | None = None,
    lang: str = Query(default="vi"),
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Compare two snapshots of the same repository (structural, route, and security evolution)."""
    from .essential_intel import compute_snapshot_diff

    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)

    ready_snaps = list(
        db.scalars(
            select(Snapshot)
            .where(Snapshot.repository_id == repo_id, Snapshot.status == "ready")
            .order_by(Snapshot.created_at.desc(), Snapshot.id.desc())
            .limit(12)
        ).all()
    )
    if len(ready_snaps) < 2 and (not base_sha or not head_sha):
        raise HTTPException(status_code=409, detail="Need at least two completed snapshots to compare")

    head_snap = _read_snapshot(db, repo_id, head_sha) if head_sha else ready_snaps[0]
    base_snap = _read_snapshot(db, repo_id, base_sha) if base_sha else next((s for s in ready_snaps if s.id != head_snap.id), ready_snaps[-1])

    def _load_hashes_and_files(snap_obj: Snapshot):
        rows = db.execute(
            select(CodeFile.path, CodeFile.language, CodeFile.content, CodeFile.content_hash)
            .where(CodeFile.snapshot_id == snap_obj.id)
            .order_by(CodeFile.path)
            .limit(1200)
        ).all()
        f_list = [(p, lg or "text", c or "") for p, lg, c, _h in rows]
        h_map = {p: (h or "") for p, _lg, _c, h in rows}
        return f_list, h_map

    base_files, base_hashes = _load_hashes_and_files(base_snap)
    head_files, head_hashes = _load_hashes_and_files(head_snap)
    return compute_snapshot_diff(
        base_sha=base_snap.commit_sha,
        head_sha=head_snap.commit_sha,
        base_files=base_files,
        head_files=head_files,
        base_hashes=base_hashes,
        head_hashes=head_hashes,
        base_meta={"symbol_count": base_snap.symbol_count, "dependency_count": base_snap.dependency_count},
        head_meta={"symbol_count": head_snap.symbol_count, "dependency_count": head_snap.dependency_count},
        lang=lang,
    )


@app.get("/api/repos/{repo_id}/coverage")
def get_repo_coverage(
    repo_id: str,
    lang: str = Query(default="vi"),
    commit_sha: str | None = None,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Return honest static analysis denominators: files parsed, imports resolved, and limitations."""
    from .essential_intel import build_coverage_report

    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snap, files, _symbols, deps = _load_snapshot_intel_data(db, repo_id, commit_sha, with_symbols=False)
    job = db.scalar(
        select(AnalysisJob)
        .where(AnalysisJob.snapshot_id == snap.id)
        .order_by(AnalysisJob.created_at.desc())
        .limit(1)
    )
    skipped = {}
    if job and job.skipped_files_json:
        try:
            parsed = json.loads(job.skipped_files_json)
            if isinstance(parsed, dict):
                skipped = parsed
        except Exception:
            skipped = {}
    return build_coverage_report(files, deps, skipped, snap.commit_sha, lang=lang)


@app.get("/api/repos/{repo_id}/erd")
def get_repo_erd(
    repo_id: str,
    lang: str = Query(default="vi"),
    commit_sha: str | None = None,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Extract database tables, columns, PK/FK relations, and Mermaid erDiagram directly from source files."""
    from .erd_extractor import extract_erd_from_files

    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo_access(repo, user)
    snap = _read_snapshot(db, repo_id, commit_sha)
    files = list(
        db.scalars(
            select(CodeFile)
            .where(CodeFile.snapshot_id == snap.id, or_(
                CodeFile.path.ilike("%.sql"), CodeFile.path.ilike("%.prisma"),
                CodeFile.path.ilike("%.py"), CodeFile.path.ilike("%.cs"), CodeFile.path.ilike("%.java"),
                CodeFile.path.ilike("%.php"),
            ))
            .order_by(CodeFile.path)
        ).all()
    )
    payload = extract_erd_from_files(files, lang=lang)
    payload["commit_sha"] = snap.commit_sha
    return payload

