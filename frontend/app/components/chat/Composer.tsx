"use client";

import type { FormEvent, KeyboardEvent, RefObject } from "react";
import { useI18n } from "../../../lib/i18n";
import Icon from "../Icon";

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
  const { locale } = useI18n();
  const vi = locale === "vi";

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
          aria-label={vi ? "Nhập câu hỏi" : "Type your question"}
        />
        {busy ? (
          <button
            type="button"
            className="chat-send-btn stop"
            onClick={onStop}
            aria-label={vi ? "Dừng" : "Stop"}
            title={vi ? "Dừng" : "Stop"}
          >
            <Icon name="stop" size={14} />
          </button>
        ) : (
          <button
            type="submit"
            className="chat-send-btn"
            disabled={value.trim().length < 1}
            aria-label={vi ? "Gửi" : "Send"}
            title={vi ? "Gửi (Enter)" : "Send (Enter)"}
          >
            <Icon name="send" size={16} />
          </button>
        )}
      </div>
      {canRegenerate && !busy && (
        <div className="chat-composer-foot">
          <button type="button" className="chat-text-btn" onClick={onRegenerate}>
            <Icon name="refresh" size={13} />
            <span>{vi ? "Tạo lại câu trả lời" : "Regenerate"}</span>
          </button>
        </div>
      )}
    </form>
  );
}
