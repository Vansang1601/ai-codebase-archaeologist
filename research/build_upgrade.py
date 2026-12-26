"""Build the incremental Kaggle input without packaging Final-633 examples."""
import json, hashlib, re, zipfile, sys, itertools, collections
from pathlib import Path

root = Path(__file__).resolve().parent
base = root/'dataset_final_balanced'
out = root/'Upgrade_Kaggle'
out.mkdir(exist_ok=True)
digest = lambda data: hashlib.sha256(data).hexdigest()
dump = lambda x: json.dumps(x,ensure_ascii=False,sort_keys=True).encode()
src = Path(sys.argv[1] if len(sys.argv)>1 else 'E:/Downloads/archaeologist_final_adapter.zip')
assert digest(src.read_bytes()) == '3d93209d65d9b31385d3083c8038c1a9df2f51c12b295ee7ad0369d39073f295'
files = {}
with zipfile.ZipFile(src) as z:
    identity = json.loads(z.read('identity.json'))
    for name, h in json.loads(z.read('adapter/SHA256.json')).items():
        data=z.read('adapter/'+name)
        assert digest(data)==h
        if name in ['adapter_model.safetensors','adapter_config.json','README.md']:
            files['parent/'+name]=data
assert len(files)==3
files['parent/identity.json']=dump(identity)
old={}
for k,h in identity['splits'].items():
    data=(base/(k+'.jsonl')).read_bytes()
    assert digest(data)==h
    old[k]=list(map(json.loads,data.splitlines()))
source=json.loads((base/'SOURCE_MANIFEST.json').read_bytes())
reserve=(base/'train_reserve.jsonl').read_bytes()
assert digest(reserve)=='09d134e2943e200ed4042c2eabcdcb0a807dbc4b405eddf68b9caf5fc469d845'
pool=list(map(json.loads,reserve.splitlines()))
splits={k:[] for k in old}
def add(task, parts, evidence, **meta):
    assert len(parts) in (2,4)
    history=[dict(role=r,content=v) for r,v in zip(('user','assistant'),parts[:-2])]
    row=dict(task_type=task,instruction=parts[-2],answer=parts[-1],history=history,evidence=evidence,**meta)
    for a in [parts[-1],*parts[1:-2:2]]:
        refs=list(map(int,re.findall(r'\[E(\d+)\]',a)))
        assert refs and 1<=min(refs)<=max(refs)<=len(evidence)
    row['id']=digest(dump(row))[:24]
    splits[split].append(row)

for path in ['upgrade_cases.txt','upgrade_eval.txt']:
    for line in (root/path).read_text('utf8').splitlines():
        if not line: continue
        if line.startswith('@'):
            split,project=line[1:].split()
            context=[]
            continue
        key,*parts=line.split('|')
        if ' ' not in key:
            content='|'.join(parts).replace('\\n','\n')
            context.append(dict(path=key,line_start=1,line_end=len(content.splitlines()),content=content))
        else:
            task,idx=key.split()
            add(task,parts,[context[int(i)-1] for i in idx],repository='fixture/'+project,
                source_mode='synthetic',project_name=project)
split='train'
manifest={}
for line in (root/'upgrade_reserve.txt').read_text('utf8').splitlines():
    key,*parts=line.split('|')
    ids,task=key.split()
    rows=[pool[int(i)] for i in ids.split(',')]
    name=rows[0]['project_name']
    m=manifest[name]=source[name]
    assert m['split']=='train'
    files[m['notice']]=(base/m['notice']).read_bytes()
    assert digest(files[m['notice']])==m['notice_sha256']
    for r in rows:
        assert r['reviewed'] and r['repository']==m['repo'] and r['commit_sha']==m['revision']
        assert r['license']==m['license'] and len(r['evidence'])==1
        e=r['evidence'][0]
        assert len(e['content'].splitlines())==e['line_end']-e['line_start']+1
        for x in old['train']:
            if x['repository']!=m['repo']:continue
            for t in x['evidence']:
                assert e['path']!=t['path'] or e['line_end']<t['line_start'] or e['line_start']>t['line_end'],ids
    add(task,parts,[r['evidence'][0] for r in rows],repository=m['repo'],project_name=name,
        commit_sha=m['revision'],license=m['license'],source_mode='adapted_reserve',source_ids=[r['id'] for r in rows])
