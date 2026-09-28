"""
Композитор (Фаза 6.1): финальная сборка faceless-ролика единым ffmpeg-проходом.

Модульно: render_scene() готовит клипы сцен, compose_final() собирает
(склейка/xfade-переходы + сабы + вотермарка + голос + музыка с ducking).

Синхронизация при xfade: сценам (кроме последней) рендерим хвост
+transition_duration, offset перехода = граница реальных длительностей ->
таймлайн голоса/сабов не смещается ни на кадр.
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any, Optional

from app.services.video.branding import WatermarkSpec

TARGET_W, TARGET_H = 1080, 1920
FPS = 30


@dataclass
class ComposeSettings:
    transitions: bool = False          # xfade между сценами
    transition_duration: float = 0.4
    transition_type: str = "fade"      # fade | wipeleft | slideup | circleopen...
    ken_burns_photos: bool = True      # zoompan на фото-фонах (иначе статика)
    ken_burns_videos: bool = False     # лёгкий зум на видео-фонах
    # киношные оверлеи (пункт б)
    cinematic_grade: bool = False   # контраст/сатурация/тёплый тон
    vignette: bool = False          # затемнение краёв
    film_grain: bool = False        # лёгкое зерно
    music_volume: float = 0.22
    ducking: bool = True               # приглушение музыки под голос
    enable_hook: bool = True           # «вау»-заголовок (не для news)
    zoom_punch: bool = False           # резкий толчок-зум в начале сцены
    punch_strength: float = 0.14
    flash_transitions: bool = False    # белая вспышка на стыке сцен
    flash_alpha: float = 0.5


_STYLE_PRESETS = {
    # style -> базовый набор (переходы/зум/грейд), детали доберём seed'ом
    "cinematic": dict(cinematic_grade=True, vignette=True, film_grain=True,
                      transition_type="mix", ken_burns_videos=True),
    "dynamic":   dict(cinematic_grade=True, vignette=False, film_grain=False,
                      transition_type="mix", ken_burns_videos=True),
    "clean":     dict(cinematic_grade=False, vignette=False, film_grain=False,
                      transition_type="fade", ken_burns_videos=False),
    "retro":     dict(cinematic_grade=True, vignette=True, film_grain=True,
                      transition_type="fade", ken_burns_videos=True),
}
_TRANSITION_POOLS = {
    0: ["fade", "slideup", "wipeleft", "circleopen"],
    1: ["slideleft", "smoothup", "fade", "circleclose"],
    2: ["wiperight", "slidedown", "fade", "radial"],
}


def settings_for_style(style, seed: int = 0) -> "ComposeSettings":
    """Пункт «разные эффекты у разных роликов»: стиль задаёт базу,
    seed крутит детали (пул переходов, сила зерна/зума) -> ролики не клоны."""
    import random
    rng = random.Random(seed)
    key = getattr(style, "key", style)   # VideoStylePreset или строка

    # каждый стиль -> свой характер эффектов:
    PROFILE = {
        "cinema":  dict(cinematic_grade=True,  vignette=True,  film_grain=True,
                        ken_burns_videos=True,  hook=True,  flash=True),
        "neon":    dict(cinematic_grade=True,  vignette=False, film_grain=False,
                        ken_burns_videos=True,  hook=True),
        "news":    dict(cinematic_grade=False, vignette=False, film_grain=False,
                        ken_burns_videos=False, hook=False),  # новости — строго
        "meme":    dict(cinematic_grade=False, vignette=False, film_grain=False,
                        ken_burns_videos=True,  hook=True),
        "minimal": dict(cinematic_grade=False, vignette=True,  film_grain=False,
                        ken_burns_videos=False, hook=True),
    }
    prof = PROFILE.get(key, PROFILE["cinema"])
    st = ComposeSettings(
        transitions=True, ducking=True,
        cinematic_grade=prof["cinematic_grade"], vignette=prof["vignette"],
        film_grain=prof["film_grain"], ken_burns_videos=prof["ken_burns_videos"],
    )
    # переход берём ИЗ СТИЛЯ (у тебя есть xfade_transition/xfade_duration)
    st.transition_type = getattr(style, "xfade_transition", "fade")
    st.transition_duration = getattr(style, "xfade_duration", 0.4)
    # seed крутит детали -> два ролика одного стиля НЕ клоны:
    st._grain = rng.choice([2, 3, 4]) if prof["film_grain"] else 0
    st._kb_strength = rng.choice([0.05, 0.06, 0.08])
    st._trans_pool = _TRANSITION_POOLS[seed % len(_TRANSITION_POOLS)]
    st.enable_hook = prof["hook"]        # новости без хука, cinema с хуком
    st.flash_transitions = prof.get("flash", False)
    if st.flash_transitions:
        st.transition_duration = min(st.transition_duration, 0.45)  # резче
    return st


# Правило фабрики: ffmpeg под низким приоритетом + лимит потоков,
# чтобы тяжёлый рендер не душил соседние проекты на общем сервере.
_FFMPEG_THREADS = max(1, (os.cpu_count() or 2) // 2)


async def _run_ffmpeg(args: list[str]) -> None:
    # nice -n 15  -> низший CPU-приоритет (соседи всегда впереди)
    # ionice -c 3 -> idle I/O-класс (не мешаем диску соседей)
    # -threads N  -> кодек берёт половину ядер, не все
    proc = await asyncio.create_subprocess_exec(
        "nice", "-n", "15", "ionice", "-c", "3",
        "ffmpeg", "-y", "-v", "error",
        "-threads", str(_FFMPEG_THREADS), *args,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {err.decode(errors='ignore')[:500]}")


KB_MODES = ("in", "out", "pan_right", "pan_left")


def apply_ken_burns(duration: float, strength: float = 0.12,
                    mode: str = "in") -> str:
    """Ken Burns: зум-ин/зум-аут/панорамы — чередуются по сценам."""
    frames = max(int(duration * FPS), 1)
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if mode == "out":
        z, x, y = f"max({1 + strength}-{strength}*on/{frames},1.0)", cx, cy
    elif mode == "pan_right":
        z, x, y = f"{1 + strength}", f"(iw-iw/zoom)*on/{frames}", cy
    elif mode == "pan_left":
        z, x, y = f"{1 + strength}", f"(iw-iw/zoom)*(1-on/{frames})", cy
    else:  # "in"
        z, x, y = f"min(1+{strength}*on/{frames},{1 + strength})", cx, cy
    return (f"zoompan=z='{z}':x='{x}':y='{y}':"
            f"d=1:s={TARGET_W}x{TARGET_H}:fps={FPS}")


def apply_overlays(s: "ComposeSettings") -> str:
    """Пункт б: цепочка киношных фильтров по флагам (или пусто)."""
    chain = []
    if s.cinematic_grade:
        chain.append("eq=contrast=1.06:saturation=1.12:brightness=0.01")
        # мягкий teal-orange: приподнять тёплые, притемнить синие тени
        chain.append("curves=r='0/0 0.5/0.53 1/1':b='0/0.03 0.5/0.47 1/0.97'")
    if s.vignette:
        chain.append("vignette=PI/5")
    if s.film_grain:
        g = getattr(s, "_grain", 3)   # мягче по умолчанию (было 6)
        chain.append(f"noise=alls={g}:allf=t")
    return ",".join(chain)


def _zoom_punch(strength: float = 0.14, dur: float = 0.35) -> str:
    """Резкий зум-толчок в начале сцены: старт крупно -> быстро к 1.0."""
    frames = max(int(dur * FPS), 1)
    return (
        f"zoompan=z='if(lte(on,{frames}),"
        f"{1 + strength}-{strength}*on/{frames},1.0)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d=1:s={TARGET_W}x{TARGET_H}:fps={FPS}"
    )


async def render_scene(
    scene: dict[str, Any], out_path: str, *,
    tail: float = 0.0, kb_mode: str = "in", settings: ComposeSettings,
) -> str:
    """Клип одной сцены (видео без звука, длительность = duration + tail)."""
    dur = float(scene["duration"]) + tail
    bg = scene["background_path"]
    kind = scene.get("background_kind", "video")

    fit = (f"scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase,"
           f"crop={TARGET_W}:{TARGET_H}")

    if kind == "photo":
        kb = settings.ken_burns_photos
        vf = fit + f",fps={FPS}" + ("," + apply_ken_burns(dur, mode=kb_mode) if kb else "")
        in_args = ["-loop", "1", "-t", f"{dur:.3f}", "-i", bg]
    else:  # video | gradient
        kb = settings.ken_burns_videos
        vf = fit + f",fps={FPS}"
        if settings.zoom_punch:
            vf += "," + _zoom_punch(settings.punch_strength)
        elif kb:
            vf += "," + apply_ken_burns(dur, getattr(settings, "_kb_strength", 0.06), kb_mode)
        in_args = ["-stream_loop", "-1", "-t", f"{dur:.3f}", "-i", bg]

    await _run_ffmpeg([*in_args, "-vf", vf, "-an", "-c:v", "libx264",
                       "-preset", "fast", "-pix_fmt", "yuv420p", out_path])
    return out_path


def build_transitions(n: int, durations: list[float],
                      s: ComposeSettings) -> list[str]:
    """Склейка сцен: concat либо цепочка xfade. Выход -> [vcat]."""
    if not s.transitions or n == 1:
        inputs = "".join(f"[{i}:v]" for i in range(n))
        return [f"{inputs}concat=n={n}:v=1:a=0[vcat]"]
    if getattr(s, "flash_transitions", False):
        pool = ["fadewhite"]            # белая вспышка ВСТРОЕНА в переход
    elif s.transition_type == "mix":
        pool = getattr(s, "_trans_pool",
                       ["fade", "slideup", "wipeleft", "circleopen"])
    else:
        pool = [s.transition_type]
    parts, prev, cum = [], "[0:v]", 0.0
    for i in range(1, n):
        cum += durations[i - 1]
        out = "[vcat]" if i == n - 1 else f"[vx{i}]"
        parts.append(
            f"{prev}[{i}:v]xfade=transition={pool[(i - 1) % len(pool)]}:"
            f"duration={s.transition_duration}:offset={cum:.3f}{out}"
        )
        prev = out
    return parts


def mix_audio(n: int, durations: list[float], music_idx: Optional[int],
              s: ComposeSettings) -> list[str]:
    """Голоса сцен с задержкой adelay (синхронно с xfade-offset видео)
    + музыка с ducking. Выход -> [afinal].

    ВАЖНО: при transitions видео сжимается нахлёстом (n-1)*td. Голоса
    ставим на те же позиции, что сцены в видео -> нет обрыва в конце.
    """
    td = (s.transition_duration if s.transitions and n > 1 else 0.0)
    if td <= 0.0:
        # без переходов — старое поведение (встык), быстрее
        voices = "".join(f"[{n + i}:a]" for i in range(n))
        parts = [f"{voices}concat=n={n}:v=0:a=1[voice]"]
    else:
        parts = []
        labels = []
        cum = 0.0
        for i in range(n):
            ms = int(round(cum * 1000))
            parts.append(f"[{n + i}:a]adelay={ms}|{ms}[va{i}]")
            labels.append(f"[va{i}]")
            cum += durations[i] - (td if i < n - 1 else 0.0)
        parts.append("".join(labels) +
                     f"amix=inputs={n}:duration=longest:"
                     f"dropout_transition=0:normalize=0[voice]")
    if music_idx is None:
        parts.append("[voice]anull[afinal]")
        return parts
    parts.append(f"[{music_idx}:a]volume={s.music_volume}[m]")
    if s.ducking:
        parts.append("[voice]asplit=2[vc1][vc2]")
        parts.append("[m][vc2]sidechaincompress="
                     "threshold=0.05:ratio=8:attack=200:release=600[md]")
        parts.append("[vc1][md]amix=inputs=2:duration=first:"
                     "dropout_transition=0:normalize=0[afinal]")
    else:
        parts.append("[voice][m]amix=inputs=2:duration=first:"
                     "dropout_transition=0:normalize=0[afinal]")
    return parts


def animate_title(
    text: str,
    duration: float,
    *,
    style,                       # VideoStylePreset — берём шрифт/цвета оттуда
    appear: float = 0.5,
    hold: float = 2.3,
) -> str:
    """
    «Вау»-хук: крупный заголовок влетает в первые секунды, стоит, уходит.
    Возвращает содержимое .ass (overlay-слой, вжигается вторым ass=).

    Анимация: fade-in + мягкий подъём снизу (\\move) + fade-out.
    Стиль (шрифт/цвета/обводка) наследуется из VideoStylePreset -> фирменный вид.
    """
    from app.services.video.subtitles import (
        _font_family_from_path, _ass_color,
    )
    font = _font_family_from_path(style.title_font or style.subtitle_font)
    primary = _ass_color(style.subtitle_primary_color)
    outline_c = _ass_color(style.subtitle_outline_color)
    hl = _ass_color(style.subtitle_highlight_color)
    size = int(style.subtitle_font_size * 1.55)   # хук крупнее сабов

    end = min(appear + hold, max(duration - 0.1, appear + 0.3))

    def ts(t: float) -> str:
        cs = int(round(t * 100))
        h, cs = divmod(cs, 360000)
        m, cs = divmod(cs, 6000)
        sec, cs = divmod(cs, 100)
        return f"{h:d}:{m:02d}:{sec:02d}.{cs:02d}"

    header = (
        "[Script Info]\n"
        f"ScriptType: v4.00+\nPlayResX: {TARGET_W}\nPlayResY: {TARGET_H}\n"
        "WrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Hook,{font},{size},{primary},{hl},{outline_c},&H90000000,"
        f"-1,0,0,0,100,100,1,0,1,4,2,8,80,80,360,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text\n"
    )
    ms = int(appear * 1000)
    # подъём снизу вверх во время появления + fade in/out
    tags = f"{{\\fad({ms},{ms})\\move(540,540,540,470,0,{ms})}}"
    # переносы: \N между словами длинного хука не нужны — ASS сам не переносит,
    # поэтому бьём вручную если > 22 символов (крупный шрифт)
    txt = text.strip().upper()
    if len(txt) > 22:
        words = txt.split()
        mid = len(words) // 2
        txt = " ".join(words[:mid]) + "\\N" + " ".join(words[mid:])
    line = f"Dialogue: 0,{ts(0.0)},{ts(end)},Hook,,0,0,0,,{tags}{txt}\n"
    return header + line


async def compose_final(
    scenes: list[dict[str, Any]],
    *,
    out_path: str,
    workdir: str,
    subs_path: Optional[str] = None,
    hook_text: Optional[str] = None,
    hook_style=None,
    music_path: Optional[str] = None,
    watermark: Optional[WatermarkSpec] = None,
    settings: ComposeSettings = ComposeSettings(),
) -> str:
    """
    Финальная сборка. scenes[i]: background_path, background_kind,
    voice_path, duration. Возвращает путь к готовому mp4 (1080x1920).
    """
    os.makedirs(workdir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    n = len(scenes)
    durations = [float(sc["duration"]) for sc in scenes]

    # 1) клипы сцен (хвост под переход — всем, кроме последней)
    clips = []
    for i, sc in enumerate(scenes):
        tail = (settings.transition_duration
                if settings.transitions and i < n - 1 else 0.0)
        clip = os.path.join(workdir, f"scene_clip_{i + 1:02d}.mp4")
        await render_scene(sc, clip, tail=tail,
                           kb_mode=KB_MODES[i % len(KB_MODES)],
                           settings=settings)
        clips.append(clip)

    # 2) входы: клипы, голоса, [музыка], [лого]
    args: list[str] = []
    for c in clips:
        args += ["-i", c]
    for sc in scenes:
        args += ["-i", sc["voice_path"]]
    idx = 2 * n
    music_idx = logo_idx = None
    if music_path and os.path.exists(music_path):
        args += ["-stream_loop", "-1", "-i", music_path]
        music_idx, idx = idx, idx + 1
    if watermark:
        args += ["-i", watermark.logo_path]
        logo_idx, idx = idx, idx + 1

    # 3) filtergraph
    parts = build_transitions(n, durations, settings)
    vlabel = "[vcat]"
    _ov = apply_overlays(settings)
    if _ov:
        parts.append(f"{vlabel}{_ov}[vov]")
        vlabel = "[vov]"
    if subs_path and os.path.exists(subs_path):
        parts.append(f"{vlabel}ass={subs_path}[vsub]")
        vlabel = "[vsub]"
    if hook_text and hook_style is not None:
        _hook_ass = os.path.join(workdir, "hook.ass")
        _td = (settings.transition_duration
               if settings.transitions and n > 1 else 0.0)
        total = sum(durations) - (n - 1) * _td   # длина СЖАТОГО видео
        with open(_hook_ass, "w", encoding="utf-8") as _f:
            _f.write(animate_title(hook_text, total, style=hook_style))
        parts.append(f"{vlabel}ass={_hook_ass}[vhook]")
        vlabel = "[vhook]"
    if logo_idx is not None:
        parts.append(f"[{logo_idx}:v]scale={watermark.scale_width}:-1[lg]")
        parts.append(f"{vlabel}[lg]overlay={watermark.overlay_xy}[vwm]")
        vlabel = "[vwm]"
    parts.append(f"{vlabel}format=yuv420p[vfinal]")
    parts += mix_audio(n, durations, music_idx, settings)

    _td = (settings.transition_duration
           if settings.transitions and n > 1 else 0.0)
    total_video = max(sum(durations) - (n - 1) * _td, 0.1)

    await _run_ffmpeg([
        *args, "-filter_complex", ";".join(parts),
        "-map", "[vfinal]", "-map", "[afinal]", "-r", str(FPS),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        "-t", f"{total_video:.3f}",
        out_path,
    ])
    return out_path
