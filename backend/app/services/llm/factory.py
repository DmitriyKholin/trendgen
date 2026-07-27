import os
from dotenv import load_dotenv

from app.services.llm.base import LLMProvider
from app.services.llm.openrouter import OpenRouterProvider

load_dotenv()


def get_llm_provider(provider_name: str | None = None) -> LLMProvider:
    """
    Фабрика LLM-провайдеров.
    Сейчас: openrouter.
    Позже можно добавить: openai, anthropic, gemini, local.
    """
    name = (provider_name or os.getenv("LLM_PROVIDER", "openrouter")).lower()

    if name == "openrouter":
        return OpenRouterProvider()

    raise ValueError(
        f"Неизвестный LLM provider: {name}. "
        f"Доступно: openrouter"
    )