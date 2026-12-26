from __future__ import annotations
import json
import re
import time
from typing import Iterator
import httpx
from .base import LLMClient
from .admission import admission
from ..config import get_settings
from ..retrieval import hash_vector

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
def strip_thinking(text: str) -> str:
    cleaned = _THINK_RE.sub("", text or "").strip()
    return re.split(r"<think>", cleaned, maxsplit=1, flags=re.IGNORECASE)[0].strip()


def visible_output(chunks: Iterator[str]) -> Iterator[str]:
    buffer, inside = "", False
    try:
        for chunk in chunks:
            buffer += chunk
            while buffer:
                marker = "</think>" if inside else "<think>"
                lowered = buffer.casefold()
                index = lowered.find(marker)
                if index >= 0:
                    if not inside and index:
                        yield buffer[:index]
                    buffer = buffer[index + len(marker):]
                    inside = not inside
                    continue
                tail = next((n for n in range(min(len(marker) - 1, len(buffer)), 0, -1)
                             if lowered.endswith(marker[:n])), 0)
                visible = buffer[:-tail] if tail else buffer
                if visible and not inside:
                    yield visible
                buffer = buffer[-tail:] if tail else ""
                break
        if buffer and not inside and not "<think>".startswith(buffer.casefold()):
            yield buffer
    finally:
        close = getattr(chunks, "close", None)
        if close:
            close()


