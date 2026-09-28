"""
Подбор фоновой музыки по настроению (Фаза 5.2).

music.py ТОЛЬКО ВЫБИРАЕТ трек (путь + attribution) из assets/music/manifest.json.
Сам микс с голосом и ducking (приглушение под речь) выполняется в composer
(Фаза 6) — единообразно с background/branding: сервисы 5.x добывают ресурсы,
композитор монтирует.

Манифест: assets/music/manifest.json
  {
    "tracks": [
      {"file": "epic_01.mp3", "mood": "epic", "source": "pixabay", "attribution": null},
      {"file": "cipher.mp3",  "mood": "dramatic", "source": "incompetech",
       "attribution": "Music: Kevin MacLeod (incompetech.com), CC BY 4.0"}
    ]
  }

Если папка пуста / трек не найден -> возвращаем None (рендер без музыки).
"""
from __future__ import annotations

import json
import os
import random
from dataclasses import dataclass
from typing import Optional

MUSIC_DIR = "assets/music"
MANIFEST = os.path.join(MUSIC_DIR, "manifest.json")

# Соответствие "настроение формата" -> список приемлемых mood-тегов музыки
# (в порядке приоритета). mood формата приходит из пресетов Фазы 2 / стиля.
_MOOD_FALLBACKS: dict[str, list[str]] = {
    "energetic": ["energetic", "upbeat", "epic"],
    "upbeat":    ["upbeat", "energetic", "calm"],
    "calm":      ["calm", "ambient", "cinematic"],
    "ambient":   ["ambient", "calm", "cinematic"],
    "epic":      ["epic", "cinematic", "dramatic"],
    "cinematic": ["cinematic", "epic", "calm"],
    "dramatic":  ["dramatic", "cinematic", "epic"],
    "news":      ["dramatic", "cinematic", "ambient"],
    "comedic":   ["comedic", "upbeat", "energetic"],
}
_DEFAULT_MOOD_CHAIN = ["calm", "ambient", "cinematic", "epic", "energetic"]


@dataclass
class MusicTrack:
    path: str
    mood: str
    source: str
    attribution: Optional[str]  # если не None -> дописать в caption поста


def _load_manifest() -> list[dict]:
    if not os.path.exists(MANIFEST):
        return []
    try:
        with open(MANIFEST, encoding="utf-8") as f:
            data = json.load(f)
        return data.get("tracks", []) or []
    except (json.JSONDecodeError, OSError):
        return []


def _tracks_by_mood(tracks: list[dict], mood: str) -> list[dict]:
    out = []
    for t in tracks:
        if (t.get("mood") or "").lower() != mood.lower():
            continue
        path = os.path.join(MUSIC_DIR, t.get("file", ""))
        if t.get("file") and os.path.exists(path) and os.path.getsize(path) > 0:
            out.append(t)
    return out


def select_music(mood: str = "calm", *, seed: Optional[int] = None) -> Optional[MusicTrack]:
    """
    Выбрать трек под настроение. Идём по цепочке фолбэков mood'ов.
    None -> подходящей музыки нет (рендер без музыки — это ОК).
    """
    tracks = _load_manifest()
    if not tracks:
        return None

    chain = _MOOD_FALLBACKS.get((mood or "").lower(), _DEFAULT_MOOD_CHAIN)
    rng = random.Random(seed)

    for m in chain:
        candidates = _tracks_by_mood(tracks, m)
        if candidates:
            chosen = rng.choice(candidates)
            return MusicTrack(
                path=os.path.join(MUSIC_DIR, chosen["file"]),
                mood=chosen.get("mood", m),
                source=chosen.get("source", "unknown"),
                attribution=chosen.get("attribution"),
            )

    # цепочка не дала результата — берём любой валидный трек
    for t in tracks:
        path = os.path.join(MUSIC_DIR, t.get("file", ""))
        if t.get("file") and os.path.exists(path) and os.path.getsize(path) > 0:
            return MusicTrack(
                path=path,
                mood=t.get("mood", "unknown"),
                source=t.get("source", "unknown"),
                attribution=t.get("attribution"),
            )
    return None


def list_available_moods() -> list[str]:
    """Какие настроения реально доступны (есть файлы)."""
    tracks = _load_manifest()
    moods = set()
    for t in tracks:
        path = os.path.join(MUSIC_DIR, t.get("file", ""))
        if t.get("file") and os.path.exists(path) and os.path.getsize(path) > 0:
            moods.add((t.get("mood") or "").lower())
    return sorted(m for m in moods if m)
