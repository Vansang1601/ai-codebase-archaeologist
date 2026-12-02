"use client";

import type { FormEvent, RefObject } from "react";
import type { EvidenceItem, Repo, SourceLocation } from "../../../lib/api";
import type { OrbState } from "./AIOrb";
import Composer from "./Composer";
import EvidencePanel from "./EvidencePanel";
import MessageBubble, { type ChatBubbleMsg } from "./MessageBubble";
import QuickChips from "./QuickChips";

export default function ChatWindow({
  repo,
  messages,
  orbState,
  statusText,
  fullscreen,
  onToggleFullscreen,
  showConfig,
  onToggleConfig,
  llmConnected,
  llmModelLabel,
  apiBaseUrl,
  setApiBaseUrl,
  apiKeyInput,
  setApiKeyInput,
  apiModelInput,
  setApiModelInput,
  apiBusy,
  apiMsg,
  onSaveConfig,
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
  repo: Repo | null;
  messages: ChatBubbleMsg[];
  orbState: OrbState;
  statusText: string;
  fullscreen: boolean;
  onToggleFullscreen: () => void;
  showConfig: boolean;
  onToggleConfig: () => void;
  llmConnected: boolean;
  llmModelLabel: string;
  apiBaseUrl: string;
  setApiBaseUrl: (v: string) => void;
  apiKeyInput: string;
  setApiKeyInput: (v: string) => void;
  apiModelInput: string;
  setApiModelInput: (v: string) => void;
  apiBusy: boolean;
  apiMsg: { ok: boolean; text: string } | null;
  onSaveConfig: (e: FormEvent) => void;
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
  return (
    <section
      className={`chat-window-shell${fullscreen ? " fullscreen" : ""}`}
      role="dialog"
      aria-label="AI Codebase Chatbox"
    >
      <div className="chat-aurora-bg" aria-hidden="true" />

      <header className="chat-header">
        <span
          style={{
            display: "inline-flex",
            padding: 2,
            borderRadius: "50%",
            border: `1.5px solid ${orbState === "idle" ? "var(--chat-glass-border)" : "var(--chat-accent-2)"}`,
            boxShadow: orbState === "idle" ? "none" : "0 0 12px var(--glow)",
            flexShrink: 0,
          }}
        >
          <picture>
            <source media="(prefers-reduced-motion: reduce)" srcSet="/doi-mat-icon-still.png" />
            <img src="/doi-mat-icon.gif" width={34} height={34} alt="" style={{ borderRadius: "50%", display: "block" }} />
          </picture>
        </span>
        <div className="chat-header-info">
          <h3 className="chat-header-title">
            AI Archaeologist Chat
            <span
              style={{
                fontSize: 10.5,
                padding: "2px 7px",
                borderRadius: 999,
                background: "var(--tint)",
                border: "1px solid var(--chat-glass-border)",
                color: "var(--accent)",
              }}
            >
              {llmConnected ? llmModelLabel || "API Ready" : "Mock / Evidence"}
            </span>
          </h3>
          <div className="chat-header-sub">
            {statusText || (repo ? `${repo.owner}/${repo.name}` : "Hỏi về dự án hoặc kiến thức lập trình")}
          </div>
        </div>

        <div className="chat-header-actions">
          <button
            type="button"
            className={`chat-icon-btn${showConfig ? " active" : ""}`}
            onClick={onToggleConfig}
            title="Cấu hình API LLM (Gemini / OpenAI / Ollama / Model tự train)"
            aria-label="Cấu hình API LLM"
          >
            🔑
          </button>
          <button
            type="button"
            className={`chat-icon-btn${fullscreen ? " active" : ""}`}
            onClick={onToggleFullscreen}
            title={fullscreen ? "Thu gọn cửa sổ" : "Toàn màn hình (Split-view Bằng chứng)"}
            aria-label="Chuyển chế độ toàn màn hình"
          >
            {fullscreen ? "🗗" : "⛶"}
          </button>
          <button
            type="button"
            className="chat-icon-btn"
            onClick={onClearHistory}
            title="Xóa lịch sử hội thoại"
            aria-label="Xóa lịch sử hội thoại"
          >
            🗑
          </button>
          <button
            type="button"
            className="chat-icon-btn"
            onClick={onClose}
            title="Đóng (Esc)"
            aria-label="Đóng Chatbox"
          >
            ✕
          </button>
        </div>
      </header>

      {showConfig && (
        <form
          onSubmit={onSaveConfig}
          style={{
            position: "relative",
            zIndex: 2,
            padding: "12px 14px",
            borderBottom: "1px solid var(--chat-glass-border)",
            background: "var(--chat-glass-panel)",
            display: "flex",
            flexDirection: "column",
            gap: 8,
            fontSize: 12,
          }}
        >
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            <button
              type="button"
              className="chat-quick-chip"
              onClick={() => {
                setApiBaseUrl("https://generativelanguage.googleapis.com/v1beta/openai");
                setApiModelInput("gemini-2.5-flash");
              }}
            >
              Gemini
            </button>
            <button
              type="button"
              className="chat-quick-chip"
              onClick={() => {
                setApiBaseUrl("https://api.openai.com/v1");
                setApiModelInput("gpt-4o-mini");
              }}
            >
              OpenAI
            </button>
            <button
              type="button"
              className="chat-quick-chip"
              onClick={() => {
                setApiBaseUrl("http://host.docker.internal:11434/v1");
                setApiModelInput("qwen2.5-coder:7b");
                setApiKeyInput("ollama");
              }}
            >
              Ollama / Tự train
            </button>
          </div>
          <input
            type="url"
            value={apiBaseUrl}
            onChange={(e) => setApiBaseUrl(e.target.value)}
            placeholder="Base URL (vd: https://generativelanguage.googleapis.com/v1beta/openai)"
            style={{ padding: "6px 10px", borderRadius: 8, border: "1px solid var(--chat-glass-border)", background: "rgba(0,0,0,0.22)", color: "var(--chat-text)" }}
          />
          <div style={{ display: "flex", gap: 6 }}>
            <input
              type="password"
              value={apiKeyInput}
              onChange={(e) => setApiKeyInput(e.target.value)}
              placeholder="API Key (lưu ở backend)"
              style={{ flex: 1, padding: "6px 10px", borderRadius: 8, border: "1px solid var(--chat-glass-border)", background: "rgba(0,0,0,0.22)", color: "var(--chat-text)" }}
            />
            <input
              type="text"
              value={apiModelInput}
              onChange={(e) => setApiModelInput(e.target.value)}
              placeholder="Model"
              style={{ width: 140, padding: "6px 10px", borderRadius: 8, border: "1px solid var(--chat-glass-border)", background: "rgba(0,0,0,0.22)", color: "var(--chat-text)" }}
            />
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <button type="submit" className="chat-send-btn" disabled={apiBusy} style={{ padding: "6px 12px", flexShrink: 0 }}>
              {apiBusy ? "Đang kiểm tra..." : "Lưu & Kiểm tra"}
            </button>
            {apiMsg && (
              <span style={{ color: apiMsg.ok ? "var(--brand)" : "var(--error)", fontSize: 11.5 }}>{apiMsg.text}</span>
            )}
          </div>
        </form>
      )}

      <div className="chat-body-split">
        <div className="chat-main-col">
          <div ref={scrollRef} className="chat-messages-scroll">
            {messages.length === 0 ? (
              <div style={{ padding: "14px", borderRadius: 14, border: "1px dashed var(--chat-glass-border)", fontSize: 13, color: "var(--chat-muted)" }}>
                {repo
                  ? `Tôi đã sẵn sàng giải đáp về dự án ${repo.owner}/${repo.name} (kiến trúc, chức năng, file, commit) hoặc các câu hỏi lập trình tổng quát.`
                  : "Xin chào! Bạn có thể hỏi tôi kiến thức lập trình tổng quát, hoặc dán link GitHub / .zip ở trang chủ để tôi phân tích toàn bộ dự án."}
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
            placeholder={repo ? `Hỏi về ${repo.name} hoặc câu hỏi chung...` : "Nhập câu hỏi lập trình hoặc chào hỏi..."}
            inputRef={inputRef}
          />
        </div>

        {fullscreen && (
          <EvidencePanel repo={repo} evidence={activeEvidence} onOpenSource={onOpenSource} />
        )}
      </div>
    </section>
  );
}
