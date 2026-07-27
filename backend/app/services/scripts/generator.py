from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.crud.crud_generated_script import create_generated_scripts_bulk
from app.models.brand import BrandProfile
from app.models.generated_script import GeneratedScript
from app.models.adaptation import AdaptationIdea
from app.models.transcript import Transcript
from app.models.trend_item import TrendItem
from app.models.viral_analysis import ViralAnalysis
from app.schemas.generated_script import GeneratedScriptCreate
from app.services.llm import get_llm_provider
from app.services.llm.prompts.script_generation import (
    SYSTEM_PROMPT,
    build_script_generation_prompt,
    build_script_generation_schema,
)

async def _get_trend(db: AsyncSession, trend_item_id: int) -> TrendItem | None:
    q = (
        select(TrendItem)
        .where(TrendItem.id == trend_item_id)
        .options(selectinload(TrendItem.transcripts))
    )
    res = await db.execute(q)
    return res.scalar_one_or_none()

# НОВАЯ ФУНКЦИЯ ДЛЯ ИДЕИ
async def _get_adaptation_idea(db: AsyncSession, idea_id: int) -> AdaptationIdea | None:
    q = select(AdaptationIdea).where(AdaptationIdea.id == idea_id)
    res = await db.execute(q)
    return res.scalar_one_or_none()

async def _get_viral_analysis(
    db: AsyncSession,
    *,
    trend_item_id: int,
    viral_analysis_id: int | None,
) -> ViralAnalysis | None:
    if viral_analysis_id is not None:
        q = select(ViralAnalysis).where(
            ViralAnalysis.id == viral_analysis_id,
            ViralAnalysis.trend_item_id == trend_item_id,
        )
        res = await db.execute(q)
        return res.scalar_one_or_none()

    q = (
        select(ViralAnalysis)
        .where(
            ViralAnalysis.trend_item_id == trend_item_id,
            ViralAnalysis.status == "completed",
        )
        .order_by(ViralAnalysis.id.desc())
        .limit(1)
    )
    res = await db.execute(q)
    return res.scalar_one_or_none()

def _pick_transcript(trend: TrendItem) -> Transcript | None:
    completed = [t for t in (trend.transcripts or []) if t.status == "completed" and t.text]
    if completed:
        return sorted(completed, key=lambda t: t.id, reverse=True)[0]
    with_text = [t for t in (trend.transcripts or []) if t.text]
    if with_text:
        return sorted(with_text, key=lambda t: t.id, reverse=True)[0]
    return None

def _viral_to_dict(analysis: ViralAnalysis) -> dict[str, Any]:
    return {
        "hook": analysis.hook,
        "topic": analysis.topic,
        "format_type": analysis.format_type,
        "structure": analysis.structure,
        "emotional_triggers": analysis.emotional_triggers,
        "retention_mechanics": analysis.retention_mechanics,
        "viral_mechanism": analysis.viral_mechanism,
        "adaptation_potential": analysis.adaptation_potential,
        "risks": analysis.risks,
        "summary": analysis.summary,
        "raw_response": analysis.raw_response,
    }

def _normalize_hashtags(raw: Any) -> list[str] | None:
    if not raw:
        return None
    if not isinstance(raw, list):
        return None
    out: list[str] = []
    for h in raw:
        if h is None:
            continue
        s = str(h).strip()
        if not s:
            continue
        if not s.startswith("#"):
            s = "#" + s.lstrip("#")
        out.append(s)
    return out or None

def _normalize_shot_list(raw: Any) -> list[dict[str, Any]] | None:
    if not raw or not isinstance(raw, list):
        return None
    shots: list[dict[str, Any]] = []
    for i, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            continue
        desc = (item.get("description") or "").strip()
        if not desc:
            continue
        shot = {
            "shot": int(item.get("shot") or i),
            "description": desc,
            "duration": float(item["duration"]) if item.get("duration") is not None else None,
        }
        if item.get("on_screen_text"):
            shot["on_screen_text"] = str(item["on_screen_text"])
        if item.get("camera_movement"):
            shot["camera_movement"] = str(item["camera_movement"])
        if item.get("optics_equipment"):
            shot["optics_equipment"] = str(item["optics_equipment"])
        if item.get("lighting"):
            shot["lighting"] = str(item["lighting"])
        if item.get("sound_design"):
            shot["sound_design"] = str(item["sound_design"])
            
        shots.append(shot)
    return shots or None

