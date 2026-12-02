"use client";

export default function QuickChips({
  prompts,
  disabled,
  onPick,
}: {
  prompts: string[];
  disabled?: boolean;
  onPick: (prompt: string) => void;
}) {
  if (!prompts.length) return null;
  return (
    <div className="chat-quick-chips" role="group" aria-label="Gợi ý câu hỏi nhanh">
      {prompts.map((p) => (
        <button
          key={p}
          type="button"
          className="chat-quick-chip"
          disabled={disabled}
          onClick={() => onPick(p)}
        >
          {p}
        </button>
      ))}
    </div>
  );
}
