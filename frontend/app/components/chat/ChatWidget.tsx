"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, getToken, type EvidenceItem, type Repo, type SourceLocation } from "../../../lib/api";
import { useI18n } from "../../../lib/i18n";
import { messageOf } from "../WorkspaceUI";
import type { OrbState } from "./AIOrb";
import ChatFace from "./ChatFace";
import ChatWindow, { type ChatSessionItem } from "./ChatWindow";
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
  const [sessions, setSessions] = useState<ChatSessionItem[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string>("");
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [orbState, setOrbState] = useState<OrbState>("idle");
  const [statusText, setStatusText] = useState("");
  const [fullscreen, setFullscreen] = useState(false);

  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  // Tải danh sách lịch sử các đoạn chat từ localStorage + PostgreSQL theo từng dự án
  useEffect(() => {
    let alive = true;
    const sessionsKey = `archaeologist_chat_sessions_${projectKey}`;
    const legacyKey = `archaeologist_chat_${projectKey}`;
    let loadedSessions: ChatSessionItem[] = [];
    try {
      const raw = localStorage.getItem(sessionsKey);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) loadedSessions = parsed;
      } else {
        const legacy = localStorage.getItem(legacyKey);
        if (legacy) {
          const parsedLegacy = JSON.parse(legacy);
          if (Array.isArray(parsedLegacy) && parsedLegacy.length > 0) {
            const firstUser = parsedLegacy.find((m: ChatBubbleMsg) => m.role === "user");
            loadedSessions = [
              {
                id: `sess-${Date.now()}`,
                title: (firstUser?.content || "Đoạn chat trước").slice(0, 60),
                updatedAt: new Date().toLocaleTimeString(locale === "vi" ? "vi-VN" : "en-US", { hour: "2-digit", minute: "2-digit" }),
                messages: parsedLegacy,
              },
            ];
          }
        }
      }
    } catch {}

    if (loadedSessions.length > 0) {
      setSessions(loadedSessions);
      setActiveSessionId(loadedSessions[0].id);
      setMessages(loadedSessions[0].messages);
    } else {
      const freshId = `sess-${Date.now()}`;
      setSessions([]);
      setActiveSessionId(freshId);
      setMessages([]);
    }

    api
      .chatHistory(projectKey)
      .then((res) => {
        if (!alive) return;
        const dbMsgs = (res.messages || []).map((m) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          evidence: m.evidence || [],
        }));
        if (dbMsgs.length > 0 && loadedSessions.length === 0) {
          const firstUser = dbMsgs.find((m) => m.role === "user");
          const sItem: ChatSessionItem = {
            id: `db-${projectKey}`,
            title: (firstUser?.content || "Lịch sử hội thoại").slice(0, 60),
            updatedAt: new Date().toLocaleTimeString(locale === "vi" ? "vi-VN" : "en-US", { hour: "2-digit", minute: "2-digit" }),
            messages: dbMsgs,
          };
          setSessions([sItem]);
          setActiveSessionId(sItem.id);
          setMessages(dbMsgs);
        }
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [projectKey, locale]);

  useEffect(() => {
    if (!activeSessionId || messages.length === 0) return;
    const sessionsKey = `archaeologist_chat_sessions_${projectKey}`;
    const firstUser = messages.find((m) => m.role === "user");
    const title = (firstUser?.content || (locale === "vi" ? "Đoạn chat mới" : "New chat")).slice(0, 64);
    const nowStr = new Date().toLocaleTimeString(locale === "vi" ? "vi-VN" : "en-US", { hour: "2-digit", minute: "2-digit" });
    setSessions((prev) => {
      const idx = prev.findIndex((s) => s.id === activeSessionId);
      const updatedItem: ChatSessionItem = {
        id: activeSessionId,
        title,
        updatedAt: nowStr,
        messages: messages.slice(-40),
      };
      const next = idx >= 0 ? [updatedItem, ...prev.filter((s) => s.id !== activeSessionId)] : [updatedItem, ...prev];
      const trimmed = next.slice(0, 20);
      try {
        localStorage.setItem(sessionsKey, JSON.stringify(trimmed));
      } catch {}
      return trimmed;
    });
  }, [messages, activeSessionId, projectKey, locale]);

  const handleNewSession = useCallback(() => {
    if (busy) return;
    const freshId = `sess-${Date.now()}`;
    setActiveSessionId(freshId);
    setMessages([]);
    setQuestion("");
  }, [busy]);

  const handleSelectSession = useCallback(
    (sid: string) => {
      const found = sessions.find((s) => s.id === sid);
      if (!found) return;
      setActiveSessionId(found.id);
      setMessages(found.messages);
    },
    [sessions]
  );

  const handleDeleteSession = useCallback(
    (sid: string) => {
      const sessionsKey = `archaeologist_chat_sessions_${projectKey}`;
      setSessions((prev) => {
        const next = prev.filter((s) => s.id !== sid);
        try {
          localStorage.setItem(sessionsKey, JSON.stringify(next));
        } catch {}
        if (sid === activeSessionId) {
          if (next.length > 0) {
            setActiveSessionId(next[0].id);
            setMessages(next[0].messages);
          } else {
            setActiveSessionId(`sess-${Date.now()}`);
            setMessages([]);
          }
        }
        return next;
      });
    },
    [activeSessionId, projectKey]
  );

  useEffect(() => {
    if (isOpen) inputRef.current?.focus();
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
        aria-label={locale === "vi" ? "Mở trợ lý AI Codebase" : "Open AI Codebase Assistant"}
        title={locale === "vi" ? "Trợ lý AI Codebase" : "AI Codebase Assistant"}
        style={{
          width: 60,
          height: 60,
          padding: 0,
          borderRadius: "50%",
          overflow: "hidden",
          border: "2px solid rgba(46, 229, 157, 0.58)",
          boxShadow: "0 10px 28px rgba(4, 18, 20, 0.65), 0 0 22px rgba(46, 229, 157, 0.34)",
          background: "#061418",
        }}
      >
        <img
          src="/ai-assistant-3d.jpg"
          alt={locale === "vi" ? "Trợ lý AI" : "AI Assistant"}
          style={{ width: "100%", height: "100%", objectFit: "cover", display: "block", transform: "scale(1.12)" }}
        />
      </button>
    );
  }

  return (
    <ChatWindow
      repo={repo}
      messages={messages}
      sessions={sessions}
      activeSessionId={activeSessionId}
      onSelectSession={handleSelectSession}
      onNewSession={handleNewSession}
      onDeleteSession={handleDeleteSession}
      orbState={orbState}
      statusText={statusText}
      fullscreen={fullscreen}
      onToggleFullscreen={() => setFullscreen((f) => !f)}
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
