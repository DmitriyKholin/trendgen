"""
Брендинг ролика (Фаза 5.3): водяной знак/лого + опциональное аутро.

Как и music/background — branding НЕ рендерит сам, а ГОТОВИТ ресурсы и
описания оверлеев для composer (Фаза 6):
  - build_watermark_overlay(): валидирует лого, отдаёт позицию для ffmpeg overlay;
  - build_outro(): генерит 2-сек аутро «Подпишись» (ffmpeg), отдаёт путь к клипу.

Параметры приходят напрямую (из VideoRenderJob). На Фазе 8 источником станет
модель FacelessBrandingProfile (отдельная таблица, workspace_id) — код здесь
НЕ изменится, поменяется только откуда берутся значения.
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Optional


TARGET_W, TARGET_H = 1080, 1920

# Позиция водяного знака -> ffmpeg overlay x:y (с отступом margin)
_WATERMARK_POSITIONS = {
    "top-left":     "{m}:{m}",
    "top-right":    "W-w-{m}:{m}",
    "bottom-left":  "{m}:H-h-{m}",
    "bottom-right": "W-w-{m}:H-h-{m}",
}
_DEFAULT_POSITION = "top-right"
_DEFAULT_MARGIN = 40


@dataclass
class WatermarkSpec:
    logo_path: str          # путь к валидному png/jpg лого
    overlay_xy: str         # выражение x:y для ffmpeg overlay
    scale_width: int        # до какой ширины масштабировать лого (px)


@dataclass
class OutroSpec:
    clip_path: str          # готовый .mp4 аутро
    duration: float


def build_watermark_overlay(
    logo_path: Optional[str],
    *,
    position: str = _DEFAULT_POSITION,
    margin: int = _DEFAULT_MARGIN,
    scale_width: int = 180,
) -> Optional[WatermarkSpec]:
    """
    Подготовить водяной знак. None -> лого нет/невалидно -> composer рендерит
    без вотермарки (не блокер).
    """
    if not logo_path or not os.path.exists(logo_path) or os.path.getsize(logo_path) == 0:
        return None
    pos_tpl = _WATERMARK_POSITIONS.get(position, _WATERMARK_POSITIONS[_DEFAULT_POSITION])
    overlay_xy = pos_tpl.format(m=margin)
    return WatermarkSpec(
        logo_path=logo_path,
        overlay_xy=overlay_xy,
        scale_width=max(48, min(scale_width, 400)),
    )


async def build_outro(
    out_path: str,
    *,
    text: str = "Подпишись",
    duration: float = 2.0,
    bg_color: str = "0x111111",
    text_color: str = "white",
    font_path: str = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
) -> Optional[OutroSpec]:
    """
    Сгенерировать 2-сек аутро с призывом. Немое видео (без аудио) —
    composer подставит его в конец и при желании подложит музыку.
    None -> не удалось создать (не блокер, ролик выйдет без аутро).
    """
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

    safe_text = text.replace(":", "\\:").replace("'", "\u2019")
    if not os.path.exists(font_path):
        font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

    drawtext = (
        f"drawtext=fontfile='{font_path}':text='{safe_text}':"
        f"fontcolor={text_color}:fontsize=90:"
        f"x=(w-text_w)/2:y=(h-text_h)/2:"
        # лёгкое проявление
        f"alpha='if(lt(t,0.3),t/0.3,1)'"
    )
    vsrc = f"color=c={bg_color}:s={TARGET_W}x{TARGET_H}:r=30:d={duration:.2f}"

    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", vsrc,
        "-vf", drawtext,
        "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
        out_path,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate()
    if proc.returncode != 0:
        # аутро не критично — не валим рендер
        return None
    if not (os.path.exists(out_path) and os.path.getsize(out_path) > 0):
        return None
    return OutroSpec(clip_path=out_path, duration=duration)
