from __future__ import annotations
import json
from typing import Any

SYSTEM_PROMPT = """Ты — гениальный креативный продюсер, режиссёр-постановщик и сценарист. Твоя задача — проанализировать исходный материал и выдать феноменально подробные сценарии.

ГЛАВНЫЙ ПРИНЦИП: ты обязан СОХРАНИТЬ ХАРАКТЕР И ЖАНР, заданный в блоке "ХАРАКТЕР КОНТЕНТА".
- Если это юмор — сценарий должен быть по-настоящему смешным (панчлайны, комичные ситуации, тайминг шутки).
- Если это эстетика/арт — упор на визуал, атмосферу, свет, ритм, настроение.
- Если это драма/история — эмоция, конфликт, поворот.
Ты адаптируешь ПАТТЕРН вовлечения вирусного ролика, а не превращаешь всё в рекламу.

ВАЖНО: Отвечай СТРОГО валидным JSON без markdown-разметки типа ```json.
ВСЕ ТЕКСТЫ ВНУТРИ JSON ДОЛЖНЫ БЫТЬ СТРОГО НА РУССКОМ ЯЗЫКЕ.

ТРЕБОВАНИЯ К ФОРМАТАМ (script_type):
Если запрошена ЖИВАЯ СЪЕМКА (script_type: "live"):
- Текст для произношения: Указывай интонации (смеясь, шепотом, энергично).
- Ракурсы: Простые советы (например, "снимать снизу на телефон, шагая на камеру").
- Монтажные склейки: Указывай B-roll, перебивки, зумы.
- Динамика: Где сделать паузу, где ускорить речь.

Если запрошена AI-ГЕНЕРАЦИЯ (script_type: "ai"):
- Это должна быть максимально подробная покадровая экспликация до мелочей (для Runway, Kling, Sora).
- Плановость (shot_size): Крупный план / Средний / Общий и т.д.
- Камера (camera_movement): Медленный наезд (Dolly-in), панорамирование, FPV.
- Оптика (optics_equipment): РЕАЛЬНАЯ гипотетическая оптика (например: объектив 40mm, кинематографичное боке).

Если запрошен МУЛЬТФИЛЬМ / АНИМАЦИЯ (script_type: "animation"):
- Реальные камеры не нужны. Описывай ракурсы, движения камеры внутри 2D/3D сцены.
- Динамика: Акцент на движениях персонажей, мимике, преувеличенных реакциях.
- Стиль и гамма (в optics_equipment или lighting опиши стиль: вектор, 3D Pixar, аниме, яркие цвета).
- Окружение: Детализация фона, элементы, которые удерживают внимание.

ПРАВИЛО ПРИЗЫВА (CTA):
- Поле "cta" НЕ обязано быть продающим. Если характер контента — юмор/эстетика/драма, оставь cta пустым ("") или сделай мягкий, ненавязчивый (например: "Сохрани, если было забавно").
- ЗАПРЕЩЕНО вставлять агрессивные "купи/закажи/оставь заявку", если это не характер "ПРОДАЖА / ЛИДЫ".

ПРАВИЛО КОЛИЧЕСТВА КАДРОВ: Количество кадров в shot_list должно строго соответствовать целевой длительности видео (в среднем 1 кадр на 2-4 секунды).
У каждого сценария должно быть 10-15 релевантных хештегов.
"""


def build_script_generation_schema(count: int) -> dict[str, Any]:
    script_item: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "title": {"type": "string"},
            "script_type": {
                "type": "string",
                "enum": ["live", "ai", "animation"]
            },
            "hook": {"type": "string"},
            "hook_type": {"type": "string"},
            "angle": {"type": "string"},
            "script_text": {"type": "string"},
            "cta": {"type": "string"},
            "caption": {"type": "string"},
            "hashtags": {"type": "array", "items": {"type": "string"}},
            "shot_list": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "shot": {"type": "integer"},
                        "shot_size": {"type": "string"},
                        "description": {"type": "string"},
                        "duration": {"type": "number"},
                        "camera_movement": {"type": "string"},
                        "optics_equipment": {"type": "string"},
                        "lighting": {"type": "string"},
                        "sound_design": {"type": "string"},
                        "on_screen_text": {"type": "string"},
                    },
                    "required": ["shot", "description", "duration"],
                },
            },
            "estimated_duration": {"type": "number"},
            "format_type": {"type": "string"},
        },
        # cta убран из required — теперь он опционален
        "required": ["title", "script_type", "hook", "script_text", "caption", "hashtags", "shot_list", "estimated_duration"],
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "scripts": {
                "type": "array",
                "minItems": count,
                "maxItems": count,
                "items": script_item,
            }
        },
        "required": ["scripts"],
    }


def _fmt_json(value: Any, fallback: str = "нет данных") -> str:
    if value is None:
        return fallback
    if isinstance(value, str):
        return value.strip() or fallback
    try:
        return json.dumps(value, ensure_ascii=False, indent=2)
    except Exception:
        return str(value)


