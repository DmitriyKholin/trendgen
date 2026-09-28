"""
edge-tts провайдер (бесплатный TTS от Microsoft Edge).

- Асинхронный (не блокирует event loop).
- Длительность .mp3 меряем через ffprobe.
- RETRY: edge-tts 7.x периодически отдаёт пустой поток (NoAudioReceived)
  на нестабильном соединении с Microsoft — это флапающий баг, не связанный
  с параметрами. Лечится повторами со свежим Communicate.
"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Optional

import edge_tts
from edge_tts.exceptions import NoAudioReceived

from app.services.video.tts_base import TTSProvider, TTSResult


DEFAULT_VOICE_RU = "ru-RU-DmitryNeural"

_ZERO_RATE = {"", "+0%", "-0%", "0%"}
_ZERO_PITCH = {"", "+0Hz", "-0Hz", "0Hz"}

# Retry-политика (флап edge-tts / сеть Microsoft)
_MAX_ATTEMPTS = 4
_RETRY_DELAY_SEC = 1.5


async def _probe_duration(path: str) -> float:
    proc = await asyncio.create_subprocess_exec(
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json", path,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(
            f"ffprobe failed ({proc.returncode}): {err.decode(errors='ignore')[:300]}"
        )
    try:
        data = json.loads(out.decode(errors="ignore"))
        return float(data["format"]["duration"])
    except (ValueError, KeyError, TypeError) as e:
        raise RuntimeError(f"ffprobe: не удалось прочитать длительность: {e}")


class EdgeTTSProvider(TTSProvider):
    def __init__(self, default_voice: str = DEFAULT_VOICE_RU):
        self._default_voice = default_voice

    @property
    def default_voice(self) -> str:
        return self._default_voice

    async def synthesize(
        self,
        text: str,
        out_path: str,
        *,
        voice: Optional[str] = None,
        rate: str = "+0%",
        pitch: str = "+0Hz",
    ) -> TTSResult:
        text = (text or "").strip()
        if not text:
            raise ValueError("TTS: пустой текст")

        used_voice = voice or self._default_voice
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

        kwargs: dict[str, str] = {}
        if rate and rate.strip() not in _ZERO_RATE:
            kwargs["rate"] = rate.strip()
        if pitch and pitch.strip() not in _ZERO_PITCH:
            kwargs["pitch"] = pitch.strip()

        last_err: Optional[Exception] = None
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                # удаляем возможный пустой файл от прошлой попытки
                if os.path.exists(out_path):
                    os.remove(out_path)

                communicate = edge_tts.Communicate(text, used_voice, **kwargs)
                await communicate.save(out_path)

                if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
                    duration = await _probe_duration(out_path)
                    return TTSResult(
                        audio_path=out_path,
                        duration=round(duration, 3),
                        voice=used_voice,
                        text=text,
                    )
                # пустой файл — считаем неудачей, повторяем
                last_err = RuntimeError("empty audio (0 bytes)")
            except (NoAudioReceived, RuntimeError, Exception) as e:
                last_err = e

            if attempt < _MAX_ATTEMPTS:
                await asyncio.sleep(_RETRY_DELAY_SEC * attempt)

        raise RuntimeError(
            f"TTS: не удалось озвучить после {_MAX_ATTEMPTS} попыток "
            f"(голос {used_voice}, kwargs={kwargs}). "
            f"Последняя ошибка: {last_err}"
        )

    async def list_voices(self, language: str = "ru") -> list[dict]:
        voices = await edge_tts.list_voices()
        lang = (language or "").lower()
        result = []
        for v in voices:
            locale = (v.get("Locale") or "").lower()
            if not lang or locale.startswith(lang):
                result.append({
                    "name": v.get("ShortName"),
                    "gender": v.get("Gender"),
                    "locale": v.get("Locale"),
                    "friendly": v.get("FriendlyName"),
                })
        return result
