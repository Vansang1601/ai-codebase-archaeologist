"""Upload and access policy helpers. The public default tenant is read-only for destructive actions."""
from __future__ import annotations
import hmac
import os
import re
import stat
from contextvars import ContextVar
from pathlib import PurePosixPath
from fastapi import HTTPException
from .auth import require_repo_access, require_job_access, get_user_tenant_id

from .access_policy import PUBLIC_TENANTS, guest_repo_allowed, owned
MAX_ZIP_BYTES=100*1024*1024
MAX_EXPANDED_BYTES=250*1024*1024
MAX_ARCHIVE_ENTRIES=25000

CURRENT_SHARE_TOKEN: ContextVar[str] = ContextVar("current_share_token", default="")


def has_valid_share_token(repo) -> bool:
    tok = CURRENT_SHARE_TOKEN.get("")
    repo_tok = getattr(repo, "share_token", None) or ""
    return bool(tok and repo_tok and hmac.compare_digest(repo_tok, tok))


def repo_access(repo,user):
    if has_valid_share_token(repo):
        return
    if user is None:
        if not guest_repo_allowed(repo.tenant_id,repo.canonical_url):
            raise HTTPException(401,'Sign in to access this repository')
    else:
        if repo.canonical_url.startswith("zip://") and repo.tenant_id in PUBLIC_TENANTS:
            raise HTTPException(403,"Legacy unowned ZIP must be re-uploaded after sign-in")
        require_repo_access(repo,user)


def job_access(job,user):
    if user is None:
        if job.tenant_id not in PUBLIC_TENANTS: raise HTTPException(401,'Sign in to access this job')
    else: require_job_access(job,user)


def require_owned_repo(repo,user):
    if user is None: raise HTTPException(401,'Sign in to manage repositories')
    if not owned(repo.tenant_id,get_user_tenant_id(user)):
        raise HTTPException(403,'Only the owning workspace can modify this repository')


def require_owned_job(job,user):
    if user is None: raise HTTPException(401,'Sign in to cancel jobs')
    if not owned(job.tenant_id,get_user_tenant_id(user)):
        raise HTTPException(403,'Only the owning workspace can cancel this job')


def allowed_llm_config(user,base_url):
    admins={x.strip() for x in os.getenv('LLM_CONFIG_ADMIN_IDS','').split(',') if x.strip()}
    urls={x.strip().rstrip('/') for x in os.getenv('LLM_CONFIG_ALLOWED_BASE_URLS','').split(',') if x.strip()}
    if str(user.id) not in admins: raise HTTPException(403,'LLM configuration is restricted to the server operator')
    if base_url.rstrip('/') not in urls: raise HTTPException(400,'LLM endpoint is not on the operator allowlist')


async def read_upload(request):
    data=bytearray()
    async for part in request.stream():
        if len(data)+len(part)>MAX_ZIP_BYTES: raise HTTPException(413,'ZIP upload exceeds 100 MiB')
        data.extend(part)
    return bytes(data)


def safe_zip_path(info):
    name=info.filename.replace('\\','/')
    parts=name.split('/')
    if (not name or name.startswith('/') or re.match(r'^[A-Za-z]:',name) or '\x00' in name or '..' in parts or len(name)>1000 or stat.S_ISLNK(info.external_attr >> 16)):
        raise HTTPException(400,'Archive contains an unsafe path or symlink')
    parts=[p for p in parts if p not in ('','.')] 
    if not parts: return ''
    lower=[p.casefold() for p in parts]
    safe_env_templates={'.env.example','.env.sample','.env.template'}
    if any((p=='.env' or (p.startswith('.env.') and p not in safe_env_templates)) or p in {'__macosx','.git','.ssh','.aws','credentials.json','secrets.json','id_rsa','id_ed25519'} for p in lower) or lower[-1].endswith(('.key','.pem','.p12','.pfx')):
        return ''
    return '/'.join(parts)


def check_archive(zf):
    infos=zf.infolist()
    if len(infos)>MAX_ARCHIVE_ENTRIES or sum(i.file_size for i in infos)>MAX_EXPANDED_BYTES:
        raise HTTPException(413,'Expanded ZIP exceeds 250 MiB or 25,000 entries')
    seen=set()
    for info in infos:
        path=safe_zip_path(info)
        if info.is_dir() or not path: continue
        if path in seen: raise HTTPException(400,'Duplicate archive path')
        seen.add(path)
        if info.flag_bits & 1: raise HTTPException(400,'Encrypted ZIP entries are not supported')
