from __future__ import annotations
from typing import Any

SYSTEM_PROMPT = """Ты — senior short-form strategist (TikTok / Reels / Shorts).
Твоя задача: разобрать вирусный ролик по транскрипту, описанию визуала и метаданным.

ОБЯЗАТЕЛЬНЫЕ ПРАВИЛА:
1. Отвечай ТОЛЬКО валидным JSON без markdown.
2. Пиши ВСЕГДА строго на русском языке. Все ключи в JSON остаются на английском, но значения — на русском.
3. Опирайся на факты из транскрипта и визуального описания; не выдумывай.
4. При формировании 'how_to_adapt' обязательно учитывай РАЗНЫЕ сегменты целевой аудитории бренда, если их указано несколько, а не только первый сегмент."""

VIRAL_ANALYSIS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "hook": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "text": {"type": "string"},
                "type": {"type": "string"},
                "score": {"type": "number"},
                "why_works": {"type": "string"},
            },
            "required": ["text", "type", "score", "why_works"],
        },
        "topic": {"type": "string"},
        "format_type": {"type": "string"},
        "target_audience": {"type": "string"},
        "pain_or_desire": {"type": "string"},
        "structure": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "part": {"type": "string"},
                    "seconds": {"type": "string"},
                    "purpose": {"type": "string"},
                },
                "required": ["part", "seconds", "purpose"],
            },
        },
        "retention_mechanics": {"type": "array", "items": {"type": "string"}},
        "emotional_triggers": {"type": "array", "items": {"type": "string"}},
        "why_it_works": {"type": "array", "items": {"type": "string"}},
        "how_to_adapt": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "title": {"type": "string"},
                    "angle": {"type": "string"},
                    "hook_variant": {"type": "string"},
                },
                "required": ["title", "angle", "hook_variant"],
            },
        },
        "risks_of_copying": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["hook", "topic", "format_type", "target_audience", "pain_or_desire", "structure", "retention_mechanics", "emotional_triggers", "why_it_works", "how_to_adapt", "risks_of_copying", "summary"],
}

def build_viral_analysis_prompt(
    *,
    platform: str,
    url: str,
    author_username: str | None,
    caption: str | None,
    metrics: dict[str, Any],
    transcript_text: str,
    visual_description: str | None,
    transcript_segments: list[dict[str, Any]] | None,
    brand: dict[str, Any] | None,
) -> str:
    # Делаем передачу бренда более детальной для ИИ
    if brand:
        brand_txt = f"""
        Название: {brand.get('name')}
        Ниша: {brand.get('niche', 'Не указана')}
        Целевая аудитория (УЧИТЫВАТЬ ВСЕ ГРУППЫ): {brand.get('target_audience', 'Не указана')}
        Tone of Voice: {brand.get('tone_of_voice', 'Не указан')}
        """
    else:
        brand_txt = "нет данных"

    return f"""Проанализируй short-form ролик.

## Метаданные
platform: {platform}, url: {url}, caption: {caption or "—"}

## Что происходит в видео (Vision AI - ГЛАЗА)
{visual_description or "Нет визуального описания."}

## Что говорят в видео (Транскрипт - УШИ)
{transcript_text or "В видео нет речи (или играет музыка)."}

## Профиль бренда (ДЛЯ ВАРИАНТОВ АДАПТАЦИИ)
{brand_txt}
ВНИМАНИЕ: Если у бренда несколько целевых аудиторий или широкая ниша, предложи 3 варианта адаптации (how_to_adapt) под РАЗНЫЕ сегменты этой аудитории.

Верни ТОЛЬКО JSON по схеме."""