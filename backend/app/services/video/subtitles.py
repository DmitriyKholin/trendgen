r"""
Анимированные субтитры .ass (Фаза 4).

Выделение активного слова (по стилю, _HIGHLIGHT_EFFECT_BY_STYLE):
  scale       — текст ОДНИМ цветом, произносимое слово «пружинит» размером
                (стиль современных Reels/CapCut). Дефолт для всех стилей.
  color_scale — цвет + размер (если захотим вернуть для какого-то стиля).
Плюс классический режим karaoke (\k-заливка) — оставлен на будущее.

Анимация плашек: fade (\fad) + pop-scale (\t) — интенсивность по стилю.

Whisper: переиспользуем singleton transcription_service Ветки 1
(свой вызов с word_timestamps=True, файл Ветки 1 не изменён).
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any, Optional

from app.services.transcription import transcription_service
from app.services.video.styles import VideoStylePreset


PLAY_RES_X = 1080
PLAY_RES_Y = 1920
WORDS_PER_LINE = 3

# Режим сабов по стилю: highlight (совр. Reels) / karaoke (заливка)
_MODE_BY_STYLE: dict[str, str] = {
    "minimal": "highlight",
    "neon": "highlight",
    "news": "highlight",
    "cinema": "highlight",
    "meme": "highlight",
}
_DEFAULT_MODE = "highlight"

# Чем выделять активное слово: "scale" (только размер, текст одним цветом)
# или "color_scale" (цвет + размер).
_HIGHLIGHT_EFFECT_BY_STYLE: dict[str, str] = {
    "minimal": "scale",
    "neon": "scale",
    "news": "scale",
    "cinema": "scale",
    "meme": "scale",
}
_DEFAULT_HIGHLIGHT_EFFECT = "scale"

# Насколько увеличивается активное слово (%)
_HIGHLIGHT_SCALE = 118

# Анимация плашки по стилю: (fade_in_ms, fade_out_ms, pop_from_scale)
_ANIMATION_BY_STYLE: dict[str, tuple[int, int, int]] = {
    "minimal": (100, 80, 92),
    "neon":    (80, 60, 85),
    "news":    (60, 50, 95),
    "cinema":  (180, 140, 100),
    "meme":    (50, 40, 78),
}
_DEFAULT_ANIMATION = (100, 80, 92)


@dataclass
class WordTiming:
    word: str
    start: float
    end: float


def _font_family_from_path(font_path: str) -> str:
    name = os.path.basename(font_path).lower()
    if "dejavusans" in name:
        return "DejaVu Sans"
    if "liberationsans" in name:
        return "Liberation Sans"
    if "liberationserif" in name:
        return "Liberation Serif"
    if "liberationmono" in name:
        return "Liberation Mono"
    return "DejaVu Sans"


def _ass_color(c: str) -> str:
    return c.rstrip("&")


def _ts(sec: float) -> str:
    if sec < 0:
        sec = 0.0
    cs = int(round(sec * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


async def transcribe_words(audio_path: str, language: str = "ru") -> list[WordTiming]:
    """Пословные тайминги через ту же модель Whisper (singleton Ветки 1)."""
    def _sync() -> list[WordTiming]:
        segments, _info = transcription_service.model.transcribe(
            audio_path,
            language=language,
            beam_size=5,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=300),
            condition_on_previous_text=False,
        )
        words: list[WordTiming] = []
        for seg in segments:
            for w in (seg.words or []):
                token = (w.word or "").strip()
                if not token:
                    continue
                words.append(WordTiming(
                    word=token,
                    start=round(float(w.start), 3),
                    end=round(float(w.end), 3),
                ))
        return words

    return await asyncio.to_thread(_sync)


def _build_ass_header(style: VideoStylePreset) -> str:
    font = _font_family_from_path(style.subtitle_font)
    bold = -1 if style.subtitle_bold else 0
    primary = _ass_color(style.subtitle_primary_color)
    secondary = _ass_color(style.subtitle_highlight_color)
    outline_c = _ass_color(style.subtitle_outline_color)
    return f"""[Script Info]
Title: TrendGen faceless subs
ScriptType: v4.00+
PlayResX: {PLAY_RES_X}
PlayResY: {PLAY_RES_Y}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Subs,{font},{style.subtitle_font_size},{primary},{secondary},{outline_c},&H80000000,{bold},0,0,0,100,100,0,0,1,{style.subtitle_outline},{style.subtitle_shadow},2,60,60,340,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _anim_tags(style_key: str) -> tuple[str, str]:
    """(fade_in_prefix, fade_out_prefix) для первого/последнего события строки."""
    fade_in, fade_out, pop_from = _ANIMATION_BY_STYLE.get(
        style_key, _DEFAULT_ANIMATION
    )
    # анимацию размера убрали (буквы больше не «прыгают») — только fade-in
    tags_in = f"\\fad({fade_in},0)"
    tags_out = f"\\fad(0,{fade_out})"
    return "{" + tags_in + "}", "{" + tags_out + "}"


