"""
Общие части faceless-промптов: системный промпт + JSON-схема сцен.
"""
from __future__ import annotations

from typing import Any


FACELESS_SYSTEM_PROMPT = """Ты — сценарист коротких вертикальных faceless-видео (Reels/Shorts/TikTok) для автоматической машинной сборки. Голоса за кадром (TTS) + сток-видео на фоне + караоке-субтитры. Живого ведущего в кадре НЕТ.

ЖЁСТКИЕ ПРАВИЛА:
1. Отвечай СТРОГО валидным JSON без markdown (без ```json).
2. Все поля text и on_screen_title — СТРОГО НА РУССКОМ ЯЗЫКЕ.
3. Поле background_query — СТРОГО НА АНГЛИЙСКОМ (2–5 слов), т.к. это поисковый запрос к стоковым банкам (Pexels/Pixabay). Пример: "mars planet space", "city traffic night".
4. text каждой сцены — это то, что произнесёт диктор. Коротко, разговорно, без сложных придаточных (TTS должен звучать естественно). 1–3 предложения на сцену.
5. on_screen_title — короткий заголовок-плашка на экране (2–6 слов), может отличаться от text. Для перечислений используй цифры («ФАКТ 1», «#5»).
6. Первая сцена — сильный ХУК, который цепляет за 1–2 секунды.
7. Последняя сцена — короткий мягкий призыв (подпишись/сохрани), НЕ агрессивный.
8. Не выдумывай опасные/недостоверные факты в чувствительных темах (медицина, право, финансы) — держись общеизвестного.

ФОРМАТ ОТВЕТА:
{
  "title": "заголовок ролика (RU)",
  "hook": "текст хука первой сцены (RU)",
  "caption": "подпись под пост (RU, 1-2 предложения)",
  "hashtags": ["#тег", ...],   // 8-12 релевантных тегов на русском/англ
  "scenes": [
    {
      "index": 1,
      "text": "что говорит диктор (RU)",
      "on_screen_title": "плашка на экране (RU)",
      "background_query": "stock search query (EN)"
    }
  ]
}
"""


def build_faceless_schema(scene_count: int) -> dict[str, Any]:
    """
    JSON Schema для generate_json. Ровно scene_count сцен.
    """
    scene_item: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "index": {"type": "integer"},
            "text": {"type": "string"},
            "on_screen_title": {"type": "string"},
            "background_query": {"type": "string"},
        },
        "required": ["index", "text", "background_query"],
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "title": {"type": "string"},
            "hook": {"type": "string"},
            "caption": {"type": "string"},
            "hashtags": {"type": "array", "items": {"type": "string"}},
            "scenes": {
                "type": "array",
                "minItems": scene_count,
                "maxItems": scene_count,
                "items": scene_item,
            },
        },
        "required": ["title", "scenes"],
    }
