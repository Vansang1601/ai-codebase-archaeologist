"""Clone exactly two public GitHub repositories, generate review candidates, split approved examples.
Never run source code from clones. Rights and ground truth require human review.
"""
from __future__ import annotations
import argparse,ast,hashlib,json,os,random,re,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from app.research_data import eligible, describe, evidence, make_candidate, make_adversarial_candidates, compute_dataset_stats
from prepare_dataset import validate

def read_rows(p):return [json.loads(l) for l in p.read_text(encoding='utf-8-sig').splitlines() if l.strip()]
def write_rows(p,rows):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
def git(*args,cwd=None):
    return subprocess.run(['git','-c','core.hooksPath='+os.devnull,'-c','protocol.file.allow=never','-c','protocol.ext.allow=never',*args],cwd=cwd,check=True,capture_output=True,text=True,encoding='utf-8',timeout=300,env={**os.environ,'GIT_TERMINAL_PROMPT':'0','GIT_LFS_SKIP_SMUDGE':'1'}).stdout.strip()
def clone(config,dest):
    data=json.loads(config.read_text(encoding='utf-8')); assert len(data)==2,'Exactly two repos required'
    manifest=[]; urls=set(); names=set()
    for item in data:
        name=item['name'];url=item['url'];ref=item['ref'];license_id=item['license'];canonical=url.lower().removesuffix('.git')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',name) or not re.fullmatch(r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?',url) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,150}',ref) or '..' in ref or canonical in urls or name.lower() in names:raise ValueError('Invalid or duplicate source')
        urls.add(canonical);names.add(name.lower());p=dest/name
        if p.exists():raise FileExistsError(f'{p} already exists; use a new work directory')
        dest.mkdir(parents=True,exist_ok=True);git('clone','--no-checkout','--depth','1','--',url,str(p));git('fetch','--depth','1','origin',ref,cwd=p);git('checkout','--detach','FETCH_HEAD',cwd=p);sha=git('rev-parse','HEAD',cwd=p)
        manifest.append({'name':name,'url':url,'commit_sha':sha,'license':license_id,'path':name})
    (dest/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8');return manifest

def generate(manifest,root,max_per_repo=100,include_adversarial=True):
    out=[]
    for repo in manifest:
        base=root/repo['path']; sha=git('rev-parse','HEAD',cwd=base)
        if sha!=repo['commit_sha'] or git('status','--porcelain',cwd=base):raise ValueError(f'Unclean or mismatched snapshot: {repo["name"]}')
        paths=git('ls-files','-z',cwd=base).split('\x00'); docs=[]; code=[]
        def read(p):
            f=base/p
            if not f.is_file() or f.is_symlink() or not f.resolve().is_relative_to(base.resolve()) or f.stat().st_size>250000:return ''
            try:return f.read_text(encoding='utf-8')
            except UnicodeError:return ''
        for p in paths:
            if not p or not (describe(p) or p.endswith('.py')):continue
            text=read(p)
            if not text.strip() or not eligible(p,text):continue
            if describe(p):docs.append((p,text));continue
            try:tree=ast.parse(text)
            except SyntaxError:continue
            for n in ast.walk(tree):
                if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) or not getattr(n,'end_lineno',None) or n.end_lineno-n.lineno>70:continue
                a=min([n.lineno]+[x.lineno for x in n.decorator_list]); code.append((p,n.name,evidence(p,text,a,n.end_lineno)))
        if not docs:raise ValueError(f'No descriptions: {repo["name"]}')
        docs.sort(key=lambda x:(not Path(x[0]).name.lower().startswith('readme'),len(Path(x[0]).parts),x[0]))
        # Select document windows by symbol mention, otherwise README as general context.
        dparts=[evidence(p,t,i,min(i+23,len(t.splitlines()))) for p,t in docs[:50] for i in range(1,min(240,len(t.splitlines()))+1,24)]
        rng=random.Random(42);rng.shuffle(code);seen=set();n=0
        adv_samples=[]
        for p,name,ev in code:
            if len(ev['content'])>10000 or (p,ev['line_start'],ev['line_end']) in seen:continue
            seen.add((p,ev['line_start'],ev['line_end']));doc=next((d for d in dparts if re.search(r'\b'+re.escape(name)+r'\b',d['content'])),dparts[0])
            out.append(make_candidate(repo['url'],sha,repo['name'],ev,doc,name,repo['license']));n+=1
            if include_adversarial and len(adv_samples)<3:
                adv_samples.append((ev,doc,name))
            if n>=max_per_repo:break
        if include_adversarial and adv_samples:
            ev,doc,name=adv_samples[0]
            for adv in make_adversarial_candidates(repo['url'],sha,repo['name'],ev,doc,name,repo['license']):
                out.append(adv)
        print(repo['name'],n,'UNREVIEWED candidates (+adversarial)' if include_adversarial else 'UNREVIEWED candidates')
    return out

