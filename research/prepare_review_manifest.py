"""Offline preparation only. All inputs are immutable. Write SHA-256 manifests, never code."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import unicodedata

def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())

def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()

def repo_id(name):
    return re.sub(r"\.git$", "", re.sub(r"^(?:https?://|git@)github\.com[:/]", "",name.strip().lower().rstrip("/")))

def prepare(root, output):
    counts=Counter()
    projects=defaultdict(list)
    seen=set()
    source_seen=set()
    sources=["train","validation","test","train_reserve"]
    for original in sources:
        path=root/(original+".jsonl")
        if not path.exists():
            continue
        with path.open(encoding="utf-8-sig") as handle:
            for lineno,line in enumerate(handle,1):
                counts["read"]+=1
                row=json.loads(line)
                project=repo_id(row.get("repository",""))
                evidence=row.get("evidence") or []
                if not (row.get("reviewed") is True and project and row.get("license") not in (None,"","unknown","NOASSERTION") and
                        row.get("commit_sha") and row.get("answer") and row.get("instruction") and evidence and
                        all(e.get("content") and e.get("path") and 0<e.get("line_start",0)<=e.get("line_end",0) for e in evidence)):
                    counts["pending_review"]+=1
                    continue
                if re.search(r"(?i)(?:-----BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[a-z0-9]{30,}|(?:password|api_key|secret)\s*[:=]\s*['\"][^'\"]{8,})",line.replace('\\"','"')):
                    counts["secret_review"]+=1
                    continue
                key=digest(norm(row["instruction"])+"\n"+norm(row["answer"]))
                hashes={digest(norm(e["content"])) for e in evidence}
                if key in seen or hashes & source_seen:
                    counts["duplicates_or_shared_source"]+=1
                    continue
                seen.add(key)
                source_seen.update(hashes)
                projects[project].append(dict(file=path.name,line=lineno,sha256=digest(line.rstrip("\r\n")),project_id=digest(project)))
    if not projects:
        raise ValueError("No reviewed source rows")
    ordered=sorted(projects,key=digest)
    n=len(ordered)
    # Choose whole projects closest to each target row count, seeded by stable hashes.
    target=len(seen)*0.10
    holdout=max(1,round(n*.1)) if n>=3 else 0
    chosen=[]
    for _ in range(2):
        used=0
        for i in range(holdout):
            pick=min(ordered,key=lambda key:abs(used+len(projects[key])-target))
            chosen.append(pick)
            ordered.remove(pick)
            used+=len(projects[pick])
    ordered=chosen+ordered
    manifest={"version":1,"goal":20000,"counts":dict(counts),"projects":n,"splits":{"train":[],"validation":[],"test":[]}}
    for i,p in enumerate(ordered):
        split="test" if i<holdout else "validation" if i<2*holdout else "train"
        manifest["splits"][split].extend(projects[p])
    groups=[{r["project_id"] for r in rows} for rows in manifest["splits"].values()]
    assert sum(map(len,groups))==len(set().union(*groups))==n
    manifest["remaining"]=max(0,20000-len(seen))
    with output.open("x",encoding="utf8") as f:
        json.dump(manifest,f,ensure_ascii=False,indent=2)
    print(json.dumps({**counts,"projects":n,"remaining":manifest["remaining"],**{k:len(v) for k,v in manifest["splits"].items()}}))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    parser.add_argument("--source",type=Path,default=Path(__file__).resolve().parent/"dataset_final_balanced")
    args=parser.parse_args()
    prepare(args.source,args.output)