class OpenAICompatibleClient(LLMClient):
    """Triển khai chuẩn OpenAI (/v1/chat/completions & /embeddings) cho Gemini, OpenAI, Ollama, vLLM, TGI..."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        timeout: int = 45,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout

    def _chat_url(self) -> str:
        return self.base_url if self.base_url.endswith("/chat/completions") else f"{self.base_url}/chat/completions"

    def _embed_url(self) -> str:
        base = self.base_url[:-len("/chat/completions")] if self.base_url.endswith("/chat/completions") else self.base_url
        return f"{base}/embeddings"

    def _models_url(self) -> str:
        base = self.base_url[:-len("/chat/completions")] if self.base_url.endswith("/chat/completions") else self.base_url
        return f"{base}/models"

    def health_check(self, timeout: float = 3.0) -> dict:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            with httpx.Client(timeout=timeout, follow_redirects=False) as client:
                resp = client.get(self._models_url(), headers=headers)
                resp.raise_for_status()
                data = resp.json()
                models = [m.get("id") for m in data.get("data", []) if isinstance(m, dict) and m.get("id")]
                return {"reachable": True, "models": models[:30], "model_available": self.model in models}
        except Exception as exc:
            return {"reachable": False, "models": [], "model_available": False, "error": type(exc).__name__}

    def chat(
        self,
        messages: list[dict[str, str]],
        stream: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str | Iterator[str]:
        is_local_ollama = "11434" in self.base_url or "ollama" in self.base_url.lower()
        temp = self.temperature if temperature is None else temperature
        max_tok = min(self.max_tokens,max_tokens or self.max_tokens)
        settings = get_settings()
        limiter = admission(settings.llm_max_concurrent, settings.llm_max_queue, settings.llm_queue_timeout)

        # Native Ollama /api/chat supports think=False & keep_alive cleanly (5x faster on Qwen3/archaeologist-ai, zero HTTP 400)
        if is_local_ollama:
            ollama_root = self.base_url.rstrip("/")
            if ollama_root.endswith("/v1"):
                ollama_root = ollama_root[:-3]
            ollama_chat_url = f"{ollama_root}/api/chat"
            ollama_payload = {
                "model": self.model,
                "messages": messages,
                "stream": stream,
                "think": False,
                "keep_alive": "30m",
                "options": {
                    "temperature": temp,
                    "num_predict": max_tok,
                },
            }
            if not stream:
                with limiter.slot():
                    with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                        resp = client.post(ollama_chat_url, headers={"Authorization": f"Bearer {self.api_key}"}, json=ollama_payload)
                        resp.raise_for_status()
                        content = resp.json().get("message", {}).get("content", "")
                    if not isinstance(content, str) or not content.strip():
                        raise ValueError("Nhà cung cấp LLM trả về phản hồi rỗng.")
                    return strip_thinking(content)

            def _stream_ollama() -> Iterator[str]:
                with limiter.slot():
                    with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                        with client.stream("POST", ollama_chat_url, headers={"Authorization": f"Bearer {self.api_key}"}, json=ollama_payload) as resp:
                            resp.raise_for_status()
                            for raw_line in resp.iter_lines():
                                if not raw_line:
                                    continue
                                try:
                                    chunk = json.loads(raw_line)
                                except ValueError:
                                    continue
                                if chunk.get("error"):
                                    raise RuntimeError("Inference stream reported an error")
                                delta = chunk.get("message", {}).get("content")
                                if isinstance(delta, str) and delta:
                                    yield delta
                                if chunk.get("done"):
                                    break

            return visible_output(_stream_ollama())

        payload: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": temp,
            "max_tokens": max_tok,
            "stream": stream,
        }
        if self.base_url.startswith(("http://127.0.0.1:", "http://localhost:", "http://host.docker.internal:")):
            payload["repeat_penalty"] = 1.14
        headers = {"Content-Type":"application/json", **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {})}

        if not stream:
            with limiter.slot():
                for attempt in range(3):
                    try:
                        with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                            resp = client.post(self._chat_url(), headers=headers, json=payload)
                            if getattr(resp, "status_code", None) in (429, 502, 503, 504) and attempt < 2:
                                time.sleep(0.4 * (attempt + 1))
                                continue
                            resp.raise_for_status()
                            content = resp.json()["choices"][0]["message"]["content"]
                        if not isinstance(content, str) or not content.strip():
                            raise ValueError("Nhà cung cấp LLM trả về phản hồi rỗng.")
                        return strip_thinking(content)
                    except httpx.TimeoutException:
                        # A timed-out generation may still be running upstream.
                        raise
            raise RuntimeError("LLM request failed")

        def _stream_sse() -> Iterator[str]:
            with limiter.slot():
                with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                    with client.stream("POST", self._chat_url(), headers=headers, json=payload) as resp:
                        resp.raise_for_status()
                        deadline = time.monotonic() + self.timeout
                        completed = False
                        for raw_line in resp.iter_lines():
                            if time.monotonic() > deadline:
                                raise httpx.ReadTimeout("Generation exceeded the stream deadline")
                            if not raw_line:
                                continue
                            line = raw_line.strip()
                            if not line.startswith("data:"):
                                continue
                            data_str = line[5:].strip()
                            if data_str == "[DONE]":
                                completed = True
                                break
                            try:
                                chunk = json.loads(data_str)
                            except ValueError:
                                continue
                            if chunk.get("error"):
                                raise RuntimeError("Inference stream reported an error")
                            choices = chunk.get("choices") or []
                            if choices:
                                if choices[0].get("finish_reason") == "stop":
                                    completed = True
                                delta = choices[0].get("delta", {}).get("content")
                                if isinstance(delta, str) and delta:
                                    yield delta
                        if not completed:
                            raise RuntimeError("Incomplete inference stream")

        return visible_output(_stream_sse())

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            headers = {"Content-Type":"application/json", **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {})}
            with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                resp = client.post(
                    self._embed_url(),
                    headers=headers,
                    json={"model": self.model, "input": texts[:32]},
                )
                resp.raise_for_status()
                data = resp.json().get("data", [])
                if len(data) == len(texts[:32]):
                    return [item["embedding"] for item in data]
        except Exception:
            pass
        # Fallback an toàn sang hash_vector nội bộ nếu endpoint không hỗ trợ /embeddings
        return [hash_vector(t) for t in texts]
