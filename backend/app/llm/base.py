from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Iterator


class LLMClient(ABC):
    """Giao diện trừu tượng cho mọi nhà cung cấp LLM (OpenAI-compatible, Mock, Model tự train)."""

    @abstractmethod
    def chat(
        self,
        messages: list[dict[str, str]],
        stream: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str | Iterator[str]:
        """Sinh câu trả lời từ danh sách message. Nếu stream=True trả về iterator từng mảnh văn bản."""
        raise NotImplementedError

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Tạo vector embedding cho danh sách văn bản (dùng cho tìm kiếm ngữ nghĩa RAG)."""
        raise NotImplementedError
