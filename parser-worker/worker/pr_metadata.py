from __future__ import annotations
import json,urllib.request
from datetime import datetime
from urllib.parse import quote
from sqlalchemy import select
from .models import PullRequest

def collect_prs(db,repo,limit=30):
    """Bounded public GitHub metadata only; no token forwarded to third-party origins."""
    owner,name=quote(repo.owner,safe=''),quote(repo.name,safe='')
    url=f'https://api.github.com/repos/{owner}/{name}/pulls?state=all&sort=updated&direction=desc&per_page={min(100,limit)}'
    req=urllib.request.Request(url,headers={'Accept':'application/vnd.github+json','User-Agent':'AI-Codebase-Archaeologist'})
    with urllib.request.urlopen(req,timeout=12) as response:
        raw=response.read(4*1024*1024+1)
    if len(raw)>4*1024*1024:raise ValueError('PR payload too large')
    rows=json.loads(raw)
    if not isinstance(rows,list):raise ValueError('PR metadata unavailable')
    existing={r.number:r for r in db.scalars(select(PullRequest).where(PullRequest.repository_id==repo.id))}
    def date(value):return datetime.fromisoformat(value.replace('Z','+00:00')) if value else None
    for r in rows[:limit]:
        num=int(r['number']);pr=existing.get(num)
        if pr is None:pr=PullRequest(repository_id=repo.id,number=num);db.add(pr)
        pr.title=str(r.get('title',''))[:500];pr.state='merged' if r.get('merged_at') else str(r.get('state','open'))[:32];pr.author_name=str((r.get('user') or {}).get('login',''))[:300];pr.head_sha=(r.get('head') or {}).get('sha');pr.base_branch=(r.get('base') or {}).get('ref');pr.created_at_gh=date(r.get('created_at'));pr.closed_at=date(r.get('closed_at'));pr.merged_at=date(r.get('merged_at'))
    db.flush();return len(rows[:limit])