def _norm_code_key(text: str) -> str:
    norm = re.sub(r"\s+", " ", (text or "").strip())
    return hashlib.sha256(norm.encode("utf-8", errors="replace")).hexdigest()

def split_two(rows,seed=42):
    """Group by repo + source file, dedup exact and whitespace-normalized near-duplicates; shared README is permitted and disclosed."""
    groups={};seen=set();seen_norm=set();splits={k:[] for k in ('train','validation','test')}
    for r in rows:
        validate(r);src,doc=r['evidence'];
        if r['input']['source_code']!=src or r['input']['description']!=doc or not eligible(src['path'],src['content']) or not eligible(doc['path'],doc['content']):raise ValueError('Invalid paired inputs')
        key=hashlib.sha256(src['content'].encode()).hexdigest()
        nkey=_norm_code_key(src['content'])
        if key in seen or nkey in seen_norm:continue
        seen.add(key);seen_norm.add(nkey);groups.setdefault(r['repository'].lower().removesuffix('.git'),{}).setdefault(src['path'],[]).append(r)
    if len(groups)!=2:raise ValueError('Exactly two reviewed repository datasets required')
    for repo,files in groups.items():
        paths=sorted(files);random.Random(seed).shuffle(paths)
        if len(paths)<3:raise ValueError(f'Need at least 3 reviewed source files for {repo}')
        n=max(1,round(len(paths)*.15))
        for i,path in enumerate(paths):splits['test' if i<n else 'validation' if i<2*n else 'train'].extend(files[path])
    return splits

def verify_against_clones(rows,root):
    manifest=json.loads((root/'manifest.json').read_text());by={r['url'].lower().removesuffix('.git'):r for r in manifest}
    for r in rows:
        repo=by[r['repository'].lower().removesuffix('.git')];base=(root/repo['path']).resolve()
        if git('rev-parse','HEAD',cwd=base)!=r['commit_sha'] or git('status','--porcelain',cwd=base):raise ValueError('Snapshot mismatch or dirty clone')
        for ev in r['evidence']:
            f=(base/ev['path']).resolve()
            if not f.is_relative_to(base) or not f.is_file():raise ValueError('Invalid evidence path')
            if evidence(ev['path'],f.read_text(encoding='utf-8'),ev['line_start'],ev['line_end'])!=ev:raise ValueError('Evidence mismatch')

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True);c=sub.add_parser('collect');c.add_argument('--config',type=Path,default=Path(__file__).with_name('repositories.json'));c.add_argument('--work',type=Path,required=True);c.add_argument('--out',type=Path,required=True);c.add_argument('--limit',type=int,default=100);s=sub.add_parser('split');s.add_argument('--input',type=Path,required=True);s.add_argument('--out',type=Path,required=True);s.add_argument('--work',type=Path,help='Optional exact clone verification');a=p.parse_args()
    if a.cmd=='collect':
        if not 1<=a.limit<=1000:raise ValueError('limit 1..1000')
        write_rows(a.out,generate(clone(a.config,a.work),a.work,a.limit));print('Review candidates before training:',a.out)
    else:
        rows=read_rows(a.input)
        if a.work:verify_against_clones(rows,a.work)
        splits=split_two(rows)
        for k,v in splits.items():write_rows(a.out/(k+'.jsonl'),v);print(k,len(v))
        stats={'splits':{k:compute_dataset_stats(v) for k,v in splits.items()},'total':compute_dataset_stats(sum(splits.values(),[]))}
        (a.out/'dataset_stats.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':main()
