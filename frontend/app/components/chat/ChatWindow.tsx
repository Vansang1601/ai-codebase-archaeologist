"use client";
import ArchieMascot from "./ArchieMascot";

import { useEffect, useState, type RefObject } from "react";
import { api, type EvidenceItem, type Repo, type SourceLocation } from "../../../lib/api";
import type { ChatNavigation } from "../../../lib/chatNavigation";
import { useI18n } from "../../../lib/i18n";
import Icon from "../Icon";
import type { OrbState } from "./AIOrb";
import Composer from "./Composer";
import EvidencePanel from "./EvidencePanel";
import MessageBubble, { type ChatBubbleMsg } from "./MessageBubble";

export interface ChatSessionItem {
  id: string;
  title: string;
  updatedAt: string;
  messages: ChatBubbleMsg[];
}

export default function ChatWindow({
  messages, repo,
  sessions = [],
  activeSessionId = "",
  onSelectSession,
  onNewSession,
  onRenameSession, onDeleteSession,
  orbState,
  statusText,
  fullscreen,
  onToggleFullscreen,
  accountHistory,onClearHistory,
  onClose,
  question,
  setQuestion,
  onSend,
  onStop,
  onRegenerate,
  busy,
  focus,
  clearFocus,
  activeEvidence,
  onOpenSource,
  onNavigate,
  scrollRef,
  onMessagesScroll,
  inputRef,
}: {
  repo?: Repo | null;
  messages: ChatBubbleMsg[];
  sessions?: ChatSessionItem[];
  activeSessionId?: string;
  onSelectSession?: (id: string) => void;
  onNewSession?: () => void;
  onRenameSession?: (id:string)=>void;
  onDeleteSession?: (id: string) => void;
  orbState: OrbState;
  statusText: string;
  fullscreen: boolean;
  onToggleFullscreen: () => void;
  accountHistory?:boolean; onClearHistory: (all?:boolean) => void;
  onClose: () => void;
  question: string;
  setQuestion: (v: string) => void;
  onSend: (q?: string) => void;
  onStop: () => void;
  onRegenerate: () => void;
  busy: boolean;
  focus?: SourceLocation | null;
  clearFocus?: () => void;
  activeEvidence: EvidenceItem[];
  onOpenSource?: (source: SourceLocation) => void;
  onNavigate?: (action: ChatNavigation) => void;
  scrollRef: RefObject<HTMLDivElement | null>;
  onMessagesScroll?: () => void;
  inputRef: RefObject<HTMLTextAreaElement | null>;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const [showHistory, setShowHistory] = useState(false);
  const [search, setSearch] = useState("");
  const [health, setHealth] = useState<{ model?: string; available: boolean; disconnected?: boolean } | null>(null);
  useEffect(() => {
    let open = true;
    let retry: ReturnType<typeof setTimeout> | undefined;
    async function check() {
      try {
        const data = await api.llmHealth();
        if (open) setHealth(data);
        if (data.available) return;
      } catch {
        if (open) setHealth({ available: false, disconnected: true });
      }
      if (open) retry = setTimeout(check, 30000);
    }
    void check();
    return () => { open = false; clearTimeout(retry); };
  }, []);
  const normalize = (text: string) => text.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replaceAll("đ", "d");
  const dateGroup=(s:ChatSessionItem)=>{
    const raw=s.messages.at(-1)?.timestamp;
    if(!raw)return "";
    const d=new Date(raw), now=new Date(),yesterday=new Date(now);
    yesterday.setDate(now.getDate()-1);
    return d.toDateString()===now.toDateString()?(vi?"Hôm nay":"Today"):d.toDateString()===yesterday.toDateString()?(vi?"Hôm qua":"Yesterday"):d.toLocaleDateString("vi-VN");
  };
  const query = normalize(search.trim());
  const visibleSessions = sessions.filter((session) => !query || normalize([session.title,session.updatedAt,repo?.name].join(" ")).includes(query) ||
    session.messages.some((message) => normalize([message.content,...(message.evidence||[]).map(e=>e.path)].join(" ")).includes(query)));
  const [page,setPage]=useState(0);
  const [deletion,setDeletion]=useState<"all"|"scope"|{id:string}|null>(null);
  const [docked,setDocked]=useState(false);
  useEffect(()=>{if(focus)setDocked(true)},[focus]);
  const subtitle = statusText || (health ? (health.disconnected ? (vi ? "Chưa kết nối máy chủ" : "Server unavailable") : health.available ? (focus?.path || repo?.display_name || repo?.name || (vi?"Trợ lý tiếp nhận dự án":"Project assistant")) : (vi ? "Phân tích tĩnh · Qwen chưa bật" : "Static analysis · Qwen offline")) : (vi ? "Đang kiểm tra kết nối…" : "Checking connection…"));

  return (
    <section
      className={`chat-window-shell${fullscreen ? " fullscreen" : docked?" docked":""}`}
      role="dialog"
      aria-label={vi ? "Trợ lý AI" : "AI assistant"}
    >
      <header className="chat-header">
        <span className={`chat-avatar${orbState === "idle" ? "" : " is-live"}`}>
          <ArchieMascot size={46} />
        </span>
        <div className="chat-header-info">
          <h3 className="chat-header-title">Archie</h3>
          <div className="chat-header-sub" aria-live="polite">{subtitle}</div>
        </div>

        <div className="chat-header-actions">
          <button
            type="button"
            className="chat-icon-btn"
            onClick={() => setShowHistory((v) => !v)}
            title={vi ? "Lịch sử đoạn chat" : "Chat history"}
            aria-label={vi ? "Lịch sử đoạn chat" : "Chat history"}
            style={{
              width: "auto",
              padding: "0 8px",
              gap: 4,
              fontSize: 12,
              background: showHistory ? "var(--tint)" : undefined,
              color: showHistory ? "var(--accent)" : undefined,
              borderColor: showHistory ? "var(--accent)" : undefined,
            }}
          >
            <Icon name="clock" size={14} />
            <span>{sessions.length > 0 ? sessions.length : ""}</span>
          </button>
          {repo && <button type="button" className="chat-dock" aria-pressed={docked} title={vi?"Ghim bên phải":"Dock right"} onClick={()=>setDocked(!docked)}>◧</button>}
          {onNewSession && (
            <button
              type="button"
              className="chat-icon-btn"
              onClick={() => {
                onNewSession();
                setShowHistory(false);
              }}
              title={vi ? "Đoạn chat mới" : "New chat"}
              aria-label={vi ? "Đoạn chat mới" : "New chat"}
              style={{ width: "auto", padding: "0 8px", fontSize: 12, fontWeight: 600 }}
            >
              + {vi ? "Mới" : "New"}
            </button>
          )}
          <button
            type="button"
            className="chat-icon-btn"
            onClick={onToggleFullscreen}
            title={fullscreen ? (vi ? "Thu gọn" : "Collapse") : (vi ? "Toàn màn hình" : "Full screen")}
            aria-label={fullscreen ? (vi ? "Thu gọn" : "Collapse") : (vi ? "Mở rộng" : "Expand")}
          >
            <Icon name={fullscreen ? "collapse" : "expand"} size={16} />
          </button>
          <button
            type="button"
            className="chat-icon-btn"
            disabled={busy}
            onClick={()=>setDeletion("scope")}
            title={vi ? "Xóa lịch sử" : "Clear history"}
            aria-label={vi ? "Xóa lịch sử" : "Clear history"}
          >
            <Icon name="trash" size={16} />
          </button>
          <button
            type="button"
            className="chat-icon-btn"
            onClick={onClose}
            title={vi ? "Thu nhỏ (Esc)" : "Minimize (Esc)"}
            aria-label={vi ? "Thu nhỏ" : "Minimize"}
          >
            <Icon name="close" size={16} />
          </button>
        </div>
      </header>

      {deletion && <div role="alertdialog" className="panel">
        <strong>{typeof deletion==="object"?(vi?"Xóa 1 hội thoại?":"Delete 1 conversation?"):deletion==="all"?(vi?"Xóa toàn bộ lịch sử thuộc tài khoản này, trên mọi dự án?":"Delete all conversations across this account?"):(vi?"Xóa hội thoại trong phiên bản đang xem":"Clear current revision")+" ("+sessions.length+")"}</strong>
        <p>{vi?"Không thể hoàn tác. Thao tác xóa hàng loạt bao gồm cả các mục ngoài bộ lọc.":"Permanent. Bulk deletion includes unfiltered results."}</p>
        <button autoFocus className="quiet" onClick={()=>setDeletion(null)}>{vi?"Hủy":"Cancel"}</button>
        <button className="quiet" disabled={busy} onClick={()=>{if(typeof deletion==="object")onDeleteSession?.(deletion.id);else onClearHistory(deletion==="all");setDeletion(null);setPage(0)}}>{vi?"Xóa":"Delete"}</button>
      </div>}
      {showHistory && (
        <div className="archie-history">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ fontSize: 12.5, color: "var(--accent)" }}>
              {vi ? `Lịch sử đoạn chat (${sessions.length})` : `Saved Chats (${sessions.length})`}
            </strong>
            <button
              type="button"
              className="chat-icon-btn"
              style={{ width: "auto", padding: "2px 8px", fontSize: 11.5 }}
              onClick={() => setShowHistory(false)}
            >
              {vi ? "Đóng" : "Close"}
            </button>
          </div>
          <input type="search" value={search} onChange={(event) => {setSearch(event.target.value);setPage(0)}}
            aria-label={vi ? "Tìm hội thoại" : "Search conversations"} placeholder={vi ? "Tìm trong tiêu đề và tin nhắn" : "Search messages and titles"} />
          {visibleSessions.length === 0 ? (
            <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
              {query ? (vi ? "Không có hội thoại phù hợp." : "No matching conversations.") : (vi ? "Chưa có đoạn chat nào được lưu." : "No saved conversations yet.")}
            </p>
          ) : (
            visibleSessions.slice(page*12,(page+1)*12).map((s,i,batch) => (
              <div key={s.id}>
                {(i===0||dateGroup(batch[i-1])!==dateGroup(s))&&<h4>{dateGroup(s)}</h4>}
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 6,
                  padding: "6px 9px",
                  borderRadius: 8,
                  background: s.id === activeSessionId ? "var(--tint)" : "var(--raised)",
                  border: s.id === activeSessionId ? "1px solid var(--accent)" : "1px solid var(--line)",
                }}
              >
                <button
                  type="button"
                  onClick={() => {
                    onSelectSession?.(s.id);
                    setShowHistory(false);
                  }}
                  style={{
                    flex: 1,
                    minWidth: 0,
                    textAlign: "left",
                    background: "none",
                    border: "none",
                    color: "var(--text)",
                    cursor: "pointer",
                    padding: 0,
                    display: "grid",
                    gap: 2,
                  }}
                >
                  <span style={{ fontSize: 12.5, fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {s.title}
                  </span>
                  <span style={{ fontSize: 11, color: "var(--muted)" }}>
                    {s.messages.at(-1)?.content.slice(0,60)}<br/>
                    {s.updatedAt} · {s.messages.length} {vi ? "tin nhắn" : "msgs"}
                  </span>
                </button>
                {onRenameSession && s.id!=="legacy" && <button type="button" disabled={busy} aria-label={vi?"Đổi tên":"Rename"} onClick={()=>onRenameSession(s.id)}>✎</button>}
                {onDeleteSession && (
                  <button
                    type="button"
                    className="chat-icon-btn"
                    style={{ width: 24, height: 24, flexShrink: 0 }}
                    disabled={busy}
                    onClick={()=>setDeletion({id:s.id})}
                    title={vi ? "Xóa đoạn chat này" : "Delete chat"}
                  >
                    <Icon name="trash" size={12} />
                  </button>
                )}
              </div></div>
            ))
          )}
          <div className="lesson-controls">
            {page>0&&<button onClick={()=>setPage(page-1)}>‹</button>}
            {visibleSessions.length>(page+1)*12&&<button onClick={()=>setPage(page+1)}>›</button>}
            {accountHistory&&<button className="quiet small" disabled={busy} onClick={()=>setDeletion("all")}>{vi?"Xóa lịch sử toàn tài khoản":"Clear account history"}</button>}
          </div>
        </div>
      )}

      <div className="chat-body-split">
        <div className="chat-main-col">
          <div ref={scrollRef} className="chat-messages-scroll" onScroll={onMessagesScroll}>
            {messages.length === 0 ? (
              <div className="chat-empty">
                <ArchieMascot size={84}/>
                <p className="chat-empty-title">{vi ? "Chào bạn, mình là Archie!" : "Hi, I’m Archie!"}</p>
                <p className="chat-empty-desc">
                  {vi
                    ? "Hỏi về kiến trúc, luồng xử lý, tệp mã nguồn hoặc gỡ lỗi."
                    : "Ask about architecture, execution flow, source files, or debugging."}
                </p>
              </div>
            ) : (
              messages.map((m) => <MessageBubble key={m.id} msg={m} onOpenSource={onOpenSource} onNavigate={onNavigate} />)
            )}
          </div>

          {focus && clearFocus && <div className="chat-attachment">
            <button onClick={clearFocus} aria-label="Bỏ đính kèm" disabled={busy}>×</button>
            <details open><summary>{focus.path.split("/").pop()} · Dòng {focus.line_start}–{focus.line_end}</summary>
              <small>{focus.path} · {focus.commit_sha.slice(0,8)}</small>
              {focus.selected_text&&<pre>{focus.selected_text}</pre>}
            </details>
          </div>}
          <Composer
            value={question}
            onChange={setQuestion}
            onSend={() => onSend()}
            onStop={onStop}
            onRegenerate={onRegenerate}
            busy={busy}
            canRegenerate={messages.some((m) => m.role === "assistant" && !m.streaming)}
            placeholder={vi ? "Đặt câu hỏi về mã nguồn…" : "Ask about the codebase…"}
            inputRef={inputRef}
          />
        </div>

        {fullscreen && (
          <EvidencePanel evidence={activeEvidence} onOpenSource={onOpenSource} />
        )}
      </div>
    </section>
  );
}
