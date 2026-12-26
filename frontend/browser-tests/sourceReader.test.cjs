// Run with node --test --test-isolation=none browser-tests/sourceReader.test.cjs
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {readFileSync}=require("node:fs");
const path=require("node:path");
const ts=require("typescript");
const code=ts.transpileModule(readFileSync(path.join(__dirname,"../app/components/SourceReader.tsx"),"utf8"),
  {compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX}}).outputText;

test("Selected text follows scroll, respects dismissal and preserves Unicode offsets",()=>{
  const win=new EventTarget(), doc=new EventTarget(), pre=new EventTarget();
  const callbacks=new Map(), elements=[], hooks=[];
  let offset=0, count=0, frame=0, effect, sent;
  const range={
    getBoundingClientRect:()=>({left:22,right:75,top:200-offset,bottom:242-offset}),
    cloneRange:()=>range, toString:()=>"a\nbc"
  };
  const selection={rangeCount:1,isCollapsed:false,getRangeAt:()=>range};
  win.getSelection=()=>selection;
  win.addEventListener("archaeologist:ask",e=>{sent=e.detail.selected});
  doc.activeElement=pre;
  doc.createRange=()=>({selectNodeContents(){},setEnd(){},toString:()=>"first\n🌟"});
  pre.querySelector=()=>null;
  pre.contains=()=>true;
  pre.getBoundingClientRect=()=>({left:0,right:550,top:80,bottom:400});
  function jsx(type,props){
    if(type==="pre" && props.ref)props.ref.current=pre;
    elements.push(props);
    return props;
  }
  const modules={
    react:{
      useState(initial){
        const i=count++;
        if(!(i in hooks))hooks[i]=initial;
        return [hooks[i],v=>{hooks[i]=v}];
      },
      useEffect(fn){effect=fn},
      useRef(initial){return hooks[count++]??={current:initial}}
    },
    "react/jsx-runtime":{jsx,jsxs:jsx},
    "react-dom":{createPortal:x=>x},"../../lib/api":{}
  };
  const out={};
  Function("require","exports","document","window","CSS","requestAnimationFrame","cancelAnimationFrame","innerWidth","innerHeight",code)(
    k=>modules[k],out,doc,win,{},cb=>{callbacks.set(++frame,cb);return frame},id=>callbacks.delete(id),800,600);
  function render(){
    elements.length=count=0;
    out.default({file:{content:"first\n🌟a\nbc",path:"src.ts",commit_sha:"v1"},location:{},repoId:"demo"});
    return elements.find(x=>x.role==="toolbar")?.style;
  }
  function scroll(y){
    offset=y;
    win.dispatchEvent(new Event("scroll"));
    for(const cb of callbacks.values())cb();
    callbacks.clear();
    return render();
  }
  render();
  const cleanup=effect();
  doc.dispatchEvent(new Event("selectionchange"));
  assert.deepEqual(render(),{left:22,top:100});
  assert.equal(scroll(50).top,50);
  assert.equal(scroll(300),undefined);
  assert.equal(scroll(0).top,100);
  elements.find(x=>x.children==="Hỏi Archie").onClick();
  assert.deepEqual(sent,{path:"src.ts",commit_sha:"v1",line_start:2,line_end:3,start_column:1,end_column:2,selected_text:"a\nbc"});
  assert.equal(scroll(40),undefined);
  sent=undefined;
  selection.isCollapsed=true;
  doc.dispatchEvent(new Event("selectionchange"));
  render();
  elements.find(x=>x.role==="textbox").onKeyDown({key:"Enter",altKey:true,preventDefault(){}});
  assert.equal(sent,undefined);
  cleanup();
  win.dispatchEvent(new Event("scroll"));
  assert.equal(callbacks.size,0);
});
