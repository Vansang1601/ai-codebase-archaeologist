from __future__ import annotations
from pathlib import Path
from ..config import get_settings
from .base import LLMClient
from .custom_model import CustomLocalModelClient
from .mock import MockLLMClient
from .openai_compatible import OpenAICompatibleClient

_RUNTIME_LLM: dict[str, str] = {}
_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


def set_runtime_llm_config(base_url: str, api_key: str, model: str) -> None:
    _RUNTIME_LLM["base_url"] = base_url.strip()
    _RUNTIME_LLM["api_key"] = api_key.strip()
    _RUNTIME_LLM["model"] = model.strip()


def get_effective_llm_config() -> tuple[str, str, str]:
    settings = get_settings()
    base_url = _RUNTIME_LLM.get("base_url") or settings.llm_base_url or ""
    api_key = _RUNTIME_LLM.get("api_key") or settings.llm_api_key or ""
    model = _RUNTIME_LLM.get("model") or settings.llm_model or ""
    return base_url.strip(), api_key.strip(), model.strip()


def get_llm_status() -> dict:
    settings = get_settings()
    base_url, api_key, model = get_effective_llm_config()
    configured = bool(base_url and api_key and model)
    masked = ""
    if api_key:
        masked = api_key[:4] + "••••" + api_key[-4:] if len(api_key) > 8 else "••••"
    return {
        "provider": settings.llm_provider,
        "configured": configured,
        "base_url": base_url,
        "model": model,
        "masked_key": masked,
    }


def load_prompt(name: str) -> str:
    """Đọc system prompt từ thư mục backend/app/llm/prompts/*.md."""
    path = _PROMPTS_DIR / f"{name}.md"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return ""


def get_llm_client(force_mock: bool = False) -> LLMClient:
    """Chọn nhà cung cấp LLM theo LLM_PROVIDER; tự động fallback sang Mock nếu thiếu key."""
    settings = get_settings()
    if force_mock or settings.llm_provider == "mock":
        if not _RUNTIME_LLM.get("api_key"):
            return MockLLMClient()

    if settings.llm_provider == "custom":
        return CustomLocalModelClient(checkpoint_path=settings.llm_model or "./checkpoints/archaeologist-lora")

    base_url, api_key, model = get_effective_llm_config()
    if not base_url or not api_key or not model:
        return MockLLMClient()

    return OpenAICompatibleClient(
        base_url=base_url,
        api_key=api_key,
        model=model,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
        timeout=settings.llm_timeout,
    )
