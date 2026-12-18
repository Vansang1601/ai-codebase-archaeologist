"""Durable, tenant-scoped chunk ingestion for source archives."""
from hashlib import sha256
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Integer, LargeBinary, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .auth import get_current_user, get_user_tenant_id
from .auth_models import Tenant, User
from .database import Base, get_db
from .models import AnalysisJob, Repository, Snapshot, uid

router = APIRouter(prefix="/api/source-uploads", tags=["source uploads"])
CHUNK_BYTES = 4 * 1024 * 1024
MAX_BYTES = 1024 * 1024 * 1024  # 1 GiB max archive upload (chunked 4 MiB)


class SourceUpload(Base):
    __tablename__ = "source_uploads"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(200))
    source_mode: Mapped[str] = mapped_column(String(16))
    size_bytes: Mapped[int] = mapped_column(Integer)
    received: Mapped[int] = mapped_column(Integer, default=0)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), index=True)


class SourceUploadPart(Base):
    __tablename__ = "source_upload_parts"
    upload_id: Mapped[str] = mapped_column(ForeignKey("source_uploads.id", ondelete="CASCADE"), primary_key=True)
    offset: Mapped[int] = mapped_column(Integer, primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)


class UploadStart(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    source_mode: str = Field(default="zip", pattern="^(zip|rar|folder|snippet)$")
    size_bytes: int = Field(gt=0, le=MAX_BYTES)


def require_upload(db: Session, upload_id: str, user: User, *, lock=False):
    query = select(SourceUpload).where(SourceUpload.id == upload_id, SourceUpload.tenant_id == get_user_tenant_id(user))
    upload = db.scalar(query.with_for_update() if lock else query)
    if not upload:
        raise HTTPException(404, "Upload not found")
    return upload


def upload_state(db, upload):
    job = db.get(AnalysisJob, upload.job_id) if upload.job_id else None
    return {"upload_id": upload.id, "received": upload.received, "size_bytes": upload.size_bytes,
            "job_id": job.id if job else None, "repository_id": job.repository_id if job else None}


@router.post("")
def start(payload: UploadStart, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tenant_id = get_user_tenant_id(user)
    db.scalar(select(Tenant.id).where(Tenant.id == tenant_id).with_for_update())
    unfinished = db.scalar(select(func.count()).select_from(SourceUpload).where(
        SourceUpload.tenant_id == tenant_id, SourceUpload.job_id.is_(None),
    ))
    if unfinished >= 8:
        raise HTTPException(429, "Resume or cancel an incomplete upload before starting another")
    upload = SourceUpload(tenant_id=tenant_id, **payload.model_dump())
    db.add(upload)
    db.commit()
    return upload_state(db, upload)


@router.get("/{upload_id}")
def status(upload_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return upload_state(db, require_upload(db, upload_id, user))


@router.delete("/{upload_id}", status_code=204)
def discard(upload_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    upload = require_upload(db, upload_id, user, lock=True)
    if upload.job_id:
        raise HTTPException(409, "Upload already has an analysis job")
    db.delete(upload)
    db.commit()


@router.put("/{upload_id}/parts/{offset}")
async def append(upload_id: str, offset: int, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    require_upload(db, upload_id, user)
    data = bytearray()
    async for part in request.stream():
        if len(data) + len(part) > CHUNK_BYTES:
            raise HTTPException(413, "Chunk exceeds 4 MiB")
        data.extend(part)
    upload = require_upload(db, upload_id, user, lock=True)
    db.refresh(upload)
    if offset < upload.received:
        existing = db.get(SourceUploadPart, (upload.id, offset))
        if existing and existing.data == data:
            return upload_state(db, upload)
    if upload.job_id or offset != upload.received or not data or offset + len(data) > upload.size_bytes:
        raise HTTPException(409, {"received": upload.received})
    parts = db.scalar(select(func.count()).select_from(SourceUploadPart).where(SourceUploadPart.upload_id == upload.id))
    if parts >= 512:
        raise HTTPException(413, "Too many chunks; start again with larger parts")
    db.add(SourceUploadPart(upload_id=upload.id, offset=offset, data=bytes(data)))
    upload.received += len(data)
    db.commit()
    return upload_state(db, upload)


@router.post("/{upload_id}/complete")
def complete(upload_id: str, project_name: str | None = Query(default=None, max_length=200),
             db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    upload = require_upload(db, upload_id, user, lock=True)
    if upload.job_id:
        return upload_state(db, upload)
    if upload.received != upload.size_bytes:
        raise HTTPException(409, "Upload is incomplete")
    digest = sha256()
    parts = db.scalars(select(SourceUploadPart.data).where(SourceUploadPart.upload_id == upload.id)
                       .order_by(SourceUploadPart.offset).execution_options(yield_per=1))
    signature = b""
    for part in parts:
        digest.update(part)
        if len(signature) < 8:
            signature += part[:8 - len(signature)]
    expected = (b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00") if upload.source_mode == "rar" else (b"PK\x03\x04", b"PK\x05\x06")
    if not signature.startswith(expected):
        raise HTTPException(415, "Archive content does not match the selected format")
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", upload.filename.rsplit(".", 1)[0]).strip("-") or "uploaded-project"
    owner, branch = {"zip": ("local-zip", "zip-upload"), "rar": ("local-rar", "rar-upload"), "folder": ("local-folder", "folder-upload"),
                     "snippet": ("code-snippet", "code-snippet")}[upload.source_mode]
    repo = Repository(tenant_id=upload.tenant_id, canonical_url=f"{upload.source_mode}://local/{upload.id}",
                      owner=owner, name=name[:200], display_name=project_name.strip() if project_name and project_name.strip() else upload.filename, default_branch=branch,
                      status="queued")
    db.add(repo)
    db.flush()
    snapshot = Snapshot(repository_id=repo.id, commit_sha=digest.hexdigest(), branch=branch, status="building")
    db.add(snapshot)
    db.flush()
    job = AnalysisJob(repository_id=repo.id, tenant_id=upload.tenant_id, snapshot_id=snapshot.id)
    db.add(job)
    db.flush()
    upload.job_id = job.id
    db.commit()
    return upload_state(db, upload)