def _highlight_line_events(
    chunk: list[WordTiming],
    offset: float,
    style: VideoStylePreset,
    first_prefix: str,
    last_prefix: str,
) -> list[str]:
    """
    Режим highlight: по одному Dialogue на каждое слово строки.
    effect=scale: весь текст одним цветом, активное слово крупнее.
    effect=color_scale: активное слово ещё и перекрашивается.
    """
    effect = _HIGHLIGHT_EFFECT_BY_STYLE.get(style.key, _DEFAULT_HIGHLIGHT_EFFECT)
    hl = _ass_color(style.subtitle_highlight_color)
    base = _ass_color(style.subtitle_primary_color)
    events: list[str] = []
    n = len(chunk)
    for i, w in enumerate(chunk):
        start = w.start + offset
        end = (chunk[i + 1].start if i + 1 < n else w.end) + offset
        if end <= start:
            end = start + 0.05

        parts: list[str] = []
        if i == 0:
            parts.append(first_prefix)
        if i == n - 1:
            parts.append(last_prefix)
        for j, other in enumerate(chunk):
            if j == i:
                if effect == "plain":
                    parts.append(f"{other.word} ")   # без подсветки вообще
                else:  # color / color_scale / scale -> ТОЛЬКО цвет (без роста)
                    parts.append(
                        f"{{\\c{hl}&}}{other.word}{{\\c{base}&}} "
                    )
            else:
                parts.append(f"{other.word} ")
        text = "".join(parts).rstrip()
        events.append(
            f"Dialogue: 0,{_ts(start)},{_ts(end)},Subs,,0,0,0,,{text}"
        )
    return events


def _karaoke_line_event(
    chunk: list[WordTiming],
    offset: float,
    first_prefix: str,
) -> str:
    r"""Режим karaoke: одна строка с \k-заливкой (классика)."""
    parts: list[str] = [first_prefix]
    prev_end = chunk[0].start
    for w in chunk:
        gap_cs = int(round((w.start - prev_end) * 100))
        if gap_cs > 0:
            parts.append(f"{{\\k{gap_cs}}}")
        dur_cs = max(1, int(round((w.end - w.start) * 100)))
        parts.append(f"{{\\k{dur_cs}}}{w.word} ")
        prev_end = w.end
    text = "".join(parts).rstrip()
    return (
        f"Dialogue: 0,{_ts(chunk[0].start + offset)},"
        f"{_ts(chunk[-1].end + offset)},Subs,,0,0,0,,{text}"
    )


def _words_to_dialogues(
    words: list[WordTiming],
    offset: float,
    style: VideoStylePreset,
) -> list[str]:
    mode = _MODE_BY_STYLE.get(style.key, _DEFAULT_MODE)
    first_prefix, last_prefix = _anim_tags(style.key)
    lines: list[str] = []
    for i in range(0, len(words), WORDS_PER_LINE):
        chunk = words[i:i + WORDS_PER_LINE]
        if mode == "highlight":
            lines.extend(_highlight_line_events(
                chunk, offset, style, first_prefix, last_prefix
            ))
        else:
            lines.append(_karaoke_line_event(chunk, offset, first_prefix))
    return lines


async def build_karaoke_ass(
    scenes: list[dict[str, Any]],
    *,
    style: VideoStylePreset,
    out_path: str,
    language: str = "ru",
) -> str:
    """Построить один .ass на весь ролик (сцены встык, offset накапливается)."""
    if not scenes:
        raise ValueError("build_karaoke_ass: пустой список сцен")

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

    dialogues: list[str] = []
    offset = 0.0
    for sc in scenes:
        audio = sc.get("voiceover_path")
        if not audio or not os.path.exists(audio):
            raise FileNotFoundError(
                f"Сцена {sc.get('index')}: нет аудио {audio} — сначала Фаза 3 (TTS)"
            )
        words = await transcribe_words(audio, language=language)
        if words:
            dialogues.extend(_words_to_dialogues(words, offset, style))
        else:
            start, end = offset, offset + float(sc.get("duration") or 3.0)
            text = (sc.get("text") or "").strip()
            if text:
                first_prefix, _ = _anim_tags(style.key)
                dialogues.append(
                    f"Dialogue: 0,{_ts(start)},{_ts(end)},Subs,,0,0,0,,{first_prefix}{text}"
                )
        offset += float(sc.get("duration") or 0.0)

    content = _build_ass_header(style) + "\n".join(dialogues) + "\n"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)
    return out_path
