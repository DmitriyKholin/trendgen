from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.trend_item import TrendItem
from app.models.viral_analysis import ViralAnalysis
from app.models.brand import BrandProfile
from app.models.transcript import Transcript
from app.schemas.adaptation import GenerateAdaptationsRequest, AdaptationIdeaCreate
from app.crud.crud_adaptation import create_adaptation
from app.services.llm import get_llm_provider

SYSTEM_PROMPT = """Ты — креативный директор и сценарист коротких видео (Reels/TikTok/Shorts).
Твоя задача — взять успешный вирусный ролик и придумать 3 варианта адаптации под конкретную нишу/бренд.

ГЛАВНЫЙ ПРИНЦИП: ты обязан СОХРАНИТЬ ХАРАКТЕР И ЖАНР оригинала.
- Если оригинал — юмор/скетч, твои адаптации ТОЖЕ должны быть смешными.
- Если оригинал — эстетика/арт/атмосфера, адаптации должны быть эстетичными и атмосферными.
- Если оригинал — драма/эмоция, сохраняй эмоцию.
Ты адаптируешь ПАТТЕРН вовлечения, а не превращаешь всё в рекламу.

Отвечай строго валидным JSON, без markdown и лишнего текста. Все тексты — на русском языке."""

ADAPTATION_SCHEMA = {
    "type": "object",
    "properties": {
        "ideas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "Яркое короткое название идеи"
                    },
                    "description": {
                        "type": "string",
                        "description": "Суть адаптации: как начинается (хук), что происходит в кадре, как развивается. Опиши сцену живо и конкретно."
                    },
                    "risks": {
                        "type": "string",
                        "description": "Риски создания (например: 'Нужна сложная анимация', 'Юмор может не зайти взрослой ЦА'). Если нет — пиши 'Минимальные'."
                    }
                },
                "required": ["title", "description", "risks"]
            }
        }
    },
    "required": ["ideas"]
}


def _resolve_intent(video_type: str | None) -> dict[str, str]:
    """
    Определяет ХАРАКТЕР (intent) контента по выбранному video_type с фронта
    и возвращает директиву + жёсткие ограничения для промпта.
    """
    vt = (video_type or "").strip().lower()

    def block(intent: str, do: str, dont: str) -> dict[str, str]:
        return {"intent": intent, "do": do, "dont": dont}

    if any(k in vt for k in ["юмор", "вовлеч", "humor", "engage", "смеш", "скетч"]):
        return block(
            intent="ЮМОР / ВОВЛЕЧЕНИЕ",
            do="Идеи должны быть по-настоящему смешными, неожиданными, с панчлайном или комичной ситуацией. "
               "Цель — рассмешить и вовлечь, заставить досмотреть и переслать другу.",
            dont="СТРОГО ЗАПРЕЩЕНО делать рекламный/продающий тон. НЕ вставляй призывы 'купи', 'закажи', "
                 "'переходи по ссылке', 'оставь заявку'. Никаких перечислений преимуществ продукта. "
                 "Продукт/ниша могут появляться только как фон или объект шутки, а не как реклама.",
        )
    if any(k in vt for k in ["эстет", "арт", "art", "atmos", "атмосф", "красив", "aesthetic"]):
        return block(
            intent="ЭСТЕТИКА / АРТ / АТМОСФЕРА",
            do="Идеи должны быть визуально красивыми и атмосферными: свет, цвет, ритм, настроение, детали кадра. "
               "Упор на эмоцию и эстетическое удовольствие от просмотра.",
            dont="СТРОГО ЗАПРЕЩЕНО делать рекламный/продающий тон, вставлять CTA типа 'купи/закажи/подпишись'. "
                 "Никакого перечисления преимуществ. Продукт вплетается в эстетику органично, без 'продажи'.",
        )
    if any(k in vt for k in ["драм", "эмоц", "истори", "story", "drama", "трогат"]):
        return block(
            intent="ДРАМА / ЭМОЦИЯ / ИСТОРИЯ",
            do="Идеи должны цеплять эмоционально: конфликт, поворот, узнаваемая жизненная ситуация, катарсис.",
            dont="Не превращай в рекламу. Без навязчивых CTA и перечисления преимуществ продукта.",
        )
    if any(k in vt for k in ["польз", "эксп", "обуч", "how", "educ", "useful", "лайфхак"]):
        return block(
            intent="ПОЛЬЗА / ЭКСПЕРТНОСТЬ",
            do="Идеи должны давать конкретную пользу/инсайт/лайфхак, полезный целевой аудитории.",
            dont="Польза первична. Продажа не должна перекрывать ценность. Мягкий CTA допустим в конце, но не в каждой фразе.",
        )
    if any(k in vt for k in ["прода", "sale", "оффер", "реклам", "конверс"]):
        return block(
            intent="ПРОДАЖА / ОФФЕР",
            do="Здесь допустима продающая механика: боль → решение → оффер → призыв к действию.",
            dont="Даже здесь сохраняй вовлечение оригинала. Не делай скучный 'рекламный щит'.",
        )

    # Дефолт: если ничего не выбрано — сохраняем характер оригинала, но НЕ уходим в рекламу
    return block(
        intent="СОХРАНИТЬ ХАРАКТЕР ОРИГИНАЛА",
        do="Определи жанр оригинального ролика (юмор / эстетика / драма / польза) и сделай адаптации В ТОМ ЖЕ ЖАНРЕ.",
        dont="Не превращай контент в рекламу по умолчанию. Без навязчивых CTA и перечисления преимуществ продукта.",
    )


