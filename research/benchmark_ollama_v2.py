"""Compare the pinned base and adapter runtime on selected existing V2 test rows."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen

from integrate_model import digest


def measure(url: str, model: str, row: dict, openai: bool, lora_scale: float | None = None) -> dict:
    prompt = row["instruction"] + "\n\n" + json.dumps(row["input"], ensure_ascii=False)
    body = {
        "model": model, "messages": [{"role": "user", "content": prompt}],
        "stream": True, "keep_alive": "0s",
        "options": {"seed": 42, "temperature": 0, "num_ctx": 1024, "num_predict": 80},
    }
    endpoint = "/api/chat"
    if openai:
        endpoint = "/v1/chat/completions"
        body = {"model": model, "messages": body["messages"], "stream": True,
                "stream_options": {"include_usage": True}, "seed": 42, "temperature": 0, "max_tokens": 80}
        if lora_scale is not None:
            body["lora"] = [{"id": 0, "scale": lora_scale}]
            body["cache_prompt"] = False
    request = Request(url + endpoint, json.dumps(body).encode(), {"Content-Type": "application/json"})
    start = time.perf_counter()
    first = None
    chunks = []
    final = {}
    with urlopen(request, timeout=180) as response:
        for line in response:
            if openai:
                if not line.startswith(b"data: ") or line.strip() == b"data: [DONE]":
                    continue
                event = json.loads(line[6:])
                choices = event.get("choices", [])
                content = choices[0].get("delta", {}).get("content") if choices else None
                if event.get("usage"):
                    final.update(event["usage"])
                if choices and choices[0].get("finish_reason"):
                    final["done_reason"] = choices[0]["finish_reason"]
            else:
                event = json.loads(line)
                content = event.get("message", {}).get("content", "")
                if event.get("done"):
                    final = event
            if event.get("error"):
                raise RuntimeError(event["error"])
            if content:
                if first is None:
                    first = time.perf_counter() - start
                chunks.append(content)
    if first is None or not final:
        raise RuntimeError(f"Incomplete generation from {model}")
    elapsed = time.perf_counter() - start
    tokens = final.get("eval_count", final.get("completion_tokens"))
    duration = final["eval_duration"] / 1e9 if "eval_duration" in final else elapsed - first
    return {
        "id": row["id"], "task_type": row["task_type"], "model": model,
        "ttft_s": round(first, 3), "latency_s": round(elapsed, 3),
        "prompt_tokens": final.get("prompt_eval_count", final.get("prompt_tokens")), "tokens": tokens,
        "tokens_per_s": round(tokens / duration, 2) if tokens and duration > 0 else None,
        "done_reason": final.get("done_reason"), "response": "".join(chunks),
        "requested_lora_scale": lora_scale,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=11435)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cases", type=int, default=2)
    parser.add_argument("--openai-model", help="Measure only this model using the OpenAI-compatible streaming API")
    parser.add_argument("--lora-scale", type=float, choices=(0.0, 1.0),
                        help="Request adapter scale for llama-server (0 = base, 1 = adapter)")
    args = parser.parse_args()
    if args.cases < 1:
        parser.error("--cases must be positive")
    if args.lora_scale is not None and not args.openai_model:
        parser.error("--lora-scale requires --openai-model pointing to llama-server")
    rows = [json.loads(line) for line in args.dataset.read_text(encoding="utf-8").splitlines() if line]
    report = {"dataset_sha256": digest(args.dataset), "cold_requests": not args.openai_model, "results": []}
    with args.out.open("x", encoding="utf-8") as sink:
        json.dump(report, sink)
    for row in rows[:args.cases]:
        models = [args.openai_model] if args.openai_model else ["archaeologist-base:q4_k_m", "archaeologist:v2"]
        for model in models:
            result = measure(f"http://127.0.0.1:{args.port}", model, row, bool(args.openai_model), args.lora_scale)
            report["results"].append(result)
            pending = args.out.with_suffix(".partial")
            pending.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            pending.replace(args.out)
            print({key: value for key, value in result.items() if key != "response"}, flush=True)


if __name__ == "__main__":
    main()
