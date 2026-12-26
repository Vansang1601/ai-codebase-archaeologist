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
    // Greedy coverage per additional file. Each feature requires its full evidence set.
    while(seed.size<k){
      let choice, bestRatio=0;
      const uncovered=candidates.filter(g=>g.some(p=>!seed.has(p)));
      const pending=uncovered.map(g=>g.filter(p=>!seed.has(p)));
      const unique=new Map(pending.map(g=>[JSON.stringify(g),g]));
      const frequency=new Map();
      for(const g of pending)for(const p of g)frequency.set(p,(frequency.get(p)||0)+1/g.length);
      for(const add of unique.values()){
        if(seed.size+add.length>k)continue;
        const bundle=new Set(add);
        const gain=unique.size<=256
          ?pending.filter(g=>g.every(p=>bundle.has(p))).length
          :add.reduce((sum,p)=>sum+frequency.get(p),0);
        const ratio=gain/add.length;
        if(ratio>bestRatio){choice=add;bestRatio=ratio;}
      }
      if(!choice)break;
      for(const p of choice)seed.add(p);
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
