"""
Абстракция TTS-провайдеров (Фаза 3.1).

По аналогии с services/llm/base.py: бизнес-логика (pipeline рендера)
зависит только от интерфейса TTSProvider, а не от edge-tts напрямую.
Это позволит на платных тарифах подключить OpenAI TTS / ElevenLabs,
не трогая конвейер.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class TTSResult:
    """Результат озвучки одного сегмента."""
    audio_path: str          # путь к .mp3
    duration: float          # фактическая длительность, сек
    voice: str               # использованный голос
    text: str                # озвученный текст


class TTSProvider(ABC):
    """Интерфейс TTS-провайдера."""

    @abstractmethod
    async def synthesize(
        self,
        text: str,
        out_path: str,
        *,
        voice: Optional[str] = None,
        rate: str = "+0%",
        pitch: str = "+0Hz",
    ) -> TTSResult:
        """
        Озвучить text, сохранить в out_path (.mp3), вернуть TTSResult
        с ФАКТИЧЕСКОЙ длительностью.
        """
        ...

    @abstractmethod
    async def list_voices(self, language: str = "ru") -> list[dict]:
        """Список доступных голосов (для UI выбора)."""
        ...

    @property
    @abstractmethod
    def default_voice(self) -> str:
        """Голос по умолчанию для провайдера."""
        ...
