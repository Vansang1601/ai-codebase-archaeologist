"""Validate manually reviewed JSONL; split strictly by repository, not by question."""
from __future__ import annotations
import argparse,hashlib,json,random,re
from pathlib import Path
from itertools import combinations


def read_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def validate(row):
    for k in ('repository','commit_sha','instruction','answer','evidence','license','reviewed'):
        if k not in row:raise ValueError('Missing '+k)
    if not row['repository'] or not row['license'] or row['reviewed'] is not True:raise ValueError('License and human review required')
    if not re.fullmatch('[0-9a-fA-F]{40,64}',row['commit_sha']):raise ValueError('Invalid commit/snapshot SHA')
    if not isinstance(row['evidence'],list) or not row['evidence']:raise ValueError('Evidence required')
    for e in row['evidence']:
        if not 1<=e['line_start']<=e['line_end'] or len(e['content'].splitlines())!=e['line_end']-e['line_start']+1:raise ValueError('Invalid evidence range')
        if e['path'].startswith('/') or '..' in e['path'].split('/'):raise ValueError('Invalid path')
    ids=[int(i) for i in re.findall(r'\[E(\d+)\]',row['answer'])]
    if not ids or any(i<1 or i>len(row['evidence']) for i in ids):raise ValueError('Invalid answer citations')
    # Structural only: reviewer must check actual snapshot, rights and redaction independently.
    return row


def validate_partition(splits, *, strict=False):
    """Validate all examples and compare every evidence block across partitions."""
    identities = {}
    seen_ids = set()
    for name, rows in splits.items():
        if not rows:
            raise ValueError(f"Empty split: {name}")
        files, snippets, repositories, groups = set(), set(), set(), set()
        for row in rows:
            validate(row)
            repo = row["repository"].strip().lower().rstrip("/").removesuffix(".git")
            if strict:
                if not row.get("id") or row["id"] in seen_ids:
                    raise ValueError("Missing or duplicate example ID")
                seen_ids.add(row["id"])
                groups.add((row.get("source_family") or repo).strip().casefold().rstrip("/").removesuffix(".git"))
            repositories.add(repo)
            for evidence in row["evidence"] if strict else row["evidence"][:1]:
                files.add((repo, evidence["path"].replace("\\", "/").casefold()))
                snippets.add(" ".join(evidence["content"].casefold().split()))
        identities[name] = (files, snippets, repositories, groups)
    for (left, a), (right, b) in combinations(identities.items(), 2):
        if a[0] & b[0]:
            raise ValueError(f"Source-file leakage across {left} and {right}")
        if strict and any(a[i] & b[i] for i in (1, 2, 3)):
            raise ValueError(f"Evidence, repository or source-family leakage across {left} and {right}")


def split(rows,seed=42):
    repos=sorted({r['repository'].strip().lower().removesuffix('.git').rstrip('/') for r in rows});random.Random(seed).shuffle(repos)
    if len(repos)<3:raise ValueError('Need at least three distinct repositories to make disjoint splits')
    n=len(repos); test=max(1,round(n*.15));val=max(1,round(n*.15)); mapping={r:('test' if i<test else 'validation' if i<test+val else 'train') for i,r in enumerate(repos)}
    groups={'train':[],'validation':[],'test':[]};seen=set()
    for r in rows:
        validate(r);repo=r['repository'].strip().lower().removesuffix('.git').rstrip('/')
        # Remove exact duplicate instruction/evidence/answer across repositories as well.
        key=hashlib.sha256(json.dumps([r['instruction'],r['answer'],[e['content'] for e in r['evidence']]],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        if key in seen:continue
        seen.add(key);groups[mapping[repo]].append(r)
    if any(not v for v in groups.values()):raise ValueError('Empty split after deduplication')
    return groups


def main():
    p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('output',type=Path);p.add_argument('--seed',type=int,default=42);a=p.parse_args();rows=[json.loads(x) for x in a.input.read_text(encoding='utf-8').splitlines() if x.strip()];groups=split(rows,a.seed);a.output.mkdir(parents=True,exist_ok=True)
    for key,group in groups.items():(a.output/(key+'.jsonl')).write_text('\n'.join(json.dumps(r,ensure_ascii=False) for r in group)+'\n',encoding='utf-8')
    print({k:len(v) for k,v in groups.items()})
if __name__=='__main__':main()
