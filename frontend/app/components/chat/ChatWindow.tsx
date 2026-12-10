"use client";

import type { RefObject } from "react";
import type { EvidenceItem, Repo, SourceLocation } from "../../../lib/api";
import { useI18n } from "../../../lib/i18n";
import Icon from "../Icon";
import type { OrbState } from "./AIOrb";
import ChatFace from "./ChatFace";
import Composer from "./Composer";
import EvidencePanel from "./EvidencePanel";
import MessageBubble, { type ChatBubbleMsg } from "./MessageBubble";
import QuickChips from "./QuickChips";

export default function ChatWindow({
  messages,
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
