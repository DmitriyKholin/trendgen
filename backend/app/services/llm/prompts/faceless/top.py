"""Промпт формата «Топы / Рейтинги»."""
from __future__ import annotations


def build_prompt(*, topic: str, scene_count: int, tone: str,
                 language: str = "ru", extra: str | None = None) -> str:
    items_count = scene_count - 1  # первая сцена — хук
    return f"""Сделай faceless-видео в формате ТОП-{items_count} (рейтинг с обратным отсчётом).

ТЕМА: {topic}

СТРУКТУРА (ровно {scene_count} сцен):
- Сцена 1 — ХУК: «Топ-{items_count} …, но #1 тебя удивит». Создай интригу.
- Далее по одному пункту в порядке УБЫВАНИЯ ({items_count}, {items_count - 1}, … , 1).
  Каждый пункт: короткое название + одна фраза «почему это круто/важно».
- Последний пункт (#1) — самый сильный, с усилением, и добавь мягкий CTA.

ТОН: {tone}. Энергично, ритмично, с интригой.
on_screen_title — обязательно с номером места: «#5», «#4» … «#1».
background_query (EN) — под каждый пункт свой релевантный сток-запрос.

{extra or ""}

Верни JSON строго по требуемой схеме."""
