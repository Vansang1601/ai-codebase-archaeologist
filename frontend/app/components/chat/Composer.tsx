"use client";

import type { FormEvent, KeyboardEvent, RefObject } from "react";

export default function Composer({
  value,
  onChange,
  onSend,
  onStop,
  onRegenerate,
  busy,
  canRegenerate,
  placeholder,
  inputRef,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  onStop: () => void;
  onRegenerate: () => void;
  busy: boolean;
  canRegenerate: boolean;
  placeholder: string;
  inputRef: RefObject<HTMLTextAreaElement | null>;
}) {
  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    onSend();
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (!busy) onSend();
    }
  }

  return (
    <form className="chat-composer" onSubmit={handleSubmit}>
      <div className="chat-composer-row">
        <textarea
          ref={inputRef}
          rows={1}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          aria-label="Nhập câu hỏi cho AI Chatbox"
        />
        {busy ? (
          <button type="button" className="chat-send-btn stop" onClick={onStop}>
            Dừng
          </button>
        ) : (
          <button type="submit" className="chat-send-btn" disabled={value.trim().length < 1}>
            Gửi
          </button>
        )}
      </div>
      {canRegenerate && !busy && (
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 11, color: "var(--chat-muted)" }}>
          <span>Enter để gửi · Shift+Enter xuống dòng</span>
          <button
            type="button"
            onClick={onRegenerate}
            style={{ border: "none", background: "transparent", color: "var(--chat-accent-2)", cursor: "pointer", fontSize: 11.5 }}
          >
            ↻ Tạo lại câu trả lời
          </button>
        </div>
      )}
    </form>
  );
}
