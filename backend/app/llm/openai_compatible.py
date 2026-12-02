from __future__ import annotations
import json
from typing import Iterator
import httpx
from .base import LLMClient
from ..retrieval import hash_vector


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

    def chat(
        self,
        messages: list[dict[str, str]],
        stream: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str | Iterator[str]:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": self.max_tokens if max_tokens is None else max_tokens,
            "stream": stream,
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

        if not stream:
            with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                resp = client.post(self._chat_url(), headers=headers, json=payload)
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Nhà cung cấp LLM trả về phản hồi rỗng.")
            return content.strip()

        def _stream_sse() -> Iterator[str]:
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
                                yield str(delta)
                        except Exception:
                            continue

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
