"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, getToken, type EvidenceItem, type Repo, type SourceLocation } from "../../../lib/api";
import { useI18n } from "../../../lib/i18n";
import { messageOf } from "../WorkspaceUI";
import type { OrbState } from "./AIOrb";
import ChatWindow from "./ChatWindow";
import type { ChatBubbleMsg } from "./MessageBubble";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

interface ChatWidgetProps {
  repo: Repo | null;
  repos?: Repo[];
  signedIn?: boolean;
  onSelectRepo?: (id: string) => void;
  isOpen: boolean;
  onOpenSource: (source: SourceLocation) => void;
  onCitations: (sources: SourceLocation[]) => void;
  onToggle: (open: boolean) => void;
}

export default function ChatWidget({
  repo,
  isOpen,
  onToggle,
  onOpenSource,
  onCitations,
}: ChatWidgetProps) {
  const { locale } = useI18n();
  const projectKey = repo?.id ?? "general";

  const [messages, setMessages] = useState<ChatBubbleMsg[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [orbState, setOrbState] = useState<OrbState>("idle");
  const [statusText, setStatusText] = useState("");
  const [fullscreen, setFullscreen] = useState(false);

  const [showConfig, setShowConfig] = useState(false);
  const [llmConnected, setLlmConnected] = useState(false);
  const [llmModelLabel, setLlmModelLabel] = useState("");
  const [apiBaseUrl, setApiBaseUrl] = useState("https://generativelanguage.googleapis.com/v1beta/openai");
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [apiModelInput, setApiModelInput] = useState("gemini-3.8-flash");
  const [apiBusy, setApiBusy] = useState(false);
  const [apiMsg, setApiMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  // Tải lịch sử hội thoại từ PostgreSQL theo từng dự án
  useEffect(() => {
    let alive = true;
    api
      .chatHistory(projectKey)
      .then((res) => {
        if (!alive) return;
        setMessages(
          (res.messages || []).map((m) => ({
            id: m.id,
            role: m.role,
            content: m.content,
            evidence: m.evidence || [],
          }))
        );
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [projectKey]);

  useEffect(() => {
    if (!isOpen) return;
    inputRef.current?.focus();
    api
      .llmStatus()
      .then((s) => {
        setLlmConnected(s.configured);
        setLlmModelLabel(s.model || "");
        if (s.base_url) setApiBaseUrl(s.base_url);
        if (s.model) setApiModelInput(s.model);
      })
      .catch(() => {});
  }, [isOpen]);

  useEffect(() => {
    if (isOpen && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    function onEsc(ev: KeyboardEvent) {
      if (ev.key === "Escape") onToggle(false);
    }
    document.addEventListener("keydown", onEsc);
    return () => document.removeEventListener("keydown", onEsc);
  }, [isOpen, onToggle]);

  const sendMessage = useCallback(
    async (overrideText?: string) => {
      const text = (overrideText ?? question).trim();
      if (!text || busy) return;

      const userId = "u-" + Date.now();
      const assistantId = "a-" + Date.now();
      const historySnapshot = messages.slice(-6).map((m) => ({ role: m.role, content: m.content }));

      setMessages((prev) => [
        ...prev,
        { id: userId, role: "user", content: text },
        { id: assistantId, role: "assistant", content: "", streaming: true },
      ]);
      if (!overrideText) setQuestion("");
      setBusy(true);
      setOrbState("thinking");
      setStatusText("Đang phân tích câu hỏi...");

      const ctrl = new AbortController();
      abortRef.current = ctrl;

      try {
        const token = getToken();
        const res = await fetch(`${API_BASE}/api/chat`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
          },
          body: JSON.stringify({
            project_id: repo?.id ?? null,
            message: text,
            stream: true,
            history: historySnapshot,
          }),
          signal: ctrl.signal,
        });

        if (!res.ok || !res.body) {
          throw new Error(`Lỗi máy chủ (${res.status})`);
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let currentEvent = "message";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";

          for (const raw of lines) {
            const line = raw.trimEnd();
            if (!line) continue;
            if (line.startsWith("event:")) {
              currentEvent = line.slice(6).trim();
              continue;
            }
            if (!line.startsWith("data:")) continue;
            try {
              const data = JSON.parse(line.slice(5).trim());
              if (currentEvent === "status") {
                setStatusText(data.message || "");
              } else if (currentEvent === "evidence") {
                const evs: EvidenceItem[] = data.evidence || [];
                onCitations(
                  evs.map((e) => ({
                    path: e.path,
                    commit_sha: e.commit_sha,
                    line_start: e.line_start,
                    line_end: e.line_end,
                  }))
                );
                setMessages((prev) =>
                  prev.map((m) => (m.id === assistantId ? { ...m, evidence: evs } : m))
                );
              } else if (currentEvent === "delta") {
                setOrbState("streaming");
                setStatusText("Đang trả lời...");
                const delta = data.text || "";
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === assistantId ? { ...m, content: m.content + delta } : m
                  )
                );
              } else if (currentEvent === "done") {
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === assistantId
                      ? { ...m, content: data.answer || m.content, streaming: false }
                      : m
                  )
                );
              } else if (currentEvent === "error") {
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === assistantId
                      ? { ...m, content: `⚠️ ${data.message || "Không thể kết nối AI."}`, streaming: false }
                      : m
                  )
                );
              }
            } catch {}
          }
        }
      } catch (err: any) {
        const aborted = err?.name === "AbortError";
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: aborted
                    ? (m.content ? m.content + "\n\n*(Đã dừng tạo câu trả lời)*" : "*(Đã dừng)*")
                    : `⚠️ ${messageOf(err, locale)}`,
                  streaming: false,
                }
              : m
          )
        );
      } finally {
        abortRef.current = null;
        setBusy(false);
        setOrbState("idle");
        setStatusText("");
      }
    },
    [busy, locale, messages, onCitations, question, repo?.id]
  );

  function handleStop() {
    abortRef.current?.abort();
  }

  function handleRegenerate() {
    const lastUser = [...messages].reverse().find((m) => m.role === "user");
    if (lastUser) void sendMessage(lastUser.content);
  }

  async function handleClearHistory() {
    try {
      await api.clearChatHistory(projectKey);
      setMessages([]);
    } catch {}
  }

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
      setApiMsg({ ok: true, text: `Kết nối thành công (${res.model})!` });
    } catch (err) {
      setLlmConnected(false);
      setApiMsg({ ok: false, text: messageOf(err, locale) });
    } finally {
      setApiBusy(false);
    }
  }

  // Lắng nghe sự kiện hỏi nhanh từ các component khác
  useEffect(() => {
    function onExternalAsk(ev: Event) {
      const custom = ev as CustomEvent<{ prompt?: string }>;
      if (!custom.detail?.prompt) return;
      onToggle(true);
      void sendMessage(custom.detail.prompt);
    }
    window.addEventListener("archaeologist:ask", onExternalAsk);
    return () => window.removeEventListener("archaeologist:ask", onExternalAsk);
  }, [onToggle, sendMessage]);

  const quickPrompts = repo
    ? [
        "Dự án này làm về gì và gồm các chức năng nào?",
        "Luồng API và cơ sở dữ liệu hoạt động ra sao?",
        "Những tệp nào quan trọng nhất cần đọc trước?",
      ]
    : [
        "Xin chào, bạn giúp được gì cho tôi?",
        "So sánh FastAPI và Express khi làm Backend?",
        "Cách đọc hiểu nhanh một dự án mới nhận?",
      ];

  const latestEvidence =
    [...messages].reverse().find((m) => m.evidence && m.evidence.length > 0)?.evidence ?? [];

  if (!isOpen) {
    return (
      <button
        type="button"
        className="chat-orb-trigger"
        onClick={() => onToggle(true)}
        aria-label="Mở AI Codebase Chatbox"
        title="AI Codebase Chatbox"
      >
        <picture>
          <source media="(prefers-reduced-motion: reduce)" srcSet="/doi-mat-icon-still.png" />
          <img src="/doi-mat-icon.gif" width={42} height={42} alt="" style={{ borderRadius: "50%", display: "block" }} />
        </picture>
        <span className="chat-orb-trigger-label">Hỏi AI</span>
      </button>
    );
  }

  return (
    <ChatWindow
      repo={repo}
      messages={messages}
      orbState={orbState}
      statusText={statusText}
      fullscreen={fullscreen}
      onToggleFullscreen={() => setFullscreen((f) => !f)}
      showConfig={showConfig}
      onToggleConfig={() => setShowConfig((s) => !s)}
      llmConnected={llmConnected}
      llmModelLabel={llmModelLabel}
      apiBaseUrl={apiBaseUrl}
      setApiBaseUrl={setApiBaseUrl}
      apiKeyInput={apiKeyInput}
      setApiKeyInput={setApiKeyInput}
      apiModelInput={apiModelInput}
      setApiModelInput={setApiModelInput}
      apiBusy={apiBusy}
      apiMsg={apiMsg}
      onSaveConfig={saveApiConfig}
      onClearHistory={handleClearHistory}
      onClose={() => onToggle(false)}
      question={question}
      setQuestion={setQuestion}
      onSend={sendMessage}
      onStop={handleStop}
      onRegenerate={handleRegenerate}
      busy={busy}
      quickPrompts={quickPrompts}
      activeEvidence={latestEvidence}
      onOpenSource={onOpenSource}
      scrollRef={scrollRef}
      inputRef={inputRef}
    />
  );
}
