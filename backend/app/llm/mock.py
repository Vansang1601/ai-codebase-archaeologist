from __future__ import annotations
import time
from typing import Iterator
from .base import LLMClient
from ..retrieval import hash_vector


class MockLLMClient(LLMClient):
    """Client giả lập (evidence-only / trả lời mẫu) giúp phát triển giao diện không cần API key."""

    def chat(
        self,
        messages: list[dict[str, str]],
        stream: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str | Iterator[str]:
        last_user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user = m.get("content", "")
                break

        # Kiểm tra xem có ngữ cảnh bằng chứng [E1] được truyền vào không
        if "[E1]" in last_user:
            text = (
                "**[Chế độ Mock / Evidence-only]** Hệ thống chưa cấu hình LLM API thật, "
                "dưới đây là tóm tắt dựa trên bằng chứng mã nguồn đã truy xuất:\n\n"
                "- Đã tìm thấy các đoạn mã liên quan trong kho lưu trữ (xem thẻ trích dẫn `[E1]`, `[E2]` bên dưới).\n"
                "- Hãy mở nút **Cấu hình API** hoặc điền `LLM_API_KEY` trong `.env` để bật phân tích chuyên sâu."
            )
        else:
            text = (
                "**[Chế độ Mock]** Xin chào! Tôi đang chạy ở chế độ thử nghiệm (chưa gắn API Key). "
                "Bạn vẫn có thể kiểm tra toàn bộ giao diện Chatbox, streaming, trích dẫn file và lịch sử hội thoại."
            )

        if not stream:
            return text

        def _gen() -> Iterator[str]:
            for word in text.split(" "):
                yield word + " "
                time.sleep(0.015)

        return _gen()

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [hash_vector(t) for t in texts]
