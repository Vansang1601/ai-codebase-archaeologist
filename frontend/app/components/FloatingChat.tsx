"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, type AskResult, type SourceLocation, type Repo } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { messageOf } from "./WorkspaceUI";
import Icon from "./Icon";

function sourceUrl(repo: Repo, sha: string, path: string, start?: number | null, end?: number | null) {
  const file = path.split("/").map(encodeURIComponent).join("/");
  const lines = start ? "#L" + start + (end && end > start ? "-L" + end : "") : "";
  return "https://github.com/" + encodeURIComponent(repo.owner) + "/" + encodeURIComponent(repo.name) + "/blob/" + encodeURIComponent(sha) + "/" + file + lines;
}

type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  result?: AskResult;
  timestamp: string;
};

interface FloatingChatProps {
  /** Repository the chat answers about; null when none is available yet. */
  repo: Repo | null;
  /** Other repositories the user can switch to (empty on a results page). */
  repos?: Repo[];
  signedIn?: boolean;
  onSelectRepo?: (id: string) => void;
  isOpen: boolean;
  onOpenSource: (source:SourceLocation)=>void;
  onCitations: (sources:SourceLocation[])=>void;
  onToggle: (open: boolean) => void;
}

export default function FloatingChat({ repo, repos = [], signedIn = false, onSelectRepo, isOpen, onToggle, onOpenSource, onCitations }: FloatingChatProps) {
  const { t, locale } = useI18n();
  const [question, setQuestion] = useState("");
  // Conversations are kept per repository so they survive moving between pages.
  const [threads, setThreads] = useState<Record<string, Message[]>>({});
  const threadKey = repo?.id ?? "";
  const messages = threads[threadKey] ?? [];
  function addMessage(key: string, message: Message) {
    setThreads(prev => ({ ...prev, [key]: [...(prev[key] ?? []), message] }));
  }
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showApiConfig, setShowApiConfig] = useState(false);
  const [llmConnected, setLlmConnected] = useState(false);
  const [llmModelLabel, setLlmModelLabel] = useState("");
  const [apiBaseUrl, setApiBaseUrl] = useState("https://generativelanguage.googleapis.com/v1beta/openai");
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [apiModelInput, setApiModelInput] = useState("gemini-2.5-flash");
  const [apiBusy, setApiBusy] = useState(false);
  const [apiMsg, setApiMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const triggerRef = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);
  const isVi = locale === "vi";
  const shortSha = repo?.snapshot?.commit_sha ? repo.snapshot.commit_sha.slice(0, 7) : "";
  const ready = !!repo?.snapshot;

  // Auto-scroll on new message
  useEffect(() => {
    if (isOpen && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, busy, isOpen]);

  useEffect(() => {
    if (isOpen) {
      inputRef.current?.focus();
      api.llmStatus()
        .then((s) => {
          setLlmConnected(s.configured);
          setLlmModelLabel(s.model || "");
          if (s.base_url) setApiBaseUrl(s.base_url);
          if (s.model) setApiModelInput(s.model);
        })
        .catch(() => {});
    } else if (wasOpen.current) triggerRef.current?.focus();
    wasOpen.current = isOpen;
  }, [isOpen]);

  async function saveApiConfig(e: FormEvent) {
    e.preventDefault();
    if (apiBusy) return;
    setApiBusy(true);
    setApiMsg(null);
    try {
      const res = await api.configureLlm({
        base_url: apiBaseUrl.trim(),
        api_key: apiKeyInput.trim(),
        model: apiModelInput.trim(),
        test: true,
      });
      setLlmConnected(true);
      setLlmModelLabel(res.model);
      setApiKeyInput("");
      setApiMsg({
        ok: true,
        text: isVi ? `Kết nối API thành công (${res.model})!` : `Connected to ${res.model}!`,
      });
    } catch (err) {
      setLlmConnected(false);
      setApiMsg({ ok: false, text: messageOf(err, locale) });
    } finally {
      setApiBusy(false);
    }
  }

  useEffect(() => {
    if (!isOpen) return;
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") onToggle(false);
    }
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [isOpen, onToggle]);

  useEffect(() => {
    function onExternalAsk(ev: Event) {
      const custom = ev as CustomEvent<{ repoId?: string; prompt?: string }>;
      const prompt = custom.detail?.prompt;
      if (!prompt || !repo || !ready) return;
      if (custom.detail?.repoId && custom.detail.repoId !== repo.id) return;
      onToggle(true);
      void handleSend(prompt);
    }
    window.addEventListener("archaeologist:ask", onExternalAsk);
    return () => window.removeEventListener("archaeologist:ask", onExternalAsk);
  });

  async function handleSend(qText?: string) {
    const textToSend = (qText || question).trim();
    if (!repo || !ready || busy || textToSend.length < 2) return;
    const target = repo;

    const userMsg: Message = {
      id: "u-" + Date.now(),
      role: "user",
      content: textToSend,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };

    const history = messages.slice(-6).map((m) => ({
      role: m.role,
      content: m.content,
    }));

    addMessage(target.id, userMsg);
    setQuestion("");
    setBusy(true);
    setError("");

    try {
      const res = await api.ask(target.id, textToSend, history);
      onCitations(res.evidence);
      const assistantMsg: Message = {
        id: "a-" + Date.now(),
        role: "assistant",
        content: res.answer,
        result: res,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };
      addMessage(target.id, assistantMsg);
    } catch (err) {
      setError(messageOf(err, locale));
      setQuestion(textToSend);
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void handleSend();
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void handleSend();
    }
  }

  const quickPrompts = isVi
    ? [
        "Kiến trúc tổng thể và các module chính?",
        "Luồng xác thực và an ninh dữ liệu?",
        "Những hàm có nguy cơ ảnh hưởng lớn khi sửa?",
        "Phát hiện điểm nghẽn nợ kỹ thuật cần tối ưu?",
      ]
    : [
        "What is the overall architecture and data flow?",
        "How are authentication and security handled?",
        "Which modules have the largest blast radius?",
        "What are the main technical debt hotspots?",
      ];

  return (
    <div className="floating-chat-container">
      {/* Floating Trigger Button – redesigned AI chatbot icon */}
      {!isOpen && (
        <button
          type="button"
          className="floating-chat-trigger"
          ref={triggerRef}
          aria-haspopup="dialog"
          aria-label={isVi ? "Mở AI tra cứu mã nguồn" : "Open AI code assistant"}
          title={isVi ? "AI Giám định mã nguồn" : "AI Code Inspector"}
          onClick={() => onToggle(true)}
        >
          {/* Layered: hexagon chip + robot face */}
          <svg width="26" height="26" viewBox="0 0 26 26" fill="none" aria-hidden="true">
            {/* Hexagon chip body */}
            <polygon points="13,2 22.5,7 22.5,19 13,24 3.5,19 3.5,7" fill="var(--brand)" opacity=".18" />
            <polygon points="13,2 22.5,7 22.5,19 13,24 3.5,19 3.5,7" fill="none" stroke="var(--brand)" strokeWidth="1.4" />
            {/* Eyes */}
            <rect x="8.5" y="10" width="3" height="3" rx="1" fill="var(--brand)" />
            <rect x="14.5" y="10" width="3" height="3" rx="1" fill="var(--brand)" />
            {/* Mouth / data bar */}
            <rect x="9" y="15" width="8" height="1.6" rx="0.8" fill="var(--brand)" opacity=".7" />
            {/* Antenna */}
            <line x1="13" y1="2" x2="13" y2="5.5" stroke="var(--brand)" strokeWidth="1.5" strokeLinecap="round" />
            <circle cx="13" cy="1.2" r="1.1" fill="var(--brand)" />
          </svg>
        </button>
      )}

      {/* Floating Chat Box Window */}
      {isOpen && (
        <div className="floating-chat-box" role="dialog" aria-modal="false" aria-label={isVi ? "AI Giám định mã nguồn" : "AI Code Inspector"}>
          {/* Header */}
          <div className="chat-box-header">
            <div className="chat-header-title">
              <span className="chat-status-dot" aria-hidden="true" />
              <strong>{isVi ? "Trợ lý AI Codebase" : "AI Codebase Assistant"}</strong>
              {llmConnected ? (
                <span className="chat-sha-badge" title={llmModelLabel}>{llmModelLabel || "API ON"}</span>
              ) : shortSha ? (
                <span className="chat-sha-badge">SHA: {shortSha}</span>
              ) : null}
            </div>
            <div className="chat-header-actions">
              <button
                type="button"
                className="chat-icon-btn"
                onClick={() => { setShowApiConfig((v) => !v); setApiMsg(null); }}
                title={isVi ? "Kết nối API cho Chatbox" : "Configure Chatbox API"}
              >
                <Icon name="key" size={14} />
              </button>
              {messages.length > 0 && (
                <button
                  type="button"
                  className="chat-icon-btn"
                  disabled={busy} onClick={() => { setThreads(prev => ({ ...prev, [threadKey]: [] })); onCitations([]); setError(""); }}
                  title={isVi ? "Xoá đoạn hội thoại" : "Clear conversation"}
                >
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <polyline points="3 6 5 6 21 6" />
                    <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                  </svg>
                </button>
              )}
              <button
                type="button"
                className="chat-icon-btn"
                onClick={() => onToggle(false)}
                title={isVi ? "Thu nhỏ chatbox" : "Minimize chat"}
              >
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            </div>
          </div>

          {showApiConfig && (
            <form onSubmit={saveApiConfig} className="chat-api-panel">
              <div className="chat-api-head">
                <strong>{isVi ? "Kết nối API cho Chatbox AI" : "Chatbox LLM API Connection"}</strong>
                <div className="chat-api-presets">
                  <button type="button" onClick={() => { setApiBaseUrl("https://generativelanguage.googleapis.com/v1beta/openai"); setApiModelInput("gemini-2.5-flash"); }}>Gemini</button>
                  <button type="button" onClick={() => { setApiBaseUrl("https://api.openai.com/v1"); setApiModelInput("gpt-4o-mini"); }}>OpenAI</button>
                  <button type="button" onClick={() => { setApiBaseUrl("http://host.docker.internal:11434/v1"); setApiModelInput("qwen2.5-coder:7b"); }}>Local/Ollama</button>
                </div>
              </div>
              <input
                type="url"
                required
                placeholder="Base URL"
                value={apiBaseUrl}
                onChange={(e) => setApiBaseUrl(e.target.value)}
              />
              <input
                type="password"
                required
                placeholder={isVi ? "Dán API Key (AIza... hoặc sk-...)" : "Paste API Key"}
                value={apiKeyInput}
                onChange={(e) => setApiKeyInput(e.target.value)}
              />
              <div className="chat-api-row">
                <input
                  type="text"
                  required
                  placeholder="Model (vd: gemini-2.5-flash)"
                  value={apiModelInput}
                  onChange={(e) => setApiModelInput(e.target.value)}
                />
                <button type="submit" className="primary" disabled={apiBusy}>
                  {apiBusy ? <span className="spinner" /> : (isVi ? "Kết nối" : "Connect")}
                </button>
              </div>
              {apiMsg && (
                <p className={apiMsg.ok ? "notice" : "notice error"} style={{ margin: 0, fontSize: 12 }}>
                  {apiMsg.text}
                </p>
              )}
            </form>
          )}

          {repo && (
            <div className="chat-repo-bar">
              {repos.length > 1 ? (
                <select
                  aria-label={isVi ? "Chọn kho mã để hỏi đáp" : "Choose a repository to ask about"}
                  value={repo.id}
                  onChange={(e) => { setError(""); onSelectRepo?.(e.target.value); }}
                  disabled={busy}
                >
                  {repos.map(r => <option key={r.id} value={r.id}>{r.owner} / {r.name}</option>)}
                </select>
              ) : (
                <span className="chat-repo-name">{repo.owner} / {repo.name}</span>
              )}
            </div>
          )}

          {/* Messages Stream */}
          <div className="chat-box-body" ref={scrollRef} role="log" aria-live="polite">
            {!ready && (
              <div className="chat-welcome">
                <h3>{isVi ? "Chưa có kho mã để hỏi đáp" : "No repository to ask about yet"}</h3>
                <p>{isVi
                  ? "Hãy phân tích một kho GitHub ở Trang chủ, sau đó quay lại đây để hỏi về tệp, hàm và lịch sử thay đổi."
                  : "Analyze a GitHub repository from the home page, then come back here to ask about its files, functions and history."}</p>
                {!signedIn && <p>{isVi ? "Đăng nhập để chọn lại các kho đã phân tích trước đó." : "Sign in to pick from repositories you analyzed before."}</p>}
                <Link className="text-action" href="/#analyze" onClick={() => onToggle(false)}>{isVi ? "Phân tích một kho mã" : "Analyze a repository"}</Link>
              </div>
            )}
            {ready && messages.length === 0 && (
              <div className="chat-welcome">
                <h3>{isVi ? "Bạn muốn tìm hiểu phần nào?" : "What would you like to trace?"}</h3>
                <p>{isVi ? "Hỏi về tệp hoặc hàm trong phiên bản này. Mở trích dẫn để đọc các dòng mã liên quan." : "Ask about a file or function in this snapshot. Open a citation to read the relevant lines."}</p>
                <div className="quick-prompts">
                  <small>{isVi ? "Gợi ý câu hỏi nhanh:" : "Suggested questions:"}</small>
                  <div className="prompts-list">
                    {quickPrompts.map((q, idx) => (
                      <button
                        key={idx}
                        type="button"
                        className="prompt-chip"
                        onClick={() => void handleSend(q)}
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {messages.map((m) => (
              <div key={m.id} className={`chat-message ${m.role}`}>
                <div className="message-content">
                  {m.role === "user" ? (
                    <div className="user-bubble">{m.content}</div>
                  ) : (
                    <div className="assistant-bubble">
                      {m.result && (
                        <div className={`grounded-badge ${m.result.grounded ? "grounded" : "ungrounded"}`}>
                          <span className="dot" />
                          <span>{m.result.grounded ? (isVi ? "Đã đối chiếu mã nguồn" : "Grounded Evidence") : (isVi ? "Cần kiểm tra / AI chưa khả dụng" : "Review required / AI unavailable")}</span>
                        </div>
                      )}
                      <div className="answer-text">{m.content}</div>

                      {m.result?.warnings && m.result.warnings.length > 0 && (
                        <div className="chat-warnings">
                          {m.result.warnings.map((w, idx) => (
                            <div key={idx} className="warning-item">
                              <Icon name="shieldAlert" size={14}/> {w}
                            </div>
                          ))}
                        </div>
                      )}

                      {m.result?.evidence && m.result.evidence.length > 0 && (
                        <div className="chat-evidence">
                          <span className="evidence-title">
                            {isVi ? "Dẫn chứng trích dẫn (" + m.result.evidence.length + "):" : "Evidence sources (" + m.result.evidence.length + "):"}
                          </span>
                          <div className="evidence-chips">
                            {m.result.evidence.map((ev, idx) => (
                              <div key={idx} className="citation-row">
                                <button className="evidence-chip" onClick={()=>onOpenSource(ev)} title={isVi ? "Mở dòng mã được trích dẫn" : "Open cited source lines"}>
                                  <span className="ev-idx">[E{idx+1}]</span><span className="ev-path">{ev.path}</span>
                                  <span className="ev-lines">L{ev.line_start}–{ev.line_end}</span>
                                  <span className="ev-score">{ev.commit_sha.slice(0,7)} · {t.scoreLabel} {ev.score.toFixed(2)}</span>
                                </button>
                                <a href={repo ? sourceUrl(repo,ev.commit_sha,ev.path,ev.line_start,ev.line_end) : undefined} target="_blank" rel="noreferrer" aria-label={"GitHub · "+ev.path}>GitHub ↗</a>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                  <span className="message-time">{m.timestamp}</span>
                </div>
              </div>
            ))}

            {busy && (
              <div className="chat-message assistant">
                <div className="assistant-bubble loading">
                  <div className="typing-indicator">
                    <span />
                    <span />
                    <span />
                  </div>
                  <span className="loading-label">
                    {isVi ? "Đang truy xuất mã nguồn & trích dẫn..." : "Retrieving grounded evidence..."}
                  </span>
                </div>
              </div>
            )}

            {error && (
              <div className="chat-error-notice" role="alert">
                <span>{error}</span>
                <button type="button" aria-label={isVi ? "Đóng thông báo" : "Dismiss error"} onClick={() => setError("")}>
                  ✕
                </button>
              </div>
            )}
          </div>

          {/* Footer / Input */}
          <form onSubmit={onSubmit} className="chat-box-footer">
            <div className="chat-input-wrapper">
              <textarea
                ref={inputRef}
                aria-label={t.askPromptLabel}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={isVi ? "Đặt câu hỏi về codebase (Enter để gửi)..." : "Ask about this codebase (Enter to send)..."}
                rows={1}
                maxLength={2000}
                readOnly={busy || !ready}
                disabled={!ready}
              />
              <button
                type="submit"
                className="chat-send-btn"
                disabled={busy || !ready || question.trim().length < 2}
                aria-label={isVi ? "Gửi câu hỏi" : "Send question"}
              >
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="22" y1="2" x2="11" y2="13" />
                  <polygon points="22 2 15 22 11 13 2 9 22 2" />
                </svg>
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
