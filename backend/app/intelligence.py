"""Deterministic retrieval, source validation and research metrics. No external calls."""
from __future__ import annotations
import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterable

_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_STOP = set('a an the is are what how does do of to in for and or this that it which where why la gi cua nay cach nao o va cho co du an kho ma hay toi ban'.split())

def terms(text: str) -> list[str]:
    text = _CAMEL.sub(' ', text or '')
    text = ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c)).replace('đ','d')
    return [t for t in _WORD.findall(text) if len(t)>1 and t not in _STOP]

@dataclass(frozen=True)
class Candidate:
    id: str
    path: str
    symbol: str
    content: str
    vector: float = 0.0

@dataclass(frozen=True)
class Ranked:
    id: str
    score: float
    lexical: float
    vector: float
    graph: float


def detect_query_intent(question: str) -> str:
    """Classify repository question intent for adaptive ArchaeoRAG retrieval."""
    q = ' '.join(terms(question))
    if any(k in q for k in ('commit', 'author', 'history', 'blame', 'pull', 'pr', 'lich su', 'ai sua', 'khi nao', 'thay doi')):
        return 'history'
    if any(k in q for k in ('impact', 'affect', 'break', 'caller', 'depend', 'tac dong', 'anh huong', 'phu thuoc')):
        return 'impact'
    if any(k in q for k in ('route', 'endpoint', 'api', 'feature', 'journey', 'handler', 'chuc nang', 'luong')):
        return 'feature'
    return 'technical'


def rank_candidates(question: str, candidates: Iterable[Candidate], edges: Iterable[tuple[str,str]]=(), *, top_k: int=6, graph: bool=True, mode: str='hybrid', semantic: bool=False) -> list[Ranked]:
    """BM25 + RRF with bounded file-neighbour expansion and intent-aware reranking; score is a heuristic, not probability.
    The stored vectors in the current repository are lexical hashes, not neural embeddings.
    """
    docs = list(candidates)
    q = set(terms(question))
    if not docs or not q or top_k < 1: return []
    if mode not in {'vector','lexical','hybrid'}: raise ValueError('Invalid retrieval mode')
    q_intent = detect_query_intent(question)
    counts = {d.id: Counter(terms(d.path+' '+d.symbol+' '+d.content)) for d in docs}
    df=Counter(t for c in counts.values() for t in c if t in q)
    avg=max(1.0,sum(sum(c.values()) for c in counts.values())/len(docs))
    lexical={}; coverage={}; vectors={}
    for d in docs:
        c=counts[d.id]; length=sum(c.values());
        lexical[d.id]=sum(math.log1p((len(docs)-df[t]+.5)/(df[t]+.5))*(c[t]*2.2)/(c[t]+1.2*(.25+.75*length/avg)) for t in q if c[t])
        coverage[d.id]=sum(t in c for t in q)/len(q)
        vectors[d.id]=max(0.0,min(1.0,d.vector)) if math.isfinite(d.vector) else 0.0
    def ranks(values):
        return {key:i+1 for i,(key,_) in enumerate(sorted(((k,v) for k,v in values.items() if v>0),key=lambda p:(-p[1],p[0])))}
    lr,vr=ranks(lexical),ranks(vectors)
    # Weighted reciprocal rank fusion; lexical match required in hash-vector hybrid mode.
    fusion={d.id: (0.65/(60+lr[d.id]) if d.id in lr else 0)+(0.35/(60+vr[d.id]) if d.id in vr else 0) for d in docs}
    seeds=sorted((d for d in docs if coverage[d.id]>0),key=lambda d:(-fusion[d.id],d.id))[:min(6,top_k)]
    seed_paths={d.path for d in seeds}; adj=defaultdict(set)
    if graph and mode=='hybrid':
        for a,b in edges:
            if a!=b: adj[a].add(b);adj[b].add(a)
    related={n for p in seed_paths for n in sorted(adj[p])[:24]}-seed_paths
    results=[]
    for d in docs:
        l=coverage[d.id]; v=vectors[d.id]; g=1.0 if d.path in related else 0.0
        # Adaptive intent-aware rerank boost (bounded <= 0.08 so lexical/semantic evidence stays primary)
        rerank_boost = 0.0
        if mode == 'hybrid' and (l > 0 or (semantic and v >= .65)):
            sym_terms = set(terms(d.symbol))
            if sym_terms & q:
                rerank_boost += 0.05
            if q_intent == 'feature' and ('route' in d.content.lower() or '@app.' in d.content or '@router.' in d.content):
                rerank_boost += 0.03
            elif q_intent == 'technical' and d.path.lower().startswith(('readme', 'docs/')):
                rerank_boost += 0.02
        if mode=='vector':
            if v>0: results.append(Ranked(d.id,v,l,v,0.0))
        elif mode=='lexical':
            if l>0: results.append(Ranked(d.id,l,l,v,0.0))
        elif l>0 or (semantic and v>=.65):
            score=(.35*l+.45*v+.15*(fusion[d.id]*61)+.05*g) if semantic else (.60*l+.20*v+.15*(fusion[d.id]*61)+.05*g)
            results.append(Ranked(d.id,min(1.0,score+rerank_boost),l,v,g))
    return sorted(results,key=lambda x:(-x.score,x.id))[:min(top_k,50)]


