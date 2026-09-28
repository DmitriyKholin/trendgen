"""
Промпты faceless-форматов (Фаза 2.3).

Существующие промпты Ветки 1 (script_generation.py, viral_analysis.py,
auto_idea.py) НЕ трогаются.

Каждый формат экспортирует build_prompt(...). Общий системный промпт и
JSON-схема сцен — в common.py. Диспетчер get_format_prompt() выбирает
билдер по ключу формата.
"""
from __future__ import annotations

from typing import Callable

from app.services.llm.prompts.faceless.common import (
    FACELESS_SYSTEM_PROMPT,
    build_faceless_schema,
)
from app.services.llm.prompts.faceless.news import build_prompt as build_news
from app.services.llm.prompts.faceless.top import build_prompt as build_top
from app.services.llm.prompts.faceless.facts import build_prompt as build_facts


# Диспетчер: ключ формата -> билдер промпта.
# Пока реализованы старт-форматы (news/top/facts).
_PROMPT_BUILDERS: dict[str, Callable[..., str]] = {
    "news": build_news,
    "top": build_top,
    "facts": build_facts,
}


def get_format_prompt_builder(format_key: str) -> Callable[..., str]:
    builder = _PROMPT_BUILDERS.get(format_key)
    if builder is None:
        raise ValueError(
            f"Нет faceless-промпта для формата '{format_key}'. "
            f"Реализованы: {', '.join(_PROMPT_BUILDERS.keys())}"
        )
    return builder


__all__ = [
    "FACELESS_SYSTEM_PROMPT",
    "build_faceless_schema",
    "get_format_prompt_builder",
]
