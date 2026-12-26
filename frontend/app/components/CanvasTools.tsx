"use client";
import { useRef, type PointerEvent } from "react";

export function useCanvasPan(){
  const drag=useRef<{x:number;y:number;left:number;top:number}|null>(null);
  return {
    onPointerDown(e:PointerEvent<HTMLElement>){
      if(e.button!==0 || e.pointerType==="touch")return;
      const el=e.currentTarget;
      drag.current={x:e.clientX,y:e.clientY,left:el.scrollLeft,top:el.scrollTop};
    },
    onPointerMove(e:PointerEvent<HTMLElement>){
      if(!drag.current || !(e.buttons&1))return;
      const {x,y,left,top}=drag.current;
      const dx=e.clientX-x,dy=e.clientY-y;
      if(Math.abs(dx)+Math.abs(dy)<5)return;
      e.currentTarget.setPointerCapture(e.pointerId);
      e.currentTarget.scrollTo(left-dx,top-dy);
    },
    onPointerUp(){drag.current=null},
    onPointerCancel(){drag.current=null}
  };
}

export function FullScreen(){
  return <button className="diagram-action" onClick={async e=>{
    const pane=e.currentTarget.closest<HTMLElement>("[data-canvas]");
    if(!pane)return;
    if(document.fullscreenElement)await document.exitFullscreen();
    else if(pane.requestFullscreen)await pane.requestFullscreen();
    else pane.classList.toggle("full-canvas");
  }}>Toàn màn hình</button>
}

// Directed shortest path in the loaded static graph. Never infer absent edges.
export function findRoute<Edge extends {source: string; target: string; kind: string}>(
  edges: Edge[], start: string, end: string, kind = "all"
) {
  const outgoing = new Map<string, Edge[]>();
  for (const edge of edges) {
    if (kind !== "all" && edge.kind !== kind) continue;
    if (!outgoing.has(edge.source)) outgoing.set(edge.source, []);
    outgoing.get(edge.source)!.push(edge);
  }
  const queue = [start];
  const parents = new Map<string, Edge>();
  for (let i = 0; i < queue.length && !parents.has(end); i++) {
    for (const edge of outgoing.get(queue[i]) ?? []) {
      if (edge.target === start || parents.has(edge.target)) continue;
      parents.set(edge.target, edge);
      queue.push(edge.target);
    }
  }
  const route: Edge[] = [];
  if (!parents.has(end)) return route;
  for (let at = end; at !== start;) {
    const edge = parents.get(at)!;
    route.push(edge);
    at = edge.source;
  }
  return route.reverse();
}