def _map_llm_scripts_to_creates(
    *,
    data: dict[str, Any],
    workspace_id: int,
    trend_item_id: int,
    viral_analysis_id: int | None,
    adaptation_idea_id: int | None, # НОВОЕ
    folder: str, # НОВОЕ
    fallback_duration: float | None,
) -> list[GeneratedScriptCreate]:
    scripts_raw = data.get("scripts")
    if not isinstance(scripts_raw, list) or not scripts_raw:
        raise RuntimeError("LLM не вернул scripts[]")

    # Автоматически проставляем тип в зависимости от папки
    script_type_map = {"live_video": "live", "ai_video": "ai", "cartoon": "cartoon"}
    default_script_type = script_type_map.get(folder, "live")

    result: list[GeneratedScriptCreate] = []
    for item in scripts_raw:
        if not isinstance(item, dict):
            continue
        title = (item.get("title") or "").strip()
        script_text = (item.get("script_text") or "").strip()
        if not title or not script_text:
            continue

        hook = (item.get("hook") or "").strip() or None
        script_type = item.get("script_type", default_script_type)

        est = item.get("estimated_duration")
        try:
            estimated_duration = float(est) if est is not None else fallback_duration
        except (TypeError, ValueError):
            estimated_duration = fallback_duration

        result.append(
            GeneratedScriptCreate(
                workspace_id=workspace_id,
                trend_item_id=trend_item_id,
                viral_analysis_id=viral_analysis_id,
                adaptation_idea_id=adaptation_idea_id,
                folder=folder,
                title=title[:500],
                script_type=script_type,
                hook=hook,
                script_text=script_text,
                cta=(item.get("cta") or None),
                caption=(item.get("caption") or None),
                hashtags=_normalize_hashtags(item.get("hashtags")),
                shot_list=_normalize_shot_list(item.get("shot_list")),
                estimated_duration=estimated_duration,
                status="draft",
            )
        )

    if not result:
        raise RuntimeError("После парсинга не осталось валидных сценариев")
    return result

async def generate_scripts_for_trend(
    db: AsyncSession,
    *,
    trend_item_id: int,
    adaptation_idea_id: int, # ТЕПЕРЬ ОБЯЗАТЕЛЬНО
    brand_profile_id: int | None = None, # Оставили для совместимости схем
    viral_analysis_id: int | None = None,
    count: int = 1,  
    platform: str | None = None,
    target_duration: float | None = None,
    goal: str | None = None,
    language: str | None = None,
    extra_instructions: str | None = None,
) -> list[GeneratedScript]:
    
    trend = await _get_trend(db, trend_item_id)
    if not trend:
        raise ValueError("Trend not found")

    idea = await _get_adaptation_idea(db, adaptation_idea_id)
    if not idea:
        raise ValueError("Adaptation Idea не найдена")

    transcript = _pick_transcript(trend)
    has_vision = bool(trend.visual_description and trend.visual_description.strip())
    
    if not transcript and not has_vision:
        raise ValueError("Нет данных для генерации сценария")

    analysis = await _get_viral_analysis(
        db,
        trend_item_id=trend_item_id,
        viral_analysis_id=viral_analysis_id,
    )
    if not analysis or analysis.status != "completed":
        raise ValueError("Нужен completed viral analysis.")

    # Генерируем brand_dict из Идеи (так как мы больше не зависим жестко от brand_profile)
    brand_dict = {
        "name": idea.niche or "Не указана",
        "niche": idea.niche or "Не указана",
        "tone_of_voice": idea.tone_of_voice or "Нейтральный",
        "target_audience": idea.target_audiences or ["Широкая аудитория"],
        "content_goals": goal or idea.video_type or "Вовлечение",
        "language": language or "Русский"
    }

    platform_value = (platform or trend.platform or "tiktok").lower()
    viral_dict = _viral_to_dict(analysis)

    # Добавляем данные Идеи в промпт
    idea_instructions = f"""
    ВНИМАНИЕ! Генерируй сценарий СТРОГО по этой утвержденной идее адаптации:
    НАЗВАНИЕ ИДЕИ: {idea.title}
    ОПИСАНИЕ ИДЕИ: {idea.description}
    ФОРМАТ/ТИП ПРОИЗВОДСТВА: {idea.folder} (Учти это при написании раскадровки).
    """
    final_extra = idea_instructions + "\n" + (extra_instructions or "")

    prompt = build_script_generation_prompt(
        count=count,
        platform=platform_value,
        target_duration=target_duration,
        goal=goal,
        language=brand_dict["language"],
        extra_instructions=final_extra,
        brand=brand_dict,
        viral=viral_dict,
        transcript_text=transcript.text if transcript else '',
        visual_description=trend.visual_description,
        trend_caption=trend.caption,
        trend_url=trend.url,
        content_intent=idea.video_type,
    )
    schema = build_script_generation_schema(count)

    llm = get_llm_provider()
    data = await llm.generate_json(
        prompt,
        schema,
        system_prompt=SYSTEM_PROMPT,
        temperature=0.7, 
        max_tokens=8000, 
    )
    
    if not isinstance(data, dict):
        raise RuntimeError("LLM вернул не dict")

    creates = _map_llm_scripts_to_creates(
        data=data,
        workspace_id=trend.workspace_id,
        trend_item_id=trend.id,
        viral_analysis_id=analysis.id,
        adaptation_idea_id=idea.id,
        folder=idea.folder,
        fallback_duration=target_duration,
    )

    if len(creates) > count:
        creates = creates[:count]
    
    if len(creates) < 1:
        raise RuntimeError(f"Слишком мало сценариев от LLM: {len(creates)}")

    scripts = await create_generated_scripts_bulk(db, creates)

    if trend.status in ("new", "media_uploaded", "transcribed", "analyzed"):
        trend.status = "scripts_generated"
        db.add(trend)
        await db.commit()
        await db.refresh(trend)

    return scripts