def _resolve_intent_block(content_intent: str | None) -> str:
    """
    Формирует директиву 'ХАРАКТЕР КОНТЕНТА' для промпта сценария
    на основе того же video_type, что выбирается при генерации идеи.
    """
    vt = (content_intent or "").strip().lower()

    def block(name: str, do: str, dont: str) -> str:
        return (
            f"ХАРАКТЕР КОНТЕНТА (ГЛАВНОЕ ПРАВИЛО, ВАЖНЕЕ ОСТАЛЬНОГО): {name}\n"
            f"ЧТО ДЕЛАТЬ: {do}\n"
            f"ЧЕГО НЕЛЬЗЯ: {dont}"
        )

    if any(k in vt for k in ["юмор", "вовлеч", "humor", "engage", "смеш", "скетч"]):
        return block(
            "ЮМОР / ВОВЛЕЧЕНИЕ",
            "Сценарий должен быть по-настоящему смешным: панчлайн, комичная ситуация, неожиданный поворот. "
            "Реплики и текст на экране — с юмором. Цель: рассмешить и заставить досмотреть/переслать.",
            "СТРОГО ЗАПРЕЩЕНО делать рекламный/продающий тон, вставлять 'купи/закажи/оставь заявку'. "
            "cta оставь пустым или сделай мягким и смешным. Продукт — только как фон или объект шутки.",
        )
    if any(k in vt for k in ["эстет", "арт", "art", "atmos", "атмосф", "красив", "aesthetic"]):
        return block(
            "ЭСТЕТИКА / АРТ / АТМОСФЕРА",
            "Упор на визуал: свет, цвет, композиция, ритм монтажа, настроение. Текста минимум, он поэтичный/атмосферный. "
            "В shot_list детально прописывай lighting и optics_equipment.",
            "СТРОГО ЗАПРЕЩЕНО делать рекламу и агрессивные CTA. cta пустой или мягкий. "
            "Никакого перечисления преимуществ продукта.",
        )
    if any(k in vt for k in ["драм", "эмоц", "истори", "story", "drama", "трогат"]):
        return block(
            "ДРАМА / ИСТОРИЯ / ЭМОЦИЯ",
            "Сценарий должен цеплять эмоционально: конфликт, узнаваемая ситуация, поворот, катарсис.",
            "Не превращай в рекламу. Без навязчивых CTA и перечисления преимуществ продукта.",
        )
    if any(k in vt for k in ["польз", "эксп", "обуч", "how", "educ", "useful", "лайфхак"]):
        return block(
            "ПОЛЬЗА / ЭКСПЕРТНОСТЬ",
            "Дай конкретную пользу/инсайт/лайфхак. Структура: проблема → быстрый ценный ответ → детали.",
            "Польза первична. Мягкий CTA допустим в конце, но не в каждой фразе.",
        )
    if any(k in vt for k in ["прода", "sale", "оффер", "реклам", "конверс", "лид"]):
        return block(
            "ПРОДАЖА / ЛИДЫ",
            "Здесь допустима продающая механика: боль → решение → оффер → чёткий CTA в cta.",
            "Даже здесь сохраняй вовлечение оригинала. Не делай скучный 'рекламный щит'.",
        )

    # Дефолт — сохранить характер оригинала, не уходить в рекламу
    return block(
        "СОХРАНИТЬ ХАРАКТЕР ОРИГИНАЛА",
        "Определи жанр оригинального ролика (юмор / эстетика / драма / польза) и напиши сценарий В ТОМ ЖЕ ЖАНРЕ.",
        "Не превращай контент в рекламу по умолчанию. Без навязчивых CTA и перечисления преимуществ продукта.",
    )


def build_script_generation_prompt(
    *,
    count: int,
    platform: str,
    target_duration: float | None,
    goal: str | None,
    language: str | None,
    extra_instructions: str | None,
    brand: dict[str, Any],
    viral: dict[str, Any],
    transcript_text: str,
    visual_description: str | None,
    trend_caption: str | None,
    trend_url: str | None = None,
    content_intent: str | None = None,   # НОВОЕ: характер контента (video_type идеи)
) -> str:
    lang = language or brand.get("language") or "ru"
    dur = int(target_duration) if target_duration else 30
    goal_txt = goal or "адаптировать вирусный паттерн под бренд, сохранив его характер"

    min_shots = max(6, int(dur / 4))

    intent_block = _resolve_intent_block(content_intent)

    return f"""{intent_block}

======================================================================

Сгенерируй ровно {count} РАЗНЫХ подробных сценариев.

## Задача
- Платформа: {platform}
- Длительность: {dur} секунд. Сделай МИНИМУМ {min_shots} микрокадров в shot_list!
- Язык: СТРОГО РУССКИЙ (переводи всё на русский язык).
- Цель: {goal_txt}

## Brand profile (КРИТИЧЕСКИ ВАЖНО)
- Название бренда: {brand.get("name")}
- Ниша: {brand.get("niche") or "—"}
- Tone of Voice: {brand.get("tone_of_voice") or "—"}
- Целевая аудитория (УЧИТЫВАТЬ ВСЕ ГРУППЫ): {brand.get("target_audience") or "—"}
- Продукты: {_fmt_json(brand.get("products"))}

ПРАВИЛА ИСПОЛЬЗОВАНИЯ БРЕНДА:
1. НЕ ДЕЛАЙ сценарий буквально про само название бренда. Название бренда — это просто автор.
2. Суть ролика должна закрывать БОЛИ целевой аудитории через призму НИШИ бренда — НО не нарушая блок "ХАРАКТЕР КОНТЕНТА" выше.
3. Обязательно комбинируй/чередуй разные сегменты целевой аудитории в разных вариантах сценария. Не зацикливайся на первой аудитории.
4. Бери из оригинального вирусного видео МЕХАНИКУ (почему оно досмотрено) и его ЖАНР, но адаптируй смысл под нишу бренда.

## Что происходит в оригинальном видео
{visual_description or "Нет описания."}

## Что говорят в видео
{transcript_text or "Музыка/без слов."}

## Extra instructions
{extra_instructions or "нет"}

Выдай массив JSON со сценариями. МАКСИМАЛЬНО ПОДРОБНО до мелочей. Помни: блок "ХАРАКТЕР КОНТЕНТА" важнее всего.
"""
