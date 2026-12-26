"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, type FileDetail, type SourceLocation } from "../../lib/api";

export default function SourceReader({ file, repoId, location, modified }: {
  file: FileDetail; repoId: string; location: SourceLocation; modified: boolean;
}) {
  const pre = useRef<HTMLPreElement>(null);
  const activeRange = useRef<Range | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const [limit,setLimit] = useState(600);
  const [chosen,setChosen] = useState<SourceLocation>();
  const [at,setAt] = useState<{left:number;top:number}>();
  const [notice,setNotice] = useState("");
  const [saving,setSaving] = useState(false);
  const content = file.content.replace(/\r\n?/g,"\n");
  const lines = content.split("\n");
  const first = location.line_start || 0;
  const last = location.line_end || first;
  const visible = lines.slice(0, Math.max(limit,last+60));

  useEffect(() => {
    const el = pre.current!;
    const target = el.querySelector<HTMLElement>("[data-active=true]");
    if (target) {
      el.scrollTop += target.getBoundingClientRect().top - el.getBoundingClientRect().top - 48;
      el.scrollIntoView({block:"nearest"});
    }
    setAt(undefined);
    setChosen(undefined);
    const highlights = (CSS as typeof CSS & {highlights?: Map<string, unknown>}).highlights;
    activeRange.current = null;
    function hide() {
      activeRange.current = null;
      setAt(undefined);
    }
    function clearSelection() {
      hide();
      setChosen(undefined);
      highlights?.delete("excerpt");
    }
    function position() {
      const range = activeRange.current;
      if (!range) return;
      const rect = range.getBoundingClientRect();
      const bounds = el.getBoundingClientRect();
      const top = Math.max(0,bounds.top,rect.top);
      const bottom = Math.min(innerHeight,bounds.bottom,rect.bottom);
      const left = Math.max(0,bounds.left,rect.left);
      if (bottom <= top || left >= Math.min(innerWidth,bounds.right,rect.right)) {
        setAt(undefined);
        return;
      }
      setAt({left:Math.max(8,Math.min(left,innerWidth-528)),
        top:Math.max(8,Math.min(innerHeight-110,top>108?top-100:bottom+6))});
    }
    let frame = 0;
    function schedulePosition() {
      if (!frame && activeRange.current) frame = requestAnimationFrame(() => {
        frame = 0;
        position();
      });
    }
    function measure() {
      if (dialog.current?.open) return;
      const selection = window.getSelection();
      if (!selection?.rangeCount || selection.isCollapsed) {
        if (document.activeElement === el) clearSelection();
        return;
      }
      const range = selection.getRangeAt(0);
      if (!el.contains(range.commonAncestorContainer)) return hide();
      const prefix = document.createRange();
      prefix.selectNodeContents(el);
      prefix.setEnd(range.startContainer,range.startOffset);
      const before = prefix.toString();
      const selected_text = range.toString().replace(/\n$/,"");
      if (!selected_text.trim()) return clearSelection();
      const leftLines = before.split("\n");
      const rightLines = (before+selected_text).split("\n");
      if (rightLines.length-leftLines.length>=200 || selected_text.length>32000) {
        setNotice("Chọn tối đa 200 dòng và 32.000 ký tự.");
        clearSelection(); return;
      }
      setNotice("");
      setChosen({path:file.path,commit_sha:file.commit_sha,line_start:leftLines.length,
        line_end:rightLines.length,start_column:Array.from(leftLines.at(-1)!).length,
        end_column:Array.from(rightLines.at(-1)!).length,selected_text});
      activeRange.current = range.cloneRange();
      position();
      const HighlightClass = (window as Window & {Highlight?: new(r: Range)=>unknown}).Highlight;
      if (HighlightClass) highlights?.set("excerpt",new HighlightClass(range.cloneRange()));
    }
    const escape = (event:KeyboardEvent) => {if(event.key==="Escape") hide()};
    const outside = (event:PointerEvent) => {
      if (!(event.target as Element).closest(".selection-tools")) hide();
    };
    const readOnly=(event:Event)=>event.preventDefault();
    el.addEventListener("beforeinput",readOnly);
    document.addEventListener("selectionchange",measure);
    document.addEventListener("keydown",escape);
    document.addEventListener("pointerdown",outside);
    window.addEventListener("scroll",schedulePosition,true);
    window.addEventListener("resize",schedulePosition);
    return () => {
      el.removeEventListener("beforeinput",readOnly);
      document.removeEventListener("selectionchange",measure);
      document.removeEventListener("keydown",escape);
      document.removeEventListener("pointerdown",outside);
      window.removeEventListener("scroll",schedulePosition,true);
      window.removeEventListener("resize",schedulePosition);
      cancelAnimationFrame(frame);
      highlights?.delete("excerpt");
    };
  },[file.path,file.commit_sha,first,last,content]);

  function act(action:string) {
    activeRange.current = null;
    setAt(undefined);
    if (!chosen) return setNotice("Bôi đen một phần mã để đính kèm.");
    if(action==="Sao chép") {
      navigator.clipboard.writeText(chosen.selected_text!).then(()=>setNotice("Đã sao chép."),()=>setNotice("Không thể sao chép."));
      return;
    }
    if(modified) return setNotice("Tệp có thay đổi cục bộ. Hãy chọn mã từ phiên bản đã phân tích.");
    if(action==="Ghi chú") return dialog.current?.showModal();
    if(action==="Tác động") {
      window.dispatchEvent(new CustomEvent("arch-impact",{detail:{repoId,selected:chosen}}));
      return;
    }
    window.dispatchEvent(new CustomEvent("archaeologist:ask",{detail:{repoId,selected:chosen,
      draft:action==="Giải thích"?"Giải thích đoạn mã đã chọn.":""}}));
  }
  return <div className="reader">
    <div className="reader-head">
      <div><strong>{file.path}</strong><br/><small>{file.language} · {lines.length} dòng · {file.commit_sha.slice(0,8)}</small></div>
      <button className="primary-action" onMouseDown={e=>e.preventDefault()} onClick={()=>act("Hỏi Archie")}>Hỏi đoạn mã đã chọn</button>
    </div>
    {notice && <p role="status">{notice}</p>}
    <pre ref={pre} tabIndex={0} className="source-text" aria-label="Mã nguồn kèm số dòng" role="textbox" aria-readonly="true" aria-multiline="true" contentEditable="plaintext-only" suppressContentEditableWarning
      onBeforeInput={e=>e.preventDefault()} onCut={e=>e.preventDefault()} onPaste={e=>e.preventDefault()} onDrop={e=>e.preventDefault()}
      onKeyDown={e=>{if(e.altKey && e.key==="Enter"){e.preventDefault();act("Hỏi Archie")}}}>
      {visible.map((line,i)=><span key={i} data-line={i+1} data-active={i+1>=first&&i+1<=last}>{line}{i+1<visible.length?"\n":""}</span>)}
    </pre>
    {visible.length<lines.length && <button onClick={()=>setLimit(visible.length+600)}>Xem thêm · {visible.length}/{lines.length}</button>}
    {at && chosen && createPortal(<div role="toolbar" aria-label="Thao tác với đoạn mã" className="selection-tools" style={at} onMouseDown={e=>e.preventDefault()}>
      {["Hỏi Archie","Giải thích","Sao chép","Ghi chú","Tác động"].map(label=><button key={label} onClick={()=>act(label)}>{label}</button>)}
    </div>,document.body)}
    <dialog className="note-dialog" ref={dialog}>
      <form onSubmit={async e=>{
        e.preventDefault();
        const form=e.currentTarget;
        const note=String(new FormData(form).get("note")||"").trim();
        if (!note || !chosen) return;
        setSaving(true);
        try {
          await api.createNote(repoId,{...chosen,line_start:chosen.line_start!,line_end:chosen.line_end!,note});
          form.reset(); dialog.current?.close(); setNotice("Đã lưu ghi chú.");
        } catch {setNotice("Không lưu được ghi chú. Kiểm tra phiên bản và quyền truy cập.")}
        finally{setSaving(false)}
      }}>
        <h2>Ghi chú</h2><small>{file.path} · {chosen?.line_start}–{chosen?.line_end}</small>
        <pre>{chosen?.selected_text}</pre>
        <textarea name="note" required autoFocus maxLength={4000} aria-label="Nội dung ghi chú"/>
        <div>{notice}</div><button type="button" onClick={()=>dialog.current?.close()}>Hủy</button>
        <button className="primary-action" disabled={saving}>Lưu ghi chú</button>
      </form>
    </dialog>
  </div>;
}
