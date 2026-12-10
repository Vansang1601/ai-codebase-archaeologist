"use client";

import { useState, type RefObject } from "react";
import type { EvidenceItem, Repo, SourceLocation } from "../../../lib/api";
import { useI18n } from "../../../lib/i18n";
import Icon from "../Icon";
import type { OrbState } from "./AIOrb";
import Composer from "./Composer";
import EvidencePanel from "./EvidencePanel";
import MessageBubble, { type ChatBubbleMsg } from "./MessageBubble";
import QuickChips from "./QuickChips";

export interface ChatSessionItem {
  id: string;
  title: string;
  updatedAt: string;
  messages: ChatBubbleMsg[];
}

export default function ChatWindow({
  messages,
  sessions = [],
  activeSessionId = "",
  onSelectSession,
  onNewSession,
  onDeleteSession,
  orbState,
  statusText,
  fullscreen,
  onToggleFullscreen,
  onClearHistory,
  onClose,
  question,
  setQuestion,
  onSend,
  onStop,
  onRegenerate,
  busy,
  quickPrompts,
  activeEvidence,
  onOpenSource,
  scrollRef,
  inputRef,
}: {
  repo?: Repo | null;
  messages: ChatBubbleMsg[];
  sessions?: ChatSessionItem[];
  activeSessionId?: string;
  onSelectSession?: (id: string) => void;
  onNewSession?: () => void;
  onDeleteSession?: (id: string) => void;
  orbState: OrbState;
  statusText: string;
  fullscreen: boolean;
  onToggleFullscreen: () => void;
  onClearHistory: () => void;
  onClose: () => void;
  question: string;
  setQuestion: (v: string) => void;
  onSend: (q?: string) => void;
  onStop: () => void;
  onRegenerate: () => void;
  busy: boolean;
  quickPrompts: string[];
  activeEvidence: EvidenceItem[];
  onOpenSource?: (source: SourceLocation) => void;
  scrollRef: RefObject<HTMLDivElement | null>;
  inputRef: RefObject<HTMLTextAreaElement | null>;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const [showHistory, setShowHistory] = useState(false);
  const subtitle = statusText || (vi ? "Sẵn sàng hỗ trợ" : "Ready to assist");

  return (
    <section
      className={`chat-window-shell${fullscreen ? " fullscreen" : ""}`}
      role="dialog"
      aria-label={vi ? "Trợ lý AI" : "AI assistant"}
    >
      <header className="chat-header">
        <span className={`chat-avatar${orbState === "idle" ? "" : " is-live"}`}>
          <img
            src="/ai-assistant-3d.jpg"
            alt="AI Assistant"
            style={{
              width: 32,
              height: 32,
              borderRadius: "50%",
              objectFit: "cover",
              border: "1.5px solid rgba(46, 229, 157, 0.5)",
              flexShrink: 0,
            }}
          />
        </span>
        <div className="chat-header-info">
          <h3 className="chat-header-title">{vi ? "Trợ lý Archaeologist" : "Archaeologist Assistant"}</h3>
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
              background: showHistory ? "rgba(46, 229, 157, 0.18)" : undefined,
              color: showHistory ? "#2EE59D" : undefined,
            }}
          >
            <Icon name="clock" size={14} />
            <span>{sessions.length > 0 ? sessions.length : ""}</span>
          </button>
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
            title={fullscreen ? (vi ? "Thu gọn" : "Collapse") : (vi ? "Mở rộng" : "Expand")}
            aria-label={fullscreen ? (vi ? "Thu gọn" : "Collapse") : (vi ? "Mở rộng" : "Expand")}
          >
            <Icon name={fullscreen ? "collapse" : "expand"} size={16} />
          </button>
          <button
            type="button"
            className="chat-icon-btn"
            onClick={onClearHistory}
            title={vi ? "Xóa lịch sử" : "Clear history"}
            aria-label={vi ? "Xóa lịch sử" : "Clear history"}
          >
            <Icon name="trash" size={16} />
          </button>
          <button
            type="button"
            className="chat-icon-btn"
            onClick={onClose}
            title={vi ? "Đóng (Esc)" : "Close (Esc)"}
            aria-label={vi ? "Đóng" : "Close"}
          >
            <Icon name="close" size={16} />
          </button>
        </div>
      </header>

      {showHistory && (
        <div
          style={{
            padding: "10px 12px",
            borderBottom: "1px solid rgba(46, 229, 157, 0.18)",
            background: "rgba(5, 19, 22, 0.92)",
            maxHeight: 220,
            overflowY: "auto",
            display: "grid",
            gap: 6,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ fontSize: 12.5, color: "#2EE59D" }}>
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
          {sessions.length === 0 ? (
            <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
              {vi ? "Chưa có đoạn chat nào được lưu." : "No saved conversations yet."}
            </p>
          ) : (
            sessions.map((s) => (
              <div
                key={s.id}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 6,
                  padding: "6px 9px",
                  borderRadius: 8,
                  background: s.id === activeSessionId ? "rgba(46, 229, 157, 0.14)" : "rgba(255,255,255,0.04)",
                  border: s.id === activeSessionId ? "1px solid rgba(46, 229, 157, 0.45)" : "1px solid rgba(255,255,255,0.07)",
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
                    color: "#EAFBF7",
                    cursor: "pointer",
                    padding: 0,
                    display: "grid",
                    gap: 2,
                  }}
                >
                  <span style={{ fontSize: 12.5, fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {s.title}
                  </span>
                  <span style={{ fontSize: 11, color: "#8FB8AE" }}>
                    {s.updatedAt} · {s.messages.length} {vi ? "tin nhắn" : "msgs"}
                  </span>
                </button>
                {onDeleteSession && (
                  <button
                    type="button"
                    className="chat-icon-btn"
                    style={{ width: 24, height: 24, flexShrink: 0 }}
                    onClick={() => onDeleteSession(s.id)}
                    title={vi ? "Xóa đoạn chat này" : "Delete chat"}
                  >
                    <Icon name="trash" size={12} />
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      )}

      <div className="chat-body-split">
        <div className="chat-main-col">
          <div ref={scrollRef} className="chat-messages-scroll">
            {messages.length === 0 ? (
              <div className="chat-empty">
                <p className="chat-empty-title">{vi ? "Bắt đầu cuộc trò chuyện" : "Start a conversation"}</p>
                <p className="chat-empty-desc">
                  {vi
                    ? "Hỏi về kiến trúc, luồng xử lý, tệp mã nguồn hoặc gỡ lỗi."
                    : "Ask about architecture, execution flow, source files, or debugging."}
                </p>
              </div>
            ) : (
              messages.map((m) => <MessageBubble key={m.id} msg={m} onOpenSource={onOpenSource} />)
            )}
          </div>

          {messages.length < 3 && (
            <QuickChips prompts={quickPrompts} disabled={busy} onPick={(p) => onSend(p)} />
          )}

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
