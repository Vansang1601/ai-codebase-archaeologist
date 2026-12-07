"""Offline retrieval benchmark; expects labeled JSONL questions and candidate chunks."""
import argparse,json,sys,statistics,time
from pathlib import Path
try:
    from app.intelligence import Candidate,rank_candidates,retrieval_metrics
except ImportError:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'patch/backend'))
    from app.intelligence import Candidate,rank_candidates,retrieval_metrics

def main():
    p=argparse.ArgumentParser();p.add_argument('data',type=Path);p.add_argument('--k',type=int,default=5);p.add_argument('--out',type=Path,default=Path('retrieval-results.json'));a=p.parse_args()
    cases=[json.loads(x) for x in a.data.read_text(encoding='utf-8').splitlines() if x.strip()]
    if not cases:raise ValueError('No benchmark cases')
    results={}
    for name,mode,graph in [('hash-vector','vector',False),('lexical','lexical',False),('hybrid','hybrid',False),('hybrid-graph','hybrid',True)]:
        rows=[]
        for c in cases:
            docs=[Candidate(**x) for x in c['candidates']];start=time.perf_counter();hits=rank_candidates(c['question'],docs,c.get('edges',[]),top_k=a.k,mode=mode,graph=graph);elapsed=(time.perf_counter()-start)*1000;rows.append({**retrieval_metrics([h.id for h in hits],set(c['expected_ids']),a.k),'latency_ms':elapsed})
        results[name]={k:statistics.mean(r[k] for r in rows) for k in rows[0]}
    a.out.write_text(json.dumps({'cases':len(cases),'k':a.k,'results':results},indent=2));print(json.dumps(results,indent=2))
if __name__=='__main__':main()
