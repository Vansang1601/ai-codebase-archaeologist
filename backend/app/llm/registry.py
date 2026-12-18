from __future__ import annotations
from pathlib import Path
from urllib.parse import urlsplit
from ..config import get_settings
from .base import LLMClient
from .custom_model import CustomLocalModelClient
from .mock import MockLLMClient
from .openai_compatible import OpenAICompatibleClient

_RUNTIME_LLM: dict[str, str] = {}
_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


def set_runtime_llm_config(base_url: str, api_key: str, model: str) -> None:
    _RUNTIME_LLM.update(base_url=base_url.strip(), api_key=api_key.strip(), model=model.strip())


def get_effective_llm_config() -> tuple[str, str, str]:
    settings = get_settings()
    base_url = _RUNTIME_LLM.get("base_url") or settings.llm_base_url or ""
    api_key = _RUNTIME_LLM.get("api_key") or settings.llm_api_key or ""
    model = _RUNTIME_LLM.get("model") or settings.llm_model or ""
    return base_url.strip(), api_key.strip(), model.strip()


def local_endpoint(url):
    return get_settings().environment == "development" and urlsplit(url).hostname in {"localhost", "127.0.0.1", "::1"}


def get_llm_status(task: str | None = None) -> dict:
    settings = get_settings()
    base_url, api_key, model = get_effective_llm_config()
    profile = settings.llm_profiles.get(settings.llm_task_profiles.get(task or "", ""))
    if profile:
        base_url, api_key, model = profile.base_url, profile.api_key.get_secret_value(), profile.model
    configured = bool(base_url and model and (api_key or local_endpoint(base_url) or profile is not None))
    masked = ""
    if api_key:
        masked = "••••"
    return {
        "provider": settings.llm_provider,
        "configured": configured,
        "base_url": "" if settings.environment == "production" else base_url,
        "model": model,
        "masked_key": masked,
    }


def load_prompt(name: str) -> str:
    """Đọc system prompt từ thư mục backend/app/llm/prompts/*.md."""
    path = _PROMPTS_DIR / f"{name}.md"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return ""


def get_llm_client(force_mock: bool = False, *, task: str | None = None) -> LLMClient:
    """Chọn nhà cung cấp LLM theo LLM_PROVIDER; tự động fallback sang Mock nếu thiếu key."""
    settings = get_settings()
    if force_mock:
        return MockLLMClient()
    profile = settings.llm_profiles.get(settings.llm_task_profiles.get(task or "", ""))
    if profile:
        if task in {"overview", "code"} and not (profile.local or profile.allow_source_data):
            return MockLLMClient()
        return OpenAICompatibleClient(
            base_url=profile.base_url, api_key=profile.api_key.get_secret_value(), model=profile.model,
            temperature=profile.temperature, max_tokens=profile.max_tokens, timeout=profile.timeout,
        )
    if settings.llm_provider == "mock":
        if not _RUNTIME_LLM.get("api_key"):
            return MockLLMClient()

    base_url, api_key, model = get_effective_llm_config()
    if not base_url or not (api_key or local_endpoint(base_url)) or not model:
        return MockLLMClient()

    client_class = CustomLocalModelClient if settings.llm_provider == "custom" else OpenAICompatibleClient
    return client_class(
        base_url=base_url,
        api_key=api_key,
        model=model,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
        timeout=settings.llm_timeout,
    )