def valid_source_slice(content: str, start: int, end: int, snippet: str) -> bool:
    lines=content.splitlines()
    return 1<=start<=end<=len(lines) and '\n'.join(lines[start-1:end])== '\n'.join(snippet.splitlines())


def citation_ids_valid(answer: str, count: int) -> bool:
    """Structural check only. Does not prove factual entailment."""
    matches=re.findall(r'\[E(\d+)\]',answer or '')
    return bool(matches) and all(1<=int(i)<=count for i in matches)


def retrieval_metrics(retrieved: list[str], expected: set[str], k: int) -> dict[str,float]:
    if k<1: raise ValueError('k must be positive')
    items=retrieved[:k]; hits=len(set(items)&expected)
    return {'precision_at_k':hits/k,'recall_at_k':hits/len(expected) if expected else 0.0,
            'mrr':next((1/(i+1) for i,x in enumerate(items) if x in expected),0.0)}


_CLAIM_BACKTICK_RE = re.compile(r"`([A-Za-z0-9_./:\-{}]{3,80})`")
_CLAIM_ROUTE_RE = re.compile(r"(?<![A-Za-z0-9])(\/api\/[A-Za-z0-9_./\-{}]+)")
_CLAIM_SNAKE_RE = re.compile(r"\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\b")


def verify_claim_grounding(answer: str, evidence_blocks: list[dict]) -> dict:
    """Post-generation verifier: check whether code identifiers/paths/routes in each [E#] claim
    actually appear in the cited evidence snippet(s), catching hallucinated citations."""
    text = (answer or "").strip()
    if not text or not evidence_blocks:
        return {"score": 0, "verified_claims": 0, "total_claims": 0, "claims": []}

    raw_segments = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    claims: list[dict] = []
    verified_count = 0

    for seg in raw_segments:
        cited_nums = [int(n) for n in re.findall(r"\[E(\d+)\]", seg)]
        if not cited_nums:
            continue

        valid_ids = [n for n in cited_nums if 1 <= n <= len(evidence_blocks)]
        if len(valid_ids) != len(cited_nums):
            claims.append({
                "text": seg[:220],
                "citations": cited_nums,
                "status": "unverified",
                "missing": ["out_of_range_citation"],
            })
            continue

        combined_ev = "\n".join(
            f"{evidence_blocks[i - 1].get('path', '')}\n{evidence_blocks[i - 1].get('content', '')}"
            for i in valid_ids
        )
        combined_lower = combined_ev.lower()

        claimed_tokens: list[str] = []
        for tok in _CLAIM_BACKTICK_RE.findall(seg):
            clean = tok.strip().strip(":")
            if clean and not re.fullmatch(r"\[?E\d+\]?", clean):
                claimed_tokens.append(clean.split(":", 1)[0])
        for rt in _CLAIM_ROUTE_RE.findall(seg):
            if rt not in claimed_tokens:
                claimed_tokens.append(rt)
        for sn in _CLAIM_SNAKE_RE.findall(seg):
            if len(sn) >= 5 and sn not in claimed_tokens:
                claimed_tokens.append(sn)

        if not claimed_tokens:
            verified_count += 1
            claims.append({
                "text": seg[:220],
                "citations": valid_ids,
                "status": "verified",
                "missing": [],
            })
            continue

        matched = [t for t in claimed_tokens if t.lower() in combined_lower or t.split("/")[-1].lower() in combined_lower]
        missing = [t for t in claimed_tokens if t not in matched]
        is_ok = len(matched) > 0 and (len(matched) >= len(claimed_tokens) * 0.5)
        if is_ok:
            verified_count += 1
        claims.append({
            "text": seg[:220],
            "citations": valid_ids,
            "status": "verified" if is_ok else "unverified",
            "missing": missing[:4],
        })

    total = len(claims)
    score = round((verified_count / total) * 100) if total > 0 else (100 if citation_ids_valid(text, len(evidence_blocks)) else 0)
    return {
        "score": score,
        "verified_claims": verified_count,
        "total_claims": total,
        "claims": claims[:20],
    }