async def generate_adaptations_for_trend(
    db: AsyncSession,
    trend: TrendItem,
    analysis: ViralAnalysis,
    req: GenerateAdaptationsRequest,
    workspace_id: int
) -> list[Any]:

    # 1. Собираем данные бренда/фильтров
    if req.use_manual_filters:
        niche = req.niche or "Не указана"
        ca = ", ".join(req.target_audiences) if req.target_audiences else "Широкая аудитория"
        tone = req.tone_of_voice or "Нейтральный"
        brand_info = (
            f"Ниша: {niche}\n"
            f"Целевая аудитория (обязательно учти все группы): {ca}\n"
            f"Тон подачи: {tone}"
        )
        forbidden = None
    else:
        if not req.brand_profile_id:
            raise ValueError("Нужно выбрать бренд или включить ручную настройку фильтров")

        brand_res = await db.execute(select(BrandProfile).where(BrandProfile.id == req.brand_profile_id))
        brand = brand_res.scalar_one_or_none()
        if not brand:
            raise ValueError("Выбранный бренд не найден")

        req.niche = brand.niche or brand.name
        req.target_audiences = [brand.target_audience] if isinstance(brand.target_audience, str) else brand.target_audience
        req.tone_of_voice = brand.tone_of_voice
        forbidden = brand.forbidden_topics

        brand_info = (
            f"Бренд: {brand.name}\n"
            f"Ниша: {brand.niche or '—'}\n"
            f"Целевая аудитория: {brand.target_audience or '—'}\n"
            f"Тон подачи (Tone of Voice): {brand.tone_of_voice or '—'}"
        )

    # 2. Транскрипция видео
    transcript_res = await db.execute(
        select(Transcript).where(Transcript.trend_item_id == trend.id).order_by(Transcript.created_at.desc())
    )
    transcript_obj = transcript_res.scalars().first()
    transcript_text = transcript_obj.text if transcript_obj else "Транскрипция отсутствует."

    # 3. Визуальное описание (vision AI)
    visual_desc = trend.visual_description if trend.visual_description else "Визуальное описание отсутствует."

    # 4. Подсказки по формату производства (папки)
    format_hints = {
        "ai_video": "ЭТО НЕЙРОВИДЕО (AI-генерация). Упор на красивый визуал, диктора за кадром. Без живых актёров.",
        "cartoon": "ЭТО МУЛЬТИК (Анимация 2D/3D). Идеи, которые круто смотрятся в рисовке: персонажи, динамика, преувеличенные эмоции.",
        "live_video": "ЭТО ЖИВОЕ ВИДЕО. Человек в кадре, говорящая голова или POV. Упор на харизму и живые эмоции."
    }
    format_hint = format_hints.get(req.folder, "Адаптируй под обычный Reels.")

    # 5. Характер контента (главная директива)
    intent = _resolve_intent(req.video_type)

    # 6. Характер оригинала из viral-анализа
    why_it_works = (
        analysis.viral_mechanism.get('why_it_works', '')
        if isinstance(analysis.viral_mechanism, dict)
        else (analysis.viral_mechanism or '')
    )
    emotional = analysis.emotional_triggers
    if isinstance(emotional, (list, dict)):
        import json as _json
        emotional = _json.dumps(emotional, ensure_ascii=False)

    forbidden_line = ""
    if forbidden:
        forbidden_line = f"\nЗАПРЕЩЁННЫЕ ТЕМЫ БРЕНДА (не используй): {forbidden}"

    # 7. Финальный промпт
    prompt = f"""ХАРАКТЕР КОНТЕНТА (ГЛАВНОЕ ПРАВИЛО, ВАЖНЕЕ ВСЕГО ОСТАЛЬНОГО): {intent['intent']}

ЧТО ДЕЛАТЬ: {intent['do']}
ЧЕГО НЕЛЬЗЯ ДЕЛАТЬ: {intent['dont']}

---

ОРИГИНАЛЬНОЕ ВИДЕО (наследуй его жанр и энергетику):
Тема: {analysis.topic}
Хук: {analysis.hook}
Почему это вирусится: {why_it_works}
Эмоциональные триггеры оригинала: {emotional or "—"}

КОНТЕКСТ ОРИГИНАЛА:
Текст из видео (транскрипция): {transcript_text}
Что происходит в кадре (визуал): {visual_desc}

---

ПОД КОГО АДАПТИРУЕМ:
{brand_info}{forbidden_line}
Гео/Рынок: {req.geo or "—"}

ФОРМАТ ПРОИЗВОДСТВА:
{format_hint}

---

ЗАДАЧА:
Придумай ровно 3 РАЗНЫХ варианта адаптации этого тренда.
- Возьми из оригинала МЕХАНИКУ вовлечения (почему его досматривают) и его ЖАНР/ХАРАКТЕР.
- Перенеси это в контекст ниши/аудитории выше — но НЕ нарушая правило "ХАРАКТЕР КОНТЕНТА".
- Каждая идея должна отличаться по подходу (разные хуки/ситуации), а не быть тремя копиями одного.

Для каждой идеи дай: Title, Description (живо и конкретно), Risks. Всё на русском языке.
"""

    llm = get_llm_provider()
    response_data = await llm.generate_json(
        prompt,
        ADAPTATION_SCHEMA,
        system_prompt=SYSTEM_PROMPT,
        temperature=0.85,
        max_tokens=2500
    )

    ideas = response_data.get("ideas", [])
    if not ideas:
        raise ValueError("ИИ не смог сгенерировать идеи адаптации")

    created_ideas = []
    for idea in ideas[:3]:
        obj_in = AdaptationIdeaCreate(
            workspace_id=workspace_id,
            trend_item_id=trend.id,
            viral_analysis_id=analysis.id,
            niche=req.niche,
            target_audiences=req.target_audiences,
            tone_of_voice=req.tone_of_voice,
            video_type=req.video_type,
            geo=req.geo,
            folder=req.folder,
            title=idea["title"],
            description=idea["description"],
            risks=idea.get("risks", "Минимальные")
        )
        created = await create_adaptation(db, obj_in)
        created_ideas.append(created)

    return created_ideas
