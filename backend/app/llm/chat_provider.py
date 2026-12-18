"""Use one configured model for Archie and repository Q&A.
An unconfigured model must not masquerade as an AI answer.
"""
from .registry import get_llm_client, get_llm_status
from .mock import MockLLMClient


def get_chat_status():
    status = get_llm_status("chat")
    if isinstance(get_llm_client(task="chat"), MockLLMClient):
        return {**status, "configured": False}
    return status


def get_chat_client():
    client = get_llm_client(task="chat")
    if isinstance(client, MockLLMClient):
        raise ValueError("LLM is not configured. Configure the server model in .env.")
    return client
