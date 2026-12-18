// A feature counts only when every referenced source file is present.
export function planReading(paths, groups, budget, pinned = -1) {
  const all=[...new Set(paths)].sort(), allowed=new Set(all);
  const units=groups.map(g=>[...new Set(g)].sort());
  const required=units[pinned]||[], k=Math.max(0,Math.min(Math.trunc(budget)||0,all.length));
  const feasible=required.length<=k && required.every(x=>allowed.has(x));
  const seed=new Set(feasible?required:[]), baseline=new Set(seed);
  for(const p of all) if(baseline.size<k)baseline.add(p);
  const score=set=>units.filter(g=>g.length && g.every(p=>set.has(p))).length;
  const candidates=units.filter(g=>g.length && g.length<=k && g.every(x=>allowed.has(x)));
  const exact=candidates.length<=15 && units.length<=64;
  let best=[...seed].sort(), max=score(seed);
  function visit(set){
    const count=score(set), sorted=[...set].sort();
    if(count>max || (count===max && (sorted.length<best.length ||
      (sorted.length===best.length && sorted.join("\n")<best.join("\n"))))){
      max=count; best=sorted;
    }
  }
  if(feasible && exact){
    function search(set,start){
      visit(set);
      for(let i=start;i<candidates.length;i++){
        const next=new Set([...set,...candidates[i]]);
        if(next.size>set.size && next.size<=k)search(next,i+1);
      }
    }
    search(seed,0);
  }else if(feasible){
    const freq=new Map();
    for(const g of candidates)for(const p of g)freq.set(p,(freq.get(p)||0)+1);
    const ranked=candidates.map(g=>({g,w:g.reduce((s,p)=>s+freq.get(p),0)}))
      .sort((a,b)=>a.g.length-b.g.length||b.w-a.w||a.g.join().localeCompare(b.g.join()));
    for(const {g} of ranked){
      if(seed.size===k)break;
      const add=g.filter(p=>!seed.has(p));
      if(seed.size+add.length<=k)for(const p of add)seed.add(p);
    }
    visit(seed);visit(baseline);
  }
  const selected=new Set(best);
  return {files:best,k,feasible,minimum:required.length,exact,score:max,total:groups.length,
    baseline:score(baseline),missing:units.map(g=>g.filter(p=>!selected.has(p)))};
}

export function overlaps(ref,path,first,last){
  return ref.path===path && ref.line_start<=last && (ref.line_end??ref.line_start)>=first;
}
