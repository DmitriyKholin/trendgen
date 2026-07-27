from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.brand import BrandProfile
from app.models.transcript import Transcript
from app.models.trend_item import TrendItem
from app.models.viral_analysis import ViralAnalysis
from app.services.llm import get_llm_provider
from app.services.llm.prompts.viral_analysis import (
    SYSTEM_PROMPT,
    VIRAL_ANALYSIS_SCHEMA,
    build_viral_analysis_prompt,
)


async def _get_trend(db: AsyncSession, trend_item_id: int) -> TrendItem | None:
    q = (
        select(TrendItem)
        .where(TrendItem.id == trend_item_id)
        .options(selectinload(TrendItem.transcripts))
    )
    res = await db.execute(q)
    return res.scalar_one_or_none()


async def _get_brand(db: AsyncSession, workspace_id: int) -> BrandProfile | None:
    q = (
        select(BrandProfile)
        .where(BrandProfile.workspace_id == workspace_id)
        .order_by(BrandProfile.id.asc())
    )
    res = await db.execute(q)
    return res.scalars().first()


def _pick_transcript(trend: TrendItem) -> Transcript | None:
    completed = [t for t in (trend.transcripts or []) if t.status == "completed" and t.text]
    if completed:
        # берём самый свежий
        return sorted(completed, key=lambda t: t.id, reverse=True)[0]
    # fallback: любой с текстом
    with_text = [t for t in (trend.transcripts or []) if t.text]
    if with_text:
        return sorted(with_text, key=lambda t: t.id, reverse=True)[0]
    return None


def _map_llm_to_fields(data: dict[str, Any]) -> dict[str, Any]:
    hook_obj = data.get("hook") or {}
    if isinstance(hook_obj, dict):
        hook_text = hook_obj.get("text") or ""
        if hook_obj.get("type") or hook_obj.get("score") is not None:
            extra = []
            if hook_obj.get("type"):
                extra.append(str(hook_obj["type"]))
            if hook_obj.get("score") is not None:
                extra.append(f"score={hook_obj['score']}")
            if hook_obj.get("why_works"):
                extra.append(str(hook_obj["why_works"]))
            hook_value = hook_text
            if extra:
                hook_value = f"{hook_text} ({'; '.join(extra)})" if hook_text else "; ".join(extra)
        else:
            hook_value = hook_text
    else:
        hook_value = str(hook_obj) if hook_obj else None

    return {
        "hook": hook_value,
        "topic": data.get("topic"),
        "format_type": data.get("format_type"),
        "structure": data.get("structure"),
        "emotional_triggers": data.get("emotional_triggers"),
        "retention_mechanics": data.get("retention_mechanics"),
        "viral_mechanism": {
            "why_it_works": data.get("why_it_works"),
            "target_audience": data.get("target_audience"),
            "pain_or_desire": data.get("pain_or_desire"),
            "hook": hook_obj if isinstance(hook_obj, dict) else {"text": hook_value},
        },
        "adaptation_potential": data.get("how_to_adapt"),
        "risks": data.get("risks_of_copying"),
        "summary": data.get("summary"),
        "raw_response": data,
    }


async def run_viral_analysis(
    db: AsyncSession,
    *,
    analysis_id: int,
) -> ViralAnalysis:
    """
    Основная бизнес-логика анализа.
    Вызывается из background task.
    """
    res = await db.execute(
        select(ViralAnalysis).where(ViralAnalysis.id == analysis_id)
    )
    analysis = res.scalar_one_or_none()
    if not analysis:
        raise ValueError(f"ViralAnalysis {analysis_id} not found")

    analysis.status = "processing"
    analysis.error_message = None
    await db.commit()

    try:
        trend = await _get_trend(db, analysis.trend_item_id)
        if not trend:
            raise ValueError("Trend not found")

        transcript = _pick_transcript(trend)
        has_vision = bool(trend.visual_description and trend.visual_description.strip())
        
        # Разрешаем работу, если есть ИЛИ транскрипт с текстом, ИЛИ визуальное описание
        if not transcript and not has_vision:
            raise ValueError("Нет данных для анализа (нужен транскрипт с речью или визуальное описание видео)")

        brand = await _get_brand(db, trend.workspace_id)
        brand_dict = None
        if brand:
            brand_dict = {
                "name": brand.name,
                "tone_of_voice": brand.tone_of_voice,
                "target_audience": brand.target_audience,
            }

        prompt = build_viral_analysis_prompt(
            platform=trend.platform,
            url=trend.url,
            author_username=trend.author_username,
            caption=trend.caption,
            metrics={
                "views": trend.views,
                "likes": trend.likes,
                "comments": trend.comments,
                "shares": trend.shares,
                "saves": trend.saves,
                "author_followers_count": trend.author_followers_count,
                "trend_score": trend.trend_score,
            },
            transcript_text=transcript.text if transcript else '',
            visual_description=trend.visual_description,
            transcript_segments=transcript.segments if (transcript and isinstance(transcript.segments, list)) else None,
            brand=brand_dict,
        )

        llm = get_llm_provider()
        data = await llm.generate_json(
            prompt,
            VIRAL_ANALYSIS_SCHEMA,
            system_prompt=SYSTEM_PROMPT,
            temperature=0.2,
            max_tokens=2500,
        )
        if not isinstance(data, dict):
            raise RuntimeError("LLM вернул не dict")

        fields = _map_llm_to_fields(data)
        for k, v in fields.items():
            setattr(analysis, k, v)

        analysis.status = "completed"
        analysis.error_message = None

        if trend.status in ("new", "media_uploaded", "transcribed"):
            trend.status = "analyzed"
            db.add(trend)

        await db.commit()
        await db.refresh(analysis)
        return analysis

    except Exception as e:
        analysis.status = "failed"
        analysis.error_message = str(e)[:2000]
        await db.commit()
        await db.refresh(analysis)
        raise


async def enqueue_viral_analysis(
    db: AsyncSession,
    *,
    trend_item_id: int,
) -> ViralAnalysis:
    """
    Создаёт запись pending. Task кидается снаружи.
    """
    trend = await _get_trend(db, trend_item_id)
    if not trend:
        raise ValueError("Trend not found")

    transcript = _pick_transcript(trend)
    has_vision = bool(trend.visual_description and trend.visual_description.strip())
    
    # Разрешаем поставить в очередь, если есть ИЛИ транскрипт с текстом, ИЛИ визуальное описание
    if not transcript and not has_vision:
        raise ValueError("Сначала нужен транскрипт (с речью) или визуальное описание видео от ИИ")

    analysis = ViralAnalysis(
        trend_item_id=trend_item_id,
        status="pending",
    )
    db.add(analysis)
    await db.commit()
    await db.refresh(analysis)
    return analysis