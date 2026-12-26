"use client";
import ArchieMascot from "./ArchieMascot";
import { readChatEvents } from "../../../lib/chatStream";
import { automaticNavigation, chatNavigation, type ChatNavigation } from "../../../lib/chatNavigation";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, getToken, type EvidenceItem, type Repo, type SourceLocation } from "../../../lib/api";
import { useI18n } from "../../../lib/i18n";
import { messageOf } from "../WorkspaceUI";
import type { OrbState } from "./AIOrb";
import ChatWindow, { type ChatSessionItem } from "./ChatWindow";
import type { ChatBubbleMsg } from "./MessageBubble";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";


function chatAccount(): string {
  try {
    const session=getToken();
    if (session?.startsWith("cookie:")) return session.slice(7);
    const encoded = session?.split(".")[1];
    if (!encoded) return "";
    const claims = JSON.parse(atob(encoded.replaceAll("-", "+").replaceAll("_", "/")));
    return typeof claims.sub === "string" ? claims.sub : "";
  } catch {
    return "";
  }
}

interface ChatWidgetProps {
  repo: Repo | null;
  source?: SourceLocation | null;
  repos?: Repo[];
  signedIn?: boolean;
  onSelectRepo?: (id: string) => void;
  isOpen: boolean;
  onOpenSource: (source: SourceLocation) => void;
  onNavigate?: (action: ChatNavigation) => void;
  onCitations: (sources: SourceLocation[]) => void;
  onToggle: (open: boolean) => void;
  queuedPrompt?: { id: number; text: string } | null;
  onConsumePrompt?: () => void;
}

