"""Авто-идея контента по BrandProfile + вирусному тренду (Шаг 3).

Берёт паттерн вовлечения тренда (caption + визуал + транскрибация) и профиль
бренда, просит LLM выдать ОДНУ реализуемую идею под бренд.

Использует общую LLM-инфраструктуру проекта (get_llm_provider / generate_json)
и глобальный дневной потолок AI-операций (ai_quota, Шаг 2) как предохранитель.
"""
from __future__ import annotations

from typing import Any

from app.services.llm import get_llm_provider
from app.services.llm.prompts.auto_idea import (
    SYSTEM_PROMPT,
    build_auto_idea_prompt,
    build_auto_idea_schema,
)
from app.services.ai_quota import ai_can_spend, ai_spend, AIQuotaError


def _brand_to_dict(brand: Any) -> dict[str, Any]:
    """BrandProfile (ORM или dict) → плоский dict для промпта."""
    if isinstance(brand, dict):
        get = brand.get
    else:
        get = lambda k, d=None: getattr(brand, k, d)  # noqa: E731
    return {
        "name": get("name"),
        "niche": get("niche"),
        "target_audience": get("target_audience"),
        "tone_of_voice": get("tone_of_voice"),
        "products": get("products"),
        "content_goals": get("content_goals"),
        "preferred_formats": get("preferred_formats"),
        "forbidden_topics": get("forbidden_topics"),
        "language": get("language"),
    }


async def generate_auto_idea(
    brand: Any,
    *,
    trend_caption: str | None = None,
    visual_description: str | None = None,
    transcript_text: str | None = None,
) -> dict[str, Any]:
    """Сгенерировать одну авто-идею под бренд.

    Raises:
        AIQuotaError: если глобальный дневной потолок LLM исчерпан.
        RuntimeError: если LLM вернул не dict / без обязательных полей.
    """
    # 1) Предохранитель бюджета: не тратим, если потолок исчерпан.
    if not await ai_can_spend("llm", 1):
        raise AIQuotaError(
            "Глобальный дневной лимит LLM-генераций проекта исчерпан. "
            "Попробуйте завтра."
        )

    brand_dict = _brand_to_dict(brand)
    prompt = build_auto_idea_prompt(
        brand=brand_dict,
        trend_caption=trend_caption,
        visual_description=visual_description,
        transcript_text=transcript_text,
    )
    schema = build_auto_idea_schema()

    llm = get_llm_provider()
    data = await llm.generate_json(
        prompt,
        schema,
        system_prompt=SYSTEM_PROMPT,
        temperature=0.7,
        max_tokens=2000,
    )

    if not isinstance(data, dict):
        raise RuntimeError("LLM вернул не dict для auto_idea")

    # минимальная валидация обязательных полей
    for field in ("hook", "idea", "format", "script_outline", "cta"):
        if field not in data:
            raise RuntimeError(f"LLM не вернул обязательное поле '{field}' в auto_idea")

    # 2) Списываем квоту ТОЛЬКО после успешной генерации.
    await ai_spend("llm", 1)

    return data
