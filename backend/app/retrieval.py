from __future__ import annotations
import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from urllib.parse import quote
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Chunk, Snapshot, Repository, Dependency, CodeFile
from .intelligence import Candidate, rank_candidates, valid_source_slice
from .semantic import unpack, embed_batch, model_name

TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,}")
VECTOR_DIM = 256

# Preserve existing worker hash algorithm for backward compatibility.
def tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text or "")]

def hash_vector(text: str, dim: int = VECTOR_DIM) -> list[float]:
    vec = [0.0] * dim
    for token, count in Counter(tokenize(text)).items():
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = -1.0 if digest[4] & 1 else 1.0
        vec[idx] += sign * (1.0 + math.log1p(count))
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]

def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b): return 0.0
    try:
        result=sum(x*y for x,y in zip(a,b))
        return result if math.isfinite(result) else 0.0
    except (ValueError, TypeError): return 0.0

def lexical_score(query: str, content: str) -> float:
    q = Counter(tokenize(query))
    if not q: return 0.0
    c = Counter(tokenize(content))
    return min(1.0, sum(min(c[t],n) for t,n in q.items())/sum(q.values()) + (0.15 if query.lower().strip() in content.lower() else 0.0))

@dataclass
class ScoredChunk:
    chunk: Chunk
    score: float
    lexical: float
    vector: float


def latest_snapshot(db: Session, repo_id: str) -> Snapshot | None:
    return db.scalar(select(Snapshot).where(Snapshot.repository_id==repo_id,Snapshot.status=='ready').order_by(Snapshot.created_at.desc(),Snapshot.id.desc()).limit(1))


def retrieve(db: Session, repo_id: str, question: str, top_k: int=5, *, snapshot: Snapshot|None=None) -> tuple[Snapshot|None,list[ScoredChunk]]:
    snapshot = snapshot if snapshot is not None else latest_snapshot(db,repo_id)
    if snapshot is None or snapshot.repository_id != repo_id or snapshot.status!='ready': return None,[]
    _junk_suffixes = (".cache.js", ".min.js", ".min.css", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", ".map", ".bundle.js")
    raw_rows=db.scalars(select(Chunk).where(Chunk.snapshot_id==snapshot.id).order_by(Chunk.id).limit(1800)).all()
    rows=[ch for ch in raw_rows if not ch.path.lower().endswith(_junk_suffixes) and len(ch.content or '') <= 12000]
    if not rows:
        rows = raw_rows[:400]
    qvec=hash_vector(question); docs=[]; by_id={}; model=model_name(); parsed=[]
    for ch in rows:
        try: h,sem=unpack(ch.vector_json,model)
        except (ValueError,TypeError):h,sem=[],None
        parsed.append((ch,h,sem))
    qsem=None
    if model and parsed and all(sem is not None for _,_,sem in parsed):
        try:qsem=embed_batch([question],model)[0]
        except Exception:qsem=None  # degrade to the preserved hash baseline, never mix spaces
    for ch,h,sem in parsed:
        v=cosine(qsem,sem) if qsem is not None else cosine(qvec,h)
        docs.append(Candidate(ch.id,ch.path,ch.symbol_name or '',ch.content,v));by_id[ch.id]=ch
    edges=db.execute(select(Dependency.source_path,Dependency.target_path).where(Dependency.snapshot_id==snapshot.id)).all()
    # Oversample to allow malformed or stale source ranges to be discarded.
    ranked=rank_candidates(question,docs,edges,top_k=min(50,max(1,top_k)*4),semantic=qsem is not None)
    ids={by_id[x.id].file_id for x in ranked}
    files={f.id:f for f in db.scalars(select(CodeFile).where(CodeFile.snapshot_id==snapshot.id,CodeFile.id.in_(ids))).all()} if ids else {}
    kept=[]; seen=set()
    for item in ranked:
        ch=by_id[item.id]; f=files.get(ch.file_id); key=(ch.path,ch.line_start,ch.line_end)
        if f is None or f.path!=ch.path or key in seen or not valid_source_slice(f.content,ch.line_start,ch.line_end,ch.content): continue
        seen.add(key); kept.append(ScoredChunk(ch,item.score,item.lexical,item.vector))
        if len(kept)>=top_k: break
    return snapshot,kept


def evidence_url(repo: Repository, sha: str, path: str, line_start: int, line_end: int) -> str:
    # ZIP snapshots have no GitHub revision. The local reader still opens them.
    if not repo.canonical_url.lower().startswith('https://github.com/') or not re.fullmatch(r'[0-9a-fA-F]{40,64}',sha): return ''
    base=f'https://github.com/{quote(repo.owner,safe="")}/{quote(repo.name,safe="")}/blob/{sha}/{quote(path,safe="/")}'
    return base+(f'#L{line_start}-L{line_end}' if line_end>line_start else f'#L{line_start}')
