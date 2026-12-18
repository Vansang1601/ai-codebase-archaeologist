"""Use a dedicated inference process for the local model and its active adapter."""
from urllib.parse import urlsplit
from .openai_compatible import OpenAICompatibleClient


class CustomLocalModelClient(OpenAICompatibleClient):
    def __init__(self, *, base_url: str, **kwargs):
        if urlsplit(base_url).hostname not in {"localhost", "127.0.0.1", "::1", "ollama", "host.docker.internal", "inference"}:
            raise ValueError("Expected a local inference service")
        super().__init__(base_url=base_url, **kwargs)
