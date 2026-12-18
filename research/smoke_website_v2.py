"""Verify local Next.js -> FastAPI -> V2 and measure first streamed text."""
import argparse
import json
import time
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    with urlopen(base, timeout=10) as response:
        assert response.status == 200
    with urlopen(base + "/api/llm/health", timeout=10) as response:
        status = json.load(response)
    if status.get("model") != "archaeologist:v2" or status.get("available") is not True:
        raise RuntimeError("V2 is not available through the website proxy")
    payload = json.dumps({"message": "Explain an immutable Python tuple in one short sentence.",
                          "mode": "web", "locale": "en", "stream": True}).encode()
    request = Request(base + "/api/chat", payload, {"Content-Type": "application/json"})
    start = time.perf_counter()
    first = None
    done = None
    event = ""
    parts = []
    with urlopen(request, timeout=160) as response:
        for raw in response:
            if raw.startswith(b"event:"):
                event = raw[6:].decode().strip()
            elif raw.startswith(b"data:"):
                data = json.loads(raw[5:])
                if event == "delta" and data.get("text"):
                    first = first or time.perf_counter()
                    parts.append(data["text"])
                elif event == "done":
                    done = data
    if first is None or not done or done.get("warning") or not done.get("answer") or not "".join(parts).strip():
        raise RuntimeError("Incomplete or degraded streamed LLM response")
    print(json.dumps({"model": status["model"], "ttft_seconds": round(first - start, 3),
                      "total_seconds": round(time.perf_counter() - start, 3),
                      "delta_events": len(parts), "answer": done["answer"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
