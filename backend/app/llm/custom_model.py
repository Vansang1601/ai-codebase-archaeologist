from __future__ import annotations
from typing import Iterator
from .base import LLMClient
from ..retrieval import hash_vector


class CustomLocalModelClient(LLMClient):
    """
    FILE KHUNG DÀNH CHO MODEL TỰ HUẤN LUYỆN (PyTorch / HuggingFace / LoRA).

    Hướng dẫn tích hợp khi bạn tự train xong model:
    1. Cách A (Khuyên dùng - tách service):
       - Chạy model bằng vLLM / TGI / FastAPI tại cổng http://localhost:8001/v1
       - Đặt LLM_PROVIDER=openai_compatible và LLM_BASE_URL=http://localhost:8001/v1 trong .env
       - Không cần sửa code Python!

    2. Cách B (Nạp trực tiếp trong backend này):
       - TODO: Nạp tokenizer & model từ checkpoint HuggingFace:
           from transformers import AutoTokenizer, AutoModelForCausalLM
           from peft import PeftModel
           self.tokenizer = AutoTokenizer.from_pretrained(checkpoint_path)
           base_model = AutoModelForCausalLM.from_pretrained(checkpoint_path, device_map="auto")
           self.model = PeftModel.from_pretrained(base_model, lora_adapter_path)
       - TODO: Triển khai sinh token (TextIteratorStreamer) trong hàm chat() bên dưới.
    """

    def __init__(self, checkpoint_path: str = "./checkpoints/archaeologist-lora") -> None:
        self.checkpoint_path = checkpoint_path
        # TODO: Khởi tạo model & tokenizer tại đây khi triển khai thực tế

    def chat(
        self,
        messages: list[dict[str, str]],
        stream: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str | Iterator[str]:
        # TODO: Thay thế phần khung dưới đây bằng lời gọi model.generate() của bạn
        msg = (
            f"[CustomLocalModelClient] Khung model tự train tại '{self.checkpoint_path}' chưa được nạp trọng số. "
            "Xem hướng dẫn chi tiết trong docs/LLM_TRAINING_GUIDE.md."
        )
        if stream:
            return iter([msg])
        return msg

    def embed(self, texts: list[str]) -> list[list[float]]:
        # TODO: Có thể thay bằng SentenceTransformer (vd: BAAI/bge-m3) để tăng độ chính xác RAG
        return [hash_vector(t) for t in texts]
