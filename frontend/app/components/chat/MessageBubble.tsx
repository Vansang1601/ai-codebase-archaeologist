"use client";

import { useState, type ReactElement } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import hljs from "highlight.js/lib/core";
import python from "highlight.js/lib/languages/python";
import typescript from "highlight.js/lib/languages/typescript";
import javascript from "highlight.js/lib/languages/javascript";
import sql from "highlight.js/lib/languages/sql";
import xml from "highlight.js/lib/languages/xml";
import java from "highlight.js/lib/languages/java";
import json from "highlight.js/lib/languages/json";
import diff from "highlight.js/lib/languages/diff";
import { useI18n } from "../../../lib/i18n";
import type { EvidenceItem, SourceLocation } from "../../../lib/api";
import type { ChatNavigation } from "../../../lib/chatNavigation";

for (const [name, grammar] of Object.entries({ python, typescript, javascript, sql, xml, java, json, diff })) {
  hljs.registerLanguage(name, grammar);
}

export interface ChatBubbleMsg {
  id: string;
  role: "user" | "assistant";
  content: string;
  provenance?:string;
  evidence?: EvidenceItem[];
  patch?: string;
  navigation?: ChatNavigation;
  streaming?: boolean;
  timestamp?: string;
  source?: SourceLocation | null;
}

function CopyButton({ value }: { value: string }) {
  const vi = useI18n().locale === "vi";
  const [status, setStatus] = useState<"ready" | "copied" | "error">("ready");
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setStatus("copied");
    } catch {
      setStatus("error");
    }
  }
  return <button type="button" className="chat-code-copy" onClick={copy}>
    {status === "copied" ? (vi ? "Đã sao chép" : "Copied") : status === "error"
      ? (vi ? "Sao chép lỗi. Thử lại" : "Copy failed. Retry") : (vi ? "Sao chép" : "Copy")}
  </button>;
}

function CodeBlock({ lang, code }: { lang: string; code: string }) {
  const highlighted = lang && code.length < 16_000 && hljs.getLanguage(lang) ? hljs.highlight(code, { language: lang, ignoreIllegals: true }).value : null;
  return (
    <div className="chat-code-block">
      <div className="chat-code-head"><span>{lang || "code"}</span><CopyButton value={code} /></div>
      <pre>{highlighted
        ? <code className="hljs" dangerouslySetInnerHTML={{ __html: highlighted }} />
        : <code>{code}</code>}</pre>
    </div>
  );
}

export default function MessageBubble({ msg, onOpenSource, onNavigate }: {
  msg: ChatBubbleMsg;
  onOpenSource?: (source: SourceLocation) => void;
  onNavigate?: (action: ChatNavigation) => void;
}) {
  const vi = useI18n().locale === "vi";
  const navigation = msg.navigation;
  return (
    <div className={`chat-bubble ${msg.role}`}>
      {msg.timestamp && <small>{new Date(msg.timestamp).toLocaleTimeString(vi?"vi-VN":"en-GB",{hour:"2-digit",minute:"2-digit"})}</small>}
      {msg.streaming && !msg.content ? (
        <div className="chat-wave-typing" aria-label={vi ? "Đang xử lý câu hỏi" : "Processing the question"}>
          <span /><span /><span />
        </div>
      ) : msg.role === "assistant" ? (
        <div className="archie-markdown">
          <ReactMarkdown skipHtml remarkPlugins={[remarkGfm]} components={{
            pre({ children }) {
              const code = children as ReactElement<{ className?: string; children?: string }>;
              const lang = code.props?.className?.replace(/^language-/, "") ?? "";
              return <CodeBlock lang={lang} code={String(code.props?.children ?? "").trimEnd()} />;
            },
            a({ children, href }) {
              return href ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a> : <span>{children}</span>;
            }
          }}>{msg.content}</ReactMarkdown>
          {msg.provenance && (
            <small className="answer-origin">
              {msg.provenance === "semantic"
                ? (vi ? "Truy xuất ngữ nghĩa + Phân tích tĩnh" : "Semantic retrieval + static")
                : msg.provenance === "insufficient"
                  ? (vi ? "Chưa đủ bằng chứng trong snapshot" : "Insufficient snapshot evidence")
                  : msg.provenance === "static"
                    ? (vi ? "Phân tích tĩnh · không dùng mô hình AI" : "Static analysis · offline mode")
                    : msg.provenance === "grounded"
                      ? (vi ? "Mô hình AI · có dẫn chứng [E#]" : "AI model · cited")
                      : (vi ? "Mô hình AI · bấm [E#] để đối chiếu mã" : "AI · open [E#] to verify")}
            </small>
          )}
          {!msg.streaming && msg.content && <CopyButton value={msg.content} />}
        </div>
      ) : <div className="archie-user-text">{msg.content}</div>}

      {msg.patch && <CodeBlock lang="diff" code={msg.patch} />}
      {navigation && onNavigate && (
        <button type="button" className="chat-cite-chip" onClick={() => onNavigate(navigation)}>
          {navigation.kind === "source" ? navigation.source.path + ":" + navigation.source.line_start : "↗ " + navigation.href}
        </button>
      )}
      {!!msg.evidence?.length && (
        <div className="chat-cite-row">
          {msg.evidence.map((ev, idx) => ev.path === "GIT_HISTORY" ? (
            <span key={"git-" + idx} className="chat-cite-chip">[E{idx + 1}] Git / PR</span>
          ) : (
            <button key={ev.path + ":" + ev.line_start + ":" + idx} type="button" className="chat-cite-chip"
              onClick={() => onOpenSource?.({ path: ev.path, commit_sha: ev.commit_sha, line_start: ev.line_start, line_end: ev.line_end })}
              title={ev.path + ":" + ev.line_start + "–" + ev.line_end}>
              [E{idx + 1}] {ev.path}:{ev.line_start}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
