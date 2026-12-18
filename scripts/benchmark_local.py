"""Compare preloaded adapters on a dedicated loopback server. Never trains or modifies GGUF."""
import json
import time
import urllib.request

URL = "http://127.0.0.1:11437"
QUESTIONS = [
    "Giải thích ngắn bằng tiếng Việt và dẫn [E1]. [E1] util.py:1 def total(items): return sum(items)",
    "Dựa vào [E1] def valid(x): return x > 0, nêu hai ca kiểm thử biên bằng tiếng Việt. Trích dẫn [E1].",
]


def request(path, body=None):
    req = urllib.request.Request(URL + path, None if body is None else json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=240) as response:
        return json.load(response)


def select_adapter(selection):
    current = request("/lora-adapters")
    if len(current) != 2 or not all(any(x["path"].endswith(name) for x in current)
                                   for name in ("adapter-v2.gguf", "adapter-final.gguf")):
        raise RuntimeError("Unexpected adapter inventory")
    state = [{"id": x["id"], "scale": float(x["path"].endswith(f"adapter-{selection}.gguf"))} for x in current]
    request("/lora-adapters", state)
    actual = request("/lora-adapters")
    assert {x["id"]: x["scale"] for x in actual} == {x["id"]: x["scale"] for x in state}


if __name__ == "__main__":
    try:
        for adapter in ("base", "v2", "final"):
            select_adapter(adapter)
            for index, question in enumerate(QUESTIONS):
                start = time.perf_counter()
                answer = request("/v1/chat/completions", dict(messages=[dict(role="user",content=question)],
                    temperature=0,seed=42,max_tokens=80,cache_prompt=False,stream=False))
                choice = answer["choices"][0]
                print(json.dumps(dict(adapter=adapter,index=index,seconds=round(time.perf_counter()-start,2),
                    finish=choice["finish_reason"],usage=answer.get("usage"),answer=choice["message"]["content"]),
                    ensure_ascii=False),flush=True)
    finally:
        select_adapter("final")