files['SOURCE_MANIFEST.json']=dump(manifest)

def norm(s):
    return ' '.join(re.findall(r'\w+',s.casefold()))
def grams(s):
    words=norm(s).split()
    return set(zip(words,words[1:],words[2:])) or {tuple(words)}
def scan(rows):
    return {k:{fn(r) for r in rows} for k,fn in dict(id=lambda r:r['id'],question=lambda r:norm(r['instruction']),
        answer=lambda r:norm(r['answer']),repo=lambda r:r['repository'].lower().removesuffix('.git'),
        pair=lambda r:(norm(r['instruction']),norm(r['answer']))).items()}
def evidence(rows):
    return {norm(e['content']) for r in rows for e in r['evidence']}
def near(a,b):
    aa,bb=map(lambda seq:[grams(x) for x in seq],(a,b))
    return sum(len(x&y)>=.8*len(x|y) for x in aa for y in bb)
summary={}
for k,rs in splits.items():
    sets=scan(rs)
    assert all(len(sets[t])==len(rs) for t in ('id','question','answer','pair')),k
    summary[k]=dict(count=len(rs),tasks=collections.Counter(r['task_type'] for r in rs),
        sources=collections.Counter(r['source_mode'] for r in rs),projects=sorted(sets['repo']))
    files[k+'.jsonl']=b''.join(dump(r)+b'\n' for r in rs)
audit={}
for k,rs in splits.items():
    for j,other in list(splits.items())+[(f'parent_{n}',v) for n,v in old.items()]:
        if j in splits and j>=k:continue
        a,b=scan(rs),scan(other)
        check={key:len(a[key]&b[key]) for key in a}
        check.update(evidence=len(evidence(rs)&evidence(other)),near_evidence=near(evidence(rs),evidence(other)),
                     near_qa=near([' '.join(x) for x in a['pair']],[' '.join(x) for x in b['pair']]))
        audit[k+' vs '+j]=check
        if k=='train' and j=='parent_train':assert check.pop('repo')==4
        assert not any(check.values()),(k,j,check)
        if k=='train' and j=='parent_train':check['repo']=4
for k,rs in splits.items():
    pairs=[grams(r['instruction']+' '+r['answer']) for r in rs]
    assert not any(len(x&y)>=.8*len(x|y) for x,y in itertools.combinations(pairs,2))
files['upgrade_audit.json']=dump(dict(splits=summary,overlap=audit,parent=identity['splits'],
    reserve_sha256=digest(reserve),near_rule='word trigrams, Jaccard >= 0.8; questions and answers combined, plus separate evidence across splits'))
files['README.txt']='''Archie Upgrade | private Kaggle input. Parent Final-633, Qwen2.5-Coder-7B-Instruct (Apache-2.0 base).
Train only on train.jsonl. Four repositories reused from parent train with disjoint line intervals.
Adapted answers are newly authored. LICENSES covers original excerpts. Synthetic snippets are illustrative, not runnable projects.
Same context may serve different intentions within a split. Validation and test are small synthetic regression probes, not a quality benchmark.
Automated checks cannot exclude semantic leakage, pretraining exposure or undetected forks. No independent human sign-off.
Keep private. Original Final-633 rows, old evaluation outputs and user data are excluded.'''.encode()
files['upgrade_sha256.json']=dump({k:digest(v) for k,v in files.items()})
target=out/'Archie_Upgrade.zip'
with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
    for name,data in files.items():z.writestr(name,data)
with zipfile.ZipFile(target) as z:
    assert z.testzip() is None
    for name,h in json.loads(z.read('upgrade_sha256.json')).items():assert digest(z.read(name))==h
print(summary)
print(target,target.stat().st_size)
