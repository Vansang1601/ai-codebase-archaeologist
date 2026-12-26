import { test } from 'node:test';
import assert from 'node:assert/strict';
import { planReading, overlaps } from '../lib/reading.mjs';

const pages = Array.from({length:8},(_,i)=>"view-"+i);
const paths = ["entry","schema","source.js","style.css",...pages,"work.txt"];
const groups = pages.map(p=>["entry","schema",p]);

test("Complete evidence is required. Exhaustive baseline agrees for every budget",()=>{
  const brute=Array(14).fill(0);
  for(let mask=0;mask<2**paths.length;mask++){
    const set=new Set(paths.filter((_,i)=>mask&(1<<i)));
    const count=groups.filter(g=>g.every(p=>set.has(p))).length;
    brute[set.size]=Math.max(count,brute[set.size]);
  }
  brute.forEach((score,k)=>assert.equal(planReading(paths,groups,k).score,score));
  assert.deepEqual([2,3,5,10].map(k=>planReading(paths,groups,k).score),[0,1,3,8]);
  assert.equal(planReading(paths,groups,5).baseline,1);
});
test("Pinning includes a complete view and discloses infeasibility",()=>{
  assert.equal(planReading(paths,groups,2,7).feasible,false);
  assert.ok(planReading(paths,groups,5,7).files.includes(pages[7]));
  assert.equal(planReading(paths,[[],...groups],0).score,0);
});
test("An overlap must match a path and inclusive lines",()=>{
  const r={path:"entry",line_start:8,line_end:10};
  assert.equal(overlaps(r,"entry",10,20),true);
  assert.equal(overlaps(r,"entry",11,20),false);
  assert.equal(overlaps(r,"other",8,9),false);
});

test("Large feature sets prefer shared evidence and respect pinned goals",()=>{
  const evidence=[...Array(18).fill(["api","db"]),["misc"],["ui","api"]];
  const result=planReading(["api","db","misc","ui"],evidence,2);
  assert.equal(result.exact,false);
  assert.equal(result.score,18);
  assert.deepEqual(result.files,["api","db"]);
  assert.equal(planReading(["api","db","misc","ui"],evidence,2,19).score,1);
});
