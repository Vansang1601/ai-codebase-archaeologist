from __future__ import annotations
import json
import os
import re
import threading
import time
from typing import Iterator
import httpx
from .base import LLMClient
from ..retrieval import hash_vector

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_LLM_SEM_LOCK = threading.Lock()
_LLM_SEMAPHORE: threading.BoundedSemaphore | None = None
_LLM_SEM_SIZE = 0


def _get_semaphore() -> threading.BoundedSemaphore:
    global _LLM_SEMAPHORE, _LLM_SEM_SIZE
    desired = max(1, int(os.getenv("LLM_MAX_CONCURRENT", "4") or "4"))
    with _LLM_SEM_LOCK:
        if _LLM_SEMAPHORE is None or _LLM_SEM_SIZE != desired:
            _LLM_SEMAPHORE = threading.BoundedSemaphore(desired)
            _LLM_SEM_SIZE = desired
        return _LLM_SEMAPHORE


def strip_thinking(text: str) -> str:
    cleaned = _THINK_RE.sub("", text or "").strip()
    return cleaned or (text or "").strip()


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
                return {"reachable": True, "models": models[:30], "model_available": self.model in models if models else True}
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
        max_tok = self.max_tokens if max_tokens is None else max_tokens
        sem = _get_semaphore()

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
                with sem:
                    with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                        resp = client.post(ollama_chat_url, json=ollama_payload)
                        resp.raise_for_status()
                        content = resp.json().get("message", {}).get("content", "")
                    if not isinstance(content, str) or not content.strip():
                        raise ValueError("Nhà cung cấp LLM trả về phản hồi rỗng.")
                    return strip_thinking(content)

            def _stream_ollama() -> Iterator[str]:
                with sem:
                    with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                        with client.stream("POST", ollama_chat_url, json=ollama_payload) as resp:
                            resp.raise_for_status()
                            for raw_line in resp.iter_lines():
                                if not raw_line:
                                    continue
                                try:
                                    chunk = json.loads(raw_line)
                                    delta = chunk.get("message", {}).get("content")
                                    if delta:
                                        yield str(delta)
                                    if chunk.get("done"):
                                        break
                                except Exception:
                                    continue

            return _stream_ollama()

        payload: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": temp,
            "max_tokens": max_tok,
            "stream": stream,
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

        if not stream:
            last_exc: Exception | None = None
            with sem:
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
                    except httpx.TimeoutException as exc:
                        last_exc = exc
                        if attempt < 2:
                            time.sleep(0.4 * (attempt + 1))
                            continue
                        raise
            if last_exc:
                raise last_exc
            raise RuntimeError("LLM request failed")

        def _stream_sse() -> Iterator[str]:
            in_think = False
            buf = ""
            with sem:
                with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                    with client.stream("POST", self._chat_url(), headers=headers, json=payload) as resp:
                        resp.raise_for_status()
                        for raw_line in resp.iter_lines():
                            if not raw_line:
                                continue
                            line = raw_line.strip()
                            if not line.startswith("data:"):
                                continue
                            data_str = line[5:].strip()
                            if data_str == "[DONE]":
                                break
                            try:
                                chunk = json.loads(data_str)
                                delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content")
                                if delta:
                                    buf += str(delta)
                                    if "<think>" in buf and "</think>" not in buf:
                                        in_think = True
                                        continue
                                    if in_think and "</think>" in buf:
                                        buf = _THINK_RE.sub("", buf)
                                        in_think = False
                                    if not in_think and buf:
                                        yield buf
                                        buf = ""
                            except Exception:
                                continue
            if buf and not in_think:
                cleaned = _THINK_RE.sub("", buf)
                if cleaned:
                    yield cleaned

        return _stream_sse()

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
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
