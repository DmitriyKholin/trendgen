"""
Пресеты стилей оформления faceless-видео (Фаза 2.2).

Стиль = визуальный «скин» для composer.py (Фаза 6):
  - шрифт караоке-субтитров (.ass)
  - палитра (цвет текста, обводки, акцент)
  - тип xfade-перехода между сценами
  - набор оверлеев (vignette / noise / grain / none)
  - интенсивность Ken Burns (zoompan)

Пути к шрифтам — реальные, подтверждены на Фазе 0.1
(fonts-dejavu + fonts-liberation установлены).

Ключи стилей синхронизированы с Literal VideoStyle в
schemas/video_render_job.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.schemas.video_render_job import VideoStyleInfo


# Реальные пути к шрифтам на сервере (проверено fc-list на Фазе 0.1)
FONT_DEJAVU_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_DEJAVU = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_LIBERATION_SANS_BOLD = (
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
)
FONT_LIBERATION_SERIF = (
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"
)
FONT_LIBERATION_SERIF_BOLD = (
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"
)


@dataclass(frozen=True)
class VideoStylePreset:
    key: str
    label: str
    description: str

    # --- субтитры (.ass) ---
    subtitle_font: str            # путь к .ttf
    subtitle_font_size: int       # px (для кадра 1080x1920)
    subtitle_primary_color: str   # &HBBGGRR& (ASS BGR) — основной цвет
    subtitle_outline_color: str   # цвет обводки (ASS BGR)
    subtitle_highlight_color: str # цвет активного слова (караоке)
    subtitle_outline: int         # толщина обводки
    subtitle_shadow: int          # тень
    subtitle_bold: bool

    # --- заголовки-оверлеи ---
    title_font: str

    # --- переходы между сценами (ffmpeg xfade transition) ---
    xfade_transition: str         # fade / slide* / wipe* / dissolve ...
    xfade_duration: float         # сек

    # --- оверлеи поверх видео ---
    overlays: tuple[str, ...]     # ('vignette',), ('noise',), () ...

    # --- Ken Burns (zoompan) ---
    kenburns_zoom: float          # макс. зум за сцену (1.0 = без зума)

    def to_info(self) -> VideoStyleInfo:
        return VideoStyleInfo(
            key=self.key,          # type: ignore[arg-type]
            label=self.label,
            description=self.description,
            preview_url=None,
        )


# Цвета в формате ASS: &HAABBGGRR& (AA — прозрачность, дальше BGR).
# Для непрозрачных: &H00BBGGRR&.
C_WHITE = "&H00FFFFFF&"
C_BLACK = "&H00000000&"
C_YELLOW = "&H0000FFFF&"      # BGR: FF FF 00 -> жёлтый
C_CYAN = "&H00FFFF00&"        # BGR: 00 FF FF -> голубой/циан
C_RED = "&H000000FF&"         # BGR: FF 00 00 -> красный
C_GOLD = "&H0000D7FF&"        # золотой


STYLE_PRESETS: dict[str, VideoStylePreset] = {
    "minimal": VideoStylePreset(
        key="minimal",
        label="Minimal",
        description="Чистый минимализм: белый текст, лёгкие переходы.",
        subtitle_font=FONT_DEJAVU_BOLD,
        subtitle_font_size=64,
        subtitle_primary_color=C_WHITE,
        subtitle_outline_color=C_BLACK,
        subtitle_highlight_color=C_YELLOW,
        subtitle_outline=3,
        subtitle_shadow=1,
        subtitle_bold=True,
        title_font=FONT_DEJAVU_BOLD,
        xfade_transition="fade",
        xfade_duration=0.4,
        overlays=(),
        kenburns_zoom=1.10,
    ),
    "neon": VideoStylePreset(
        key="neon",
        label="Neon",
        description="Яркий неон: сочные цвета, активные переходы. Для топов.",
        subtitle_font=FONT_DEJAVU_BOLD,
        subtitle_font_size=70,
        subtitle_primary_color=C_WHITE,
        subtitle_outline_color=C_BLACK,
        subtitle_highlight_color=C_CYAN,
        subtitle_outline=4,
        subtitle_shadow=2,
        subtitle_bold=True,
        title_font=FONT_DEJAVU_BOLD,
        xfade_transition="slideleft",
        xfade_duration=0.5,
        overlays=("vignette",),
        kenburns_zoom=1.18,
    ),
    "news": VideoStylePreset(
        key="news",
        label="News",
        description="Новостной стиль: строгий шрифт, красный акцент.",
        subtitle_font=FONT_LIBERATION_SANS_BOLD,
        subtitle_font_size=62,
        subtitle_primary_color=C_WHITE,
        subtitle_outline_color=C_BLACK,
        subtitle_highlight_color=C_RED,
        subtitle_outline=3,
        subtitle_shadow=1,
        subtitle_bold=True,
        title_font=FONT_LIBERATION_SANS_BOLD,
        xfade_transition="wipeleft",
        xfade_duration=0.35,
        overlays=(),
        kenburns_zoom=1.08,
    ),
    "cinema": VideoStylePreset(
        key="cinema",
        label="Cinema",
        description="Кинематографично: серифный шрифт, виньетка, зерно.",
        subtitle_font=FONT_LIBERATION_SERIF_BOLD,
        subtitle_font_size=60,
        subtitle_primary_color=C_WHITE,
        subtitle_outline_color=C_BLACK,
        subtitle_highlight_color=C_GOLD,
        subtitle_outline=2,
        subtitle_shadow=2,
        subtitle_bold=True,
        title_font=FONT_LIBERATION_SERIF_BOLD,
        xfade_transition="dissolve",
        xfade_duration=0.7,
        overlays=("vignette", "noise"),
        kenburns_zoom=1.15,
    ),
    "meme": VideoStylePreset(
        key="meme",
        label="Meme",
        description="Мемный стиль: крупный жирный текст, резкие смены.",
        subtitle_font=FONT_DEJAVU_BOLD,
        subtitle_font_size=76,
        subtitle_primary_color=C_WHITE,
        subtitle_outline_color=C_BLACK,
        subtitle_highlight_color=C_YELLOW,
        subtitle_outline=5,
        subtitle_shadow=2,
        subtitle_bold=True,
        title_font=FONT_DEJAVU_BOLD,
        xfade_transition="slideup",
        xfade_duration=0.25,
        overlays=(),
        kenburns_zoom=1.20,
    ),
}


def get_style(key: str) -> VideoStylePreset:
    preset = STYLE_PRESETS.get(key)
    if preset is None:
        raise ValueError(
            f"Неизвестный стиль: {key}. "
            f"Доступно: {', '.join(STYLE_PRESETS.keys())}"
        )
    return preset


def list_styles() -> list[VideoStylePreset]:
    return list(STYLE_PRESETS.values())


def list_style_infos() -> list[VideoStyleInfo]:
    return [p.to_info() for p in list_styles()]
