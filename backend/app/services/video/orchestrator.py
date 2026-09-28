"""
Фаза 6.2 — Оркестратор: тема -> готовый ролик одним вызовом.

Соединяет весь конвейер:
  сценарий (Ф2) -> TTS (Ф3) -> фоны (Ф5.1) -> сабы (Ф4)
  -> музыка по mood (Ф5.2) -> settings_for_style -> compose_final (6.1)
"""
from __future__ import annotations

import os
import logging
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.video.formats import get_format
from app.services.video.styles import get_style
from app.services.video.script_gen import generate_faceless_script
from app.services.video.tts import synthesize_scenes
from app.services.video.background import get_backgrounds_for_scenes
from app.services.video.subtitles import build_karaoke_ass
from app.services.video.music import select_music
from app.services.video.composer import compose_final, settings_for_style

logger = logging.getLogger(__name__)

JOBS_ROOT = "uploads/jobs"


@dataclass
class AssembledVideo:
    video_path: str
    duration: float
    title: str
    caption: Optional[str]
    hashtags: Optional[list[str]]
    music_attribution: Optional[str]
    workdir: str
    meta: dict[str, Any] = field(default_factory=dict)


async def assemble_video(
    db: AsyncSession,
    *,
    workspace_id: int,
    topic: str,
    format_key: str,
    job_id: str,
    language: str = "ru",
    voice_override: Optional[str] = None,
    style_override: Optional[str] = None,
    seed: Optional[int] = None,
) -> AssembledVideo:
    """Один вызов: тема -> готовый mp4 + метаданные для публикации."""
    fmt = get_format(format_key)
    style = get_style(style_override or fmt.default_style)
    voice = voice_override or fmt.default_voice_ru
    seed = seed if seed is not None else (abs(hash(job_id)) % 100_000)

    workdir = os.path.join(JOBS_ROOT, str(job_id))
    os.makedirs(workdir, exist_ok=True)
    logger.info("assemble[%s]: topic=%r fmt=%s style=%s", job_id, topic,
                format_key, style.key)

    # --- 1) Сценарий (Ф2) ---
    script = await generate_faceless_script(
        db, workspace_id=workspace_id, topic=topic,
        format_key=format_key, language=language,
    )
    scenes = script.scenes
    if not scenes:
        raise RuntimeError(f"assemble[{job_id}]: сценарий без сцен")
    logger.info("assemble[%s]: сцен=%d", job_id, len(scenes))

    # --- 2) TTS (Ф3) — ВАЖНО: до фонов (меняет фактический duration) ---
    scenes, tts_results = await synthesize_scenes(
        scenes, out_dir=workdir, voice=voice,
    )

    # --- 3) Фоны (Ф5.1) — берут уже фактический duration ---
    scenes = await get_backgrounds_for_scenes(scenes, out_dir=workdir)

    # маппинг ключа голоса для композитора (он ждёт voice_path)
    for sc in scenes:
        sc.setdefault("voice_path", sc.get("voiceover_path"))

    # --- 4) Сабы (Ф4) — из голосов ---
    subs_path = os.path.join(workdir, "subs.ass")
    try:
        await build_karaoke_ass(
            scenes, style=style, out_path=subs_path, language=language,
        )
    except Exception as e:  # fail-soft: ролик без сабов лучше, чем упавший
        logger.warning("assemble[%s]: сабы пропущены (%s)", job_id, e)
        subs_path = None

    # --- 5) Музыка (Ф5.2) — по mood формата ---
    track = select_music(fmt.music_mood, seed=seed)
    music_path = track.path if track else None
    music_attr = track.attribution if track else None

    # --- 6) Настройки по стилю (разный вид) + хук из сценария ---
    settings = settings_for_style(style, seed=seed)
    hook_text = None
    if settings.enable_hook:
        # хук — отдельное поле GeneratedScript (Ф2, стр.186), фолбэк на title
        hook_text = (
            getattr(getattr(script, "script", None), "hook", None)
            or script.title or ""
        ).strip() or None

    # --- 7) Финальная сборка (6.1) ---
    out_path = os.path.join(workdir, "final.mp4")
    await compose_final(
        scenes, out_path=out_path, workdir=workdir,
        subs_path=subs_path,
        hook_text=hook_text, hook_style=style,
        music_path=music_path, settings=settings,
    )

    total = round(sum(float(sc.get("duration") or 0) for sc in scenes), 2)
    logger.info("assemble[%s]: готово %s (%.1fs)", job_id, out_path, total)

    return AssembledVideo(
        video_path=out_path,
        duration=total,
        title=script.title,
        caption=script.caption,
        hashtags=script.hashtags,
        music_attribution=music_attr,
        workdir=workdir,
        meta={
            "format": format_key, "style": style.key,
            "voice": voice, "music_mood": fmt.music_mood,
            "scenes": len(scenes), "seed": seed,
        },
    )
