export async function* readChatEvents(stream: ReadableStream<Uint8Array>) {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let event = "message";
  let data: string[] = [];
  let length = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";
      if (done) lines.push(buffer, "");
      if (buffer.length > 1_000_000) throw new Error("Chat event exceeds size limit");
      for (const raw of lines) {
        const line = raw.replace(/\r$/, "");
        if (line.startsWith("event:")) event = line.slice(6).trim();
        if (line.startsWith("data:")) {
          length += line.length;
          if (length > 1_000_000) throw new Error("Chat event exceeds size limit");
          data.push(line.slice(5).replace(/^ /, ""));
        }
        if (line) continue;
        const type = event;
        const payload = data.join("\n");
        event = "message";
        data = [];
        length = 0;
        if (!payload) continue;
        let parsed: unknown;
        try {
          parsed = JSON.parse(payload);
        } catch {
          continue;
        }
        if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
          yield { type, data: parsed as Record<string, unknown> };
        }
      }
      if (done) return;
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
