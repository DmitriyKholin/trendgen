"""
TTS-сервис faceless-конвейера (Фаза 3.1).

Публичный API:
  get_tts_provider()          — фабрика (читает TTS_PROVIDER из .env)
  synthesize_scenes(...)      — ПОСЕГМЕНТНАЯ озвучка: каждая сцена -> свой .mp3,
                                длительность сцены обновляется по факту (ffprobe).

Посегментность даёт точный тайминг: composer (Фаза 6) кладёт фон под
каждый сегмент ровно на его реальную длину — нет рассинхрона аудио/видео.
"""
from __future__ import annotations

import os
from typing import Any, Optional

from app.services.video.tts_base import TTSProvider, TTSResult
from app.services.video.tts_edge import EdgeTTSProvider


def get_tts_provider(provider_name: Optional[str] = None) -> TTSProvider:
    """
    Фабрика TTS. Сейчас: edge. Позже: openai / elevenlabs (платные тарифы).
    """
    name = (provider_name or os.getenv("TTS_PROVIDER", "edge")).lower()

    if name == "edge":
        return EdgeTTSProvider()

    raise ValueError(
        f"Неизвестный TTS provider: {name}. Доступно: edge"
    )


async def synthesize_scenes(
    scenes: list[dict[str, Any]],
    *,
    out_dir: str,
    voice: Optional[str] = None,
    provider: Optional[TTSProvider] = None,
    filename_prefix: str = "scene",
) -> tuple[list[dict[str, Any]], list[TTSResult]]:
    """
    Озвучить список сцен посегментно.

    Вход: scenes[] (из script_gen: {index, text, duration, ...}).
    Делает: для каждой сцены -> {out_dir}/{prefix}_{index}.mp3,
            обновляет scene['duration'] и scene['voiceover_path'] по факту.
    Возврат: (обновлённые scenes, список TTSResult).

    scenes НЕ мутируем на месте — возвращаем новый список (чистота).
    """
    tts = provider or get_tts_provider()
    os.makedirs(out_dir, exist_ok=True)

    updated: list[dict[str, Any]] = []
    results: list[TTSResult] = []

    for sc in scenes:
        text = (sc.get("text") or "").strip()
        if not text:
            continue
        idx = int(sc.get("index") or (len(updated) + 1))
        out_path = os.path.join(out_dir, f"{filename_prefix}_{idx:02d}.mp3")

        res = await tts.synthesize(text, out_path, voice=voice)
        results.append(res)

        new_sc = dict(sc)
        new_sc["duration"] = res.duration          # ФАКТИЧЕСКАЯ длина
        new_sc["voiceover_path"] = res.audio_path
        new_sc["voice"] = res.voice
        updated.append(new_sc)

    if not updated:
        raise RuntimeError("TTS: не удалось озвучить ни одной сцены")

    return updated, results


def total_duration(results: list[TTSResult]) -> float:
    """Суммарная длительность озвучки (сек)."""
    return round(sum(r.duration for r in results), 3)
