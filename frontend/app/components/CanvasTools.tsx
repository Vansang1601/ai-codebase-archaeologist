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