export default function ChatWidget({
  repo,
  source,
  isOpen,
  onToggle,
  onOpenSource,
  onNavigate,
  onCitations,
  queuedPrompt,
  onConsumePrompt,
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

  const hasSent = useRef(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  // undefined follows an actual code highlight (selected_text), null explicitly releases the selection.
  const [pinned, setPinned] = useState<SourceLocation | null | undefined>(undefined);
  const currentSource = pinned === undefined ? (source?.path && source?.line_start && source?.selected_text ? source : null) : pinned;
  const live = useRef({ isOpen, activeSessionId, onNavigate });
  useEffect(() => {
    live.current = { isOpen, activeSessionId, onNavigate };
  }, [isOpen, activeSessionId, onNavigate]);
  useEffect(() => {
    setPinned(undefined);
  }, [source?.path, source?.commit_sha, source?.line_start, source?.line_end, activeSessionId, projectKey]);
  useEffect(() => () => { abortRef.current?.abort(); }, [projectKey, repo?.snapshot?.commit_sha]);

  const version = repo?.snapshot?.commit_sha;
  const [refresh,setRefresh]=useState(0);
  const launcher=useRef<HTMLButtonElement>(null);
  const wasOpen=useRef(false);
  useEffect(()=>{
    if(wasOpen.current&&!isOpen)launcher.current?.focus();
    wasOpen.current=isOpen;
  },[isOpen]);
  useEffect(()=>{
    if(!window.BroadcastChannel)return;
    const channel=new BroadcastChannel("arch-chat-changed");
    channel.onmessage=()=>{abortRef.current?.abort();setRefresh(n=>n+1)};
    return ()=>channel.close();
  },[]);
  function notifyTabs(){
    if(!window.BroadcastChannel)return;
    const channel=new BroadcastChannel("arch-chat-changed");channel.postMessage("reload");channel.close();
  }
  const [scope, setScope] = useState("");
  const drafts = useRef(new Map<string, string>());
  const [workspaceError, setWorkspaceError] = useState("");

  useEffect(() => {
    let active = true;
    const account = window.location.pathname==="/login"?"":chatAccount();
    const storageKey = account && "archie:history:" + account + ":" + projectKey + ":" + (version ?? "current");
    hasSent.current = false;
    drafts.current.clear();
    function restore(entries: ChatSessionItem[]) {
      setSessions(entries);
      setActiveSessionId(entries[0]?.id ?? crypto.randomUUID());
      setMessages(entries[0]?.messages ?? []);
      setQuestion("");
      setScope(storageKey || "");
    }

    restore([]);
    if (account) {
      api.chatHistory(projectKey, version).then(({ messages: saved }) => {
        if (!active || hasSent.current || saved.length === 0) return;
        const groups = new Map<string, ChatSessionItem>();
        for (const { id, role, content, evidence, session_id, created_at, title,provenance } of saved) {
          if (!session_id || !created_at) continue;
          const key = session_id || "legacy";
          const entry = groups.get(key) ?? {
            id: key, title: title || content.slice(0, 64),
            updatedAt: created_at ? new Date(created_at).toLocaleString("vi-VN") : "",
            messages: [],
          };
          if (created_at) entry.updatedAt = new Date(created_at).toLocaleString("vi-VN",{day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"});
          entry.messages.push({ id, role, content, evidence,provenance,timestamp:created_at||undefined });
          groups.set(key, entry);
        }
        if (groups.size) restore([...groups.values()].reverse());
      }, () => {if(active)setWorkspaceError("Không tải được lịch sử. Vui lòng thử lại.");});
    }
    return () => { active = false; };
  }, [projectKey, version,refresh]);

  useEffect(() => {
    if (!queuedPrompt?.text) return;
    setQuestion(queuedPrompt.text);
    onConsumePrompt?.();
    requestAnimationFrame(() => inputRef.current?.focus());
  }, [queuedPrompt, onConsumePrompt]);

  useEffect(() => {
    const complete = messages.filter((m) => !m.streaming);
    if (!activeSessionId || !complete.length) return;
    const firstUser = complete.find((m) => m.role === "user");
    const title = (firstUser?.content || (locale === "vi" ? "Đoạn chat mới" : "New chat")).slice(0, 64);
    const updatedAt = new Date().toLocaleString(locale === "vi" ? "vi-VN" : "en-US", {day:"2-digit",month:"2-digit",year:"numeric", hour: "2-digit", minute: "2-digit" });
    setSessions((prev) => {
      const old = prev.find(s=>s.id===activeSessionId);
      const updated = { id: activeSessionId, title:old?.title || title, updatedAt:old?.messages.at(-1)?.id===complete.at(-1)?.id?old!.updatedAt:updatedAt, messages:complete };
      return [updated, ...prev.filter((item) => item.id !== activeSessionId)].slice(0, 100);
    });
  }, [messages, activeSessionId, locale]);

  const handleNewSession = useCallback(() => {
    if (busy) return;
    hasSent.current = true;
    drafts.current.set(activeSessionId, question);
    setActiveSessionId(crypto.randomUUID());
    setMessages([]);
    setQuestion("");
  }, [activeSessionId, busy, question]);

  const handleSelectSession = useCallback((id: string) => {
    if (busy || id === activeSessionId) return;
    const item = sessions.find((session) => session.id === id);
    if (!item) return;
    hasSent.current = true;
    drafts.current.set(activeSessionId, question);
    setActiveSessionId(id);
    setQuestion(drafts.current.get(id) ?? "");
    setMessages(item.messages);
  }, [activeSessionId, busy, question, sessions]);

  async function handleDeleteSession(id: string) {
    if (busy || id==="legacy") return;
    try {
      if (scope) await api.clearChatHistory(projectKey, version, id);
      notifyTabs();
      drafts.current.delete(id);
      const remaining = sessions.filter((item) => item.id !== id);
      setSessions(remaining);
      if (id === activeSessionId) {
        setActiveSessionId(remaining[0]?.id ?? crypto.randomUUID());
        setMessages(remaining[0]?.messages ?? []);
        setQuestion(remaining[0] ? drafts.current.get(remaining[0].id) ?? "" : "");
      }
    } catch (cause) {
      setWorkspaceError(messageOf(cause, locale));
    }
  }

  useEffect(() => {
    if (isOpen) inputRef.current?.focus();
  }, [isOpen]);

  useEffect(() => {
    const el = scrollRef.current;
    if (isOpen && el && stickToBottom.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages, isOpen]);

  const handleMessagesScroll = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return;
    stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 72;
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    function onEsc(ev: KeyboardEvent) {
      if (ev.key === "Escape") onToggle(false);
    }
    document.addEventListener("keydown", onEsc);
    return () => document.removeEventListener("keydown", onEsc);
  }, [isOpen, onToggle]);

  const sendMessage = useCallback(
    async (overrideText?: string, selected?: SourceLocation, allowMove = true, regenerateFrom?: number) => {
      const text = (overrideText ?? question).trim();
      if (!text || busy || abortRef.current) return;
      hasSent.current = true;
      stickToBottom.current = true;
      setWorkspaceError("");
      if (selected) setPinned(selected);
      const focus = selected ?? currentSource;
      const sha = focus?.commit_sha ?? repo?.snapshot?.commit_sha;
      const at = window.location.href;
      let moved = false;

      const userId = "u-" + Date.now();
      const assistantId = "a-" + Date.now();
      const prior = regenerateFrom === undefined ? messages : messages.slice(0, regenerateFrom);
      const historySnapshot = prior.slice(-6).filter((m) => m.content.trim())
        .map((m) => ({ role: m.role, content: m.content.slice(0, 4000) }));

      setMessages([
        ...prior,
        { id: userId,timestamp:new Date().toISOString(), role: "user", content: text, source: focus },
        { id: assistantId,timestamp:new Date().toISOString(), role: "assistant", content: "", streaming: true },
      ]);
      if (!overrideText) setQuestion("");
      setBusy(true);
      setOrbState("thinking");
      setStatusText(locale === "vi" ? "Đang xử lý câu hỏi…" : "Processing your question…");

      const ctrl = new AbortController();
      abortRef.current = ctrl;
      let timedOut = false;
      const timer = window.setTimeout(() => {
        if (!ctrl.signal.aborted) { timedOut = true; ctrl.abort(); }
      }, 240_000);

      let ended = false;
      try {
        const supportOnly=window.location.pathname==="/login";
        const token = supportOnly?null:getToken();
        const res = await fetch(`${API_BASE}/api/chat`, {
          method: "POST",credentials:supportOnly?"omit":"same-origin",
          headers: {
            "Content-Type": "application/json",
            ...(token && !token.startsWith("cookie:") ? { Authorization: `Bearer ${token}` } : {}),
          },
          body: JSON.stringify({
            mode:supportOnly?"web":"auto",
            project_id: repo?.id ?? null,
            session_id: activeSessionId || undefined,
            message: text,
            stream: true,
            history: historySnapshot,
            locale,
            commit_sha: sha,
            source_path: focus?.path,
            selection: focus?.line_start ? {
              path: focus.path,
              line_start: focus.line_start,
              line_end: focus.line_end ?? focus.line_start,
              selected_text:focus.selected_text,start_column:focus.start_column,end_column:focus.end_column,
            } : undefined,
          }),
          signal: ctrl.signal,
        });

        if (!res.ok || !res.body) {
          if (res.status === 503) throw new Error(locale === "vi"
            ? "AI chưa sẵn sàng. Kiểm tra kết nối mô hình hoặc thử lại sau."
            : "AI is unavailable. Check the model connection or try again later.");
          throw new Error(`Lỗi máy chủ (${res.status})`);
        }

        for await (const { type: currentEvent, data } of readChatEvents(res.body)) {
          if (ctrl.signal.aborted) throw new DOMException("Stopped", "AbortError");
          if (data.commit_sha && data.commit_sha !== sha)
            throw new Error(locale === "vi" ? "Phiên bản mã nguồn đã thay đổi." : "Source revision changed.");
          const patch = (data.patch as { patch?: unknown } | undefined)?.patch;
          if (currentEvent === "status") {
            setStatusText(typeof data.message === "string" ? data.message : "");
          } else if (currentEvent === "evidence") {
            const evs: EvidenceItem[] = Array.isArray(data.evidence) ? data.evidence : [];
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
            setStatusText(locale === "vi" ? "Đang trả lời…" : "Responding…");
            const delta = typeof data.text === "string" ? data.text : "";
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, content: m.content + delta } : m
              )
            );
          } else if (currentEvent === "done") {
            ended = true;
            const action = data.navigation_action as Record<string,unknown> | undefined;
            const extra: ChatNavigation | undefined =
              data.intent === "website" && repo?.id && sha && action?.kind === "page" &&
              action.repository_id === repo.id && action.commit_sha === sha &&
              (action.target==="reading" || action.target==="architecture" || action.target==="handoff" || action.target==="history_back")
                ? {kind:"page", repositoryId:repo.id,
                   ...(action.target==="history_back" ? { actionTarget: "history_back" } : { tab: action.target as "reading" | "architecture" | "handoff" }),
                   href:"/repos/"+encodeURIComponent(repo.id)+"?tab="+(action.target==="history_back"?"code":action.target)}
                : undefined;
            const move = automaticNavigation(data, repo?.id, sha) ?? (data.auto_navigate === true ? extra : undefined);
            const note = data.partial_selection ? (locale === "vi"
              ? "\n\n*Đoạn chọn dài. Chỉ các dòng trong trích dẫn đã được gửi cho AI.*"
              : "\n\n*Only the cited excerpt of your selection was sent to AI.*") : "";
            const serverProv = typeof data.provenance === "string" ? data.provenance : undefined;
            const prov = serverProv || (data.warning || data.mode==="static" || data.intent==="website"?"static":data.grounded?"grounded":"unverified");
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? { ...m, content: (typeof data.answer === "string" ? data.answer : m.content) + note,
                      patch: typeof patch === "string" ? patch : undefined,
                      provenance: prov,
                      navigation: extra ?? chatNavigation(data.navigation_action, repo?.id),
                      streaming: false }
                  : m
              )
            );
            if (allowMove && move && !moved && live.current.isOpen && window.location.href === at &&
                activeSessionId === live.current.activeSessionId && abortRef.current === ctrl) {
              moved = true;
              live.current.onNavigate?.(move);
            }
          } else if (currentEvent === "error") {
            ended = true;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? { ...m, content: `⚠️ ${typeof data.message === "string" ? data.message : "Không thể kết nối AI."}`, streaming: false }
                  : m
              )
            );
          }
        }
        if (!ended) throw new Error(locale === "vi" ? "Kết nối kết thúc trước khi có câu trả lời đầy đủ." : "The connection ended before the reply was complete.");
      } catch (err: any) {
        const aborted = ctrl.signal.aborted || err?.name === "AbortError";
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: timedOut ? (locale === "vi" ? "Archie đã hết thời gian chờ. Hãy thử lại với câu hỏi ngắn hơn." : "Archie timed out. Try a shorter question.") : aborted
                    ? (m.content + (locale === "vi" ? "\n\nĐã dừng." : "\n\nStopped."))
                    : `⚠️ ${messageOf(err, locale)}`,
                  streaming: false,
                }
              : m
          )
        );
      } finally {
        window.clearTimeout(timer);
        abortRef.current = null;
        setBusy(false);
        setOrbState("idle");
        setStatusText("");
      }
    },
    [activeSessionId, busy, currentSource, locale, messages, onCitations, question, repo?.id, repo?.snapshot?.commit_sha]
  );

  function handleStop() {
    abortRef.current?.abort();
  }

  function handleRegenerate() {
    const index = messages.findLastIndex((m) => m.role === "user");
    const lastUser = messages[index];
    if (lastUser) void sendMessage(lastUser.content, lastUser.source ?? undefined, false, index);
  }

  async function handleClearHistory(all=false) {
    try {
      if(scope) {if(all)await api.clearAllChats();else await api.clearChatHistory(projectKey,version);notifyTabs()}
      hasSent.current = true;
      drafts.current.clear();
      setSessions([]);
      setMessages([]);
      setQuestion("");
      setActiveSessionId(crypto.randomUUID());
    } catch (cause) {
      setWorkspaceError(messageOf(cause, locale));
    }
  }

  // Lắng nghe sự kiện hỏi nhanh từ các component khác
  useEffect(() => {
    function onExternalAsk(ev: Event) {
      const custom = ev as CustomEvent<{ prompt?: string; draft?:string; repoId?:string; selected?: SourceLocation }>;
      const {draft,repoId,selected}=custom.detail;
      if (selected && (repoId!==repo?.id || selected.commit_sha!==repo?.snapshot?.commit_sha)) return;
      if (draft!==undefined && selected) {
        onToggle(true);setFullscreen(false);setPinned(selected);setQuestion(draft);
        requestAnimationFrame(()=>inputRef.current?.focus());
        return;
      }
      if (!custom.detail?.prompt) return;
      onToggle(true);
      void sendMessage(custom.detail.prompt, custom.detail.selected, false);
    }
    window.addEventListener("archaeologist:ask", onExternalAsk);
    return () => window.removeEventListener("archaeologist:ask", onExternalAsk);
  }, [onToggle, sendMessage, repo]);

  const latestEvidence =
    [...messages].reverse().find((m) => m.evidence && m.evidence.length > 0)?.evidence ?? [];

  if (!isOpen) {
    return (
      <button
        type="button"
        ref={launcher} className="chat-orb-trigger"
        onClick={() => onToggle(true)}
        aria-label={locale === "vi" ? "Mở trò chuyện với Archie" : "Open Archie"}
        title={locale === "vi" ? "Archie" : "Archie"}
      >
        <ArchieMascot size={64} />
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
      onRenameSession={async (id)=>{
        const title=window.prompt(locale==="vi"?"Đổi tên hội thoại":"Rename conversation",sessions.find(item=>item.id===id)?.title)?.trim();
        if(!title || title.length>120 || busy) return;
        try {
          if(scope) await api.renameSession(projectKey,version,id,title);
          notifyTabs();setSessions(prev=>prev.map(item=>item.id===id?{...item,title}:item));
        } catch(cause) { setWorkspaceError(messageOf(cause,locale)); }
      }}
      onDeleteSession={handleDeleteSession}
      orbState={orbState}
      statusText={workspaceError || statusText}
      fullscreen={fullscreen}
      onToggleFullscreen={() => setFullscreen((f) => !f)}
      accountHistory={!!scope} onClearHistory={handleClearHistory}
      onClose={() => onToggle(false)}
      question={question}
      setQuestion={setQuestion}
      onSend={sendMessage}
      onStop={handleStop}
      onRegenerate={handleRegenerate}
      busy={busy}
      focus={currentSource}
      clearFocus={() => setPinned(null)}
      activeEvidence={latestEvidence}
      onOpenSource={onOpenSource}
      onNavigate={onNavigate}
      scrollRef={scrollRef}
      onMessagesScroll={handleMessagesScroll}
      inputRef={inputRef}
    />
  );
}
