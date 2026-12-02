"use client";

import { useState } from "react";
import type { EvidenceItem, SourceLocation } from "../../../lib/api";

export interface ChatBubbleMsg {
  id: string;
  role: "user" | "assistant";
  content: string;
  evidence?: EvidenceItem[];
  streaming?: boolean;
  timestamp?: string;
}

function CodeBlock({ lang, code }: { lang: string; code: string }) {
  const [copied, setCopied] = useState(false);

  function copy() {
    navigator.clipboard?.writeText(code).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1400);
    }).catch(() => {});
  }

  return (
    <div className="chat-code-block">
      <div className="chat-code-head">
        <span>{lang || "code"}</span>
        <button type="button" className="chat-code-copy" onClick={copy}>
          {copied ? "Đã chép" : "Sao chép"}
        </button>
      </div>
      <pre>
        <code>{code}</code>
      </pre>
    </div>
  );
}

function renderInline(text: string) {
  // Hỗ trợ in đậm (**text**) và code inline (`code`)
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={idx} style={{ padding: "1px 5px", borderRadius: 5, background: "var(--tint)", border: "1px solid var(--line)", fontSize: "0.9em" }}>
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export default function MessageBubble({
  msg,
  onOpenSource,
}: {
  msg: ChatBubbleMsg;
  onOpenSource?: (source: SourceLocation) => void;
}) {
  const blocks = msg.content.split(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g);

  return (
    <div className={`chat-bubble ${msg.role}`}>
      {msg.streaming && !msg.content ? (
        <div className="chat-wave-typing" aria-label="AI đang gõ">
          <span />
          <span />
          <span />
        </div>
      ) : (
        <div>
          {blocks.map((seg, i) => {
            if (i % 3 === 1) return null; // ngôn ngữ code block được xử lý ở i+1
            if (i % 3 === 2) {
              return <CodeBlock key={i} lang={blocks[i - 1] || ""} code={seg.trimEnd()} />;
            }
            return (
              <div key={i} style={{ whiteSpace: "pre-wrap" }}>
                {renderInline(seg)}
              </div>
            );
          })}
        </div>
      )}

      {msg.evidence && msg.evidence.length > 0 && (
        <div className="chat-cite-row">
          {msg.evidence.map((ev, idx) => (
            <button
              key={`${ev.path}-${ev.line_start}-${idx}`}
              type="button"
              className="chat-cite-chip"
              onClick={() =>
                onOpenSource?.({
                  path: ev.path,
                  commit_sha: ev.commit_sha,
                  line_start: ev.line_start,
                  line_end: ev.line_end,
                })
              }
              title={`Mở ${ev.path}:${ev.line_start}-${ev.line_end}`}
            >
              [E{idx + 1}] {ev.path.split("/").pop()}:{ev.line_start}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
