"""Materialize only supported source from an uploaded, tenant-owned archive."""
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import unicodedata
from zipfile import BadZipFile, ZipFile

from sqlalchemy import text

from .config import get_settings
from .scanner import EXCLUDED_DIRS, SECRET_NAMES, SECRET_SUFFIXES, SPECIAL_TEXT_NAMES, TEXT_SUFFIXES

MAX_RAW_ENTRIES = 250_000
MAX_ENTRIES = 25_000
MAX_RAW_EXPANDED = 4 * 1024 * 1024 * 1024
MAX_EXPANDED = 500 * 1024 * 1024


def extract_archive(archive, workdir: Path, *, kind: str = "ZIP", wrapper: str | None = None) -> int:
    infos = archive.infolist()
    if len(infos) > MAX_RAW_ENTRIES or sum(info.file_size for info in infos) > MAX_RAW_EXPANDED:
        raise ValueError(f"{kind} expansion limit exceeded")
    selected = {}
    selected_bytes = 0
    seen = set()
    roots = set()
    excluded_all = EXCLUDED_DIRS | {"__macosx", ".ssh", ".aws", "obj", "bin", "packages", "pods", "deriveddata", "uploads"}
    for info in infos:
        name = info.filename.replace("\\", "/")
        path = PurePosixPath(name)
        is_zip = isinstance(archive, ZipFile)
        encrypted = bool(info.flag_bits & 1) if is_zip else info.needs_password()
        is_link = stat.S_ISLNK(info.external_attr >> 16) if is_zip else (info.is_symlink() or bool(info.file_redir))
        if encrypted:
            raise ValueError(f"Encrypted {kind} entries are not supported")
        if not path.parts or path.is_absolute() or ".." in path.parts or re.match(r"^[A-Za-z]:", name) or is_link:
            raise ValueError(f"Unsafe {kind} entry")
        if info.is_dir():
            if path.parts and path.parts[0].casefold() != "__macosx":
                roots.add(path.parts[0])
            continue
        # Skip heavy dependency / build / binary / media folders before strict source checks & size budgets
        if any(part.casefold() in excluded_all for part in path.parts[:-1]):
            continue
        lower = path.name.casefold()
        if (lower in SECRET_NAMES or path.suffix.lower() in SECRET_SUFFIXES
                or (lower.startswith(".env.") and lower not in {".env.example", ".env.sample", ".env.template"})
                or (path.suffix.lower() not in TEXT_SUFFIXES and path.name not in SPECIAL_TEXT_NAMES)
                or info.file_size > get_settings().max_file_bytes):
            continue
        if (len(name) > 1000 or len(path.parts) > 64
                or any(part.endswith((".", " ")) or ":" in part or any(ord(char) < 32 for char in part)
                       or re.fullmatch(r"(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", part.split(".")[0], re.I)
                       for part in path.parts)):
            raise ValueError(f"Unsafe {kind} entry")
        key = unicodedata.normalize("NFC", path.as_posix()).casefold()
        if key in seen:
            raise ValueError(f"Duplicate {kind} entry")
        seen.add(key)
        roots.add(path.parts[0])
        selected_bytes += info.file_size
        if len(selected) >= MAX_ENTRIES or selected_bytes > MAX_EXPANDED:
            raise ValueError(f"{kind} expansion limit exceeded")
        selected[path] = info
    strip = len(roots) == 1 and all(len(path.parts) > 1 for path in selected) and (
        wrapper is None or next(iter(roots)).casefold() == wrapper.casefold()
    )
    workdir.mkdir(parents=True)
    for path, info in selected.items():
        destination = workdir.joinpath(*(path.parts[1:] if strip else path.parts))
        destination.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(info) as source, destination.open("xb") as target:
            remaining = info.file_size
            while chunk := source.read(min(128 * 1024, remaining + 1)):
                remaining -= len(chunk)
                if remaining < 0:
                    raise ValueError(f"{kind} entry exceeded its declared size")
                target.write(chunk)
            if remaining:
                raise ValueError(f"{kind} entry ended before its declared size")
    return len(selected)


def restore_archive(db, repo, workdir: Path):
    upload_id = repo.canonical_url.rsplit("/", 1)[-1]
    upload = db.execute(text("""
        SELECT u.id, u.received, u.filename, u.source_mode, s.commit_sha
        FROM source_uploads u JOIN analysis_jobs j ON j.id = u.job_id
        JOIN snapshots s ON s.repository_id = j.repository_id
        WHERE u.id = :upload_id AND j.repository_id = :repository_id AND u.tenant_id = :tenant_id
        ORDER BY s.created_at DESC LIMIT 1
    """), {"upload_id": upload_id, "repository_id": repo.id, "tenant_id": repo.tenant_id}).one_or_none()
    if not upload:
        raise ValueError("Source archive is unavailable for this repository")
    workdir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile(dir=workdir.parent) as raw:
        cursor = db.execute(text('SELECT data FROM source_upload_parts WHERE upload_id = :id ORDER BY "offset"')
                            .execution_options(yield_per=1), {"id": upload.id})
        for part in cursor:
            raw.write(part.data)
        if raw.tell() != upload.received:
            raise ValueError("Source archive is incomplete")
        raw.seek(0)
        wrapper = Path(upload.filename).stem
        if upload.source_mode == "rar":
            extract_rar(raw, workdir, wrapper=wrapper)
        else:
            try:
                with ZipFile(raw) as archive:
                    if not extract_archive(archive, workdir, wrapper=wrapper):
                        raise ValueError("No readable source files found in ZIP")
            except (BadZipFile, NotImplementedError) as exc:
                raise ValueError("Invalid ZIP or unsupported compression") from exc
    return upload.commit_sha, repo.default_branch


def extract_rar(raw, workdir: Path, *, wrapper: str | None = None) -> None:
    try:
        import rarfile
    except ImportError as exc:
        raise ValueError("RAR extraction support is not installed") from exc

    try:
        with rarfile.RarFile(raw, errors="strict") as archive:
            if archive.needs_password():
                raise ValueError("Encrypted RAR archives are not supported")
            if len(archive.volumelist()) > 1:
                raise ValueError("Multi-volume RAR archives are not supported")
            if not extract_archive(archive, workdir, kind="RAR", wrapper=wrapper):
                raise ValueError("No readable source files found in RAR")
    except rarfile.NeedFirstVolume as exc:
        raise ValueError("Multi-volume RAR archives are not supported") from exc
    except rarfile.RarCannotExec as exc:
        raise ValueError("Compressed RAR requires UnRAR or unar on the worker") from exc
    except rarfile.Error as exc:
        raise ValueError("Invalid RAR or unsupported compression") from exc
