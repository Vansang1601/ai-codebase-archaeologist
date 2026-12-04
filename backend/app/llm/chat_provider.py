import os

from .openai_compatible import OpenAICompatibleClient

GEMINI_BASE_URL = (
    "https://generativelanguage.googleapis.com/v1beta/openai"
)


def get_chat_status():
    key = os.getenv("CHAT_LLM_API_KEY", "").strip()
    model = os.getenv("CHAT_LLM_MODEL", "").strip()

    return {
        "provider": "openai_compatible",
        "configured": bool(key and model),
        "base_url": GEMINI_BASE_URL,
        "model": model,
        "masked_key": "",
    }


def get_chat_client():
    key = os.getenv("CHAT_LLM_API_KEY", "").strip()
    model = os.getenv("CHAT_LLM_MODEL", "").strip()

    if not key:
        raise ValueError("Missing CHAT_LLM_API_KEY")

    if not model:
        raise ValueError("Missing CHAT_LLM_MODEL")

    return OpenAICompatibleClient(
        base_url=GEMINI_BASE_URL,
        api_key=key,
        model=model,
        temperature=0.2,
        max_tokens=1024,
        timeout=int(
            os.getenv("CHAT_LLM_TIMEOUT_SECONDS") or "90"
        ),
    )
