from __future__ import annotations
import json
from typing import Any

SYSTEM_PROMPT = """Ты — креативный стратег контент-агентства. Твоя задача — на основе вирусного тренда и профиля бренда придумать ОДНУ конкретную идею короткого видео (Reels/Shorts/TikTok) под этот бренд.

ГЛАВНЫЙ ПРИНЦИП: ты берёшь ПАТТЕРН вовлечения вирусного тренда (почему он зашёл: хук, эмоция, структура) и переносишь его на нишу бренда. Ты НЕ копируешь тему тренда дословно — ты адаптируешь механику под аудиторию и продукт бренда.

СТРОГИЕ ПРАВИЛА:
- Отвечай СТРОГО валидным JSON без markdown-разметки (никаких ```json).
- Все тексты внутри JSON — на языке бренда (поле language). Если язык не указан — русский.
- Идея должна быть РЕАЛИЗУЕМОЙ силами одного человека с телефоном.
- ЗАПРЕЩЁННЫЕ ТЕМЫ (forbidden_topics) обходить строго — не упоминать их ни прямо, ни косвенно.
- Формат (format) выбирай из предпочитаемых форматов бренда, если они заданы.
- Хук (hook) — это первая фраза/действие в первые 3 секунды, которая останавливает скролл.
- CTA не обязан быть продающим: если цель бренда не про лиды/продажи — сделай мягкий CTA или оставь пустым.
"""


def build_auto_idea_schema() -> dict[str, Any]:
    """JSON Schema ответа: ровно одна идея."""
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "hook": {"type": "string"},
            "idea": {"type": "string"},
            "format": {"type": "string"},
            "why_it_fits": {"type": "string"},
            "script_outline": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 2,
            },
            "cta": {"type": "string"},
            "hashtags": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
        "required": ["hook", "idea", "format", "script_outline", "cta"],
    }


def _fmt(value: Any) -> str:
    """JSON-поля (list/dict) → читаемая строка для промпта."""
    if value is None:
        return "не указано"
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value) if value else "не указано"
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def build_auto_idea_prompt(
    *,
    brand: dict[str, Any],
    trend_caption: str | None,
    visual_description: str | None,
    transcript_text: str | None,
) -> str:
    """Собирает промпт из профиля бренда + материала тренда."""
    return f"""=== ПРОФИЛЬ БРЕНДА ===
Название: {_fmt(brand.get("name"))}
Ниша: {_fmt(brand.get("niche"))}
Целевая аудитория: {_fmt(brand.get("target_audience"))}
Tone of voice: {_fmt(brand.get("tone_of_voice"))}
Продукты/услуги: {_fmt(brand.get("products"))}
Цели контента: {_fmt(brand.get("content_goals"))}
Предпочитаемые форматы: {_fmt(brand.get("preferred_formats"))}
ЗАПРЕЩЁННЫЕ ТЕМЫ (строго избегать): {_fmt(brand.get("forbidden_topics"))}
Язык ответа: {_fmt(brand.get("language") or "ru")}

=== ВИРУСНЫЙ ТРЕНД (исходный материал) ===
Текст/подпись поста: {_fmt(trend_caption)}
Визуальное описание кадра: {_fmt(visual_description)}
Транскрибация (речь из видео): {_fmt(transcript_text)}

=== ЗАДАЧА ===
Определи, ПОЧЕМУ этот тренд вовлекает (механика хука, эмоция, структура).
Придумай ОДНУ идею короткого видео для бренда выше, которая переносит эту механику
на нишу бренда, говорит с его аудиторией в его tone of voice и не нарушает запретов.
Верни JSON строго по схеме."""
