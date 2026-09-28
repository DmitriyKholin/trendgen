"""
Пресеты форматов faceless-видео (Фаза 2.1).

Формат = как LLM строит скрипт + голос по умолчанию + тип фона +
рекомендуемое число сцен и длительность.

Старт (available=True): news / top / facts.
Остальные — заглушки на будущее (available=False) для витрины на фронте.

Ключи форматов синхронизированы с Literal VideoFormat в
schemas/video_render_job.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from app.schemas.video_render_job import VideoFormatInfo


# Тип фона: какой визуал ищем/генерим под формат
#   stock_topic  — сток по теме (Pexels/Pixabay поиск)
#   stock_mix    — нарезка разных стоков (для перечислений/топов)
#   stock_theme  — тематические картинки/видео под каждый факт
#   aesthetic    — эстетичный/атмосферный фон
#   gameplay     — фоновый геймплей-луп (истории)
#   generative   — генеративный фон ffmpeg (фолбэк без стока)
BackgroundKind = str


@dataclass(frozen=True)
class VideoFormatPreset:
    key: str
    label: str
    description: str
    available: bool

    # --- параметры генерации скрипта ---
    # структурная инструкция для LLM (как строить сцены)
    structure_hint: str
    # рекомендуемое число сцен (LLM-сегментов)
    scene_count: int
    # длительность сцены в секундах (ориентир для тайминга)
    scene_duration: float
    # тон озвучки/подачи (влияет на промпт и выбор голоса)
    tone: str

    # --- визуал / аудио по умолчанию ---
    background_kind: BackgroundKind
    default_voice_ru: str            # edge-tts голос RU по умолчанию
    default_style: str               # стиль оформления по умолчанию
    music_mood: str                  # настроение фоновой музыки

    def total_duration(self) -> float:
        return round(self.scene_count * self.scene_duration, 1)

    def to_info(self) -> VideoFormatInfo:
        return VideoFormatInfo(
            key=self.key,          # type: ignore[arg-type]
            label=self.label,
            description=self.description,
            available=self.available,
        )


# edge-tts русские голоса (проверенные, всегда доступны):
#   ru-RU-DmitryNeural  — мужской, дикторский
#   ru-RU-SvetlanaNeural — женский, нейтральный
VOICE_DMITRY = "ru-RU-DmitryNeural"
VOICE_SVETLANA = "ru-RU-SvetlanaNeural"


FORMAT_PRESETS: dict[str, VideoFormatPreset] = {
    "news": VideoFormatPreset(
        key="news",
        label="Новости",
        description="Дайджест новостей ниши: 3–5 коротких новостей с заголовками.",
        available=True,
        structure_hint=(
            "Формат «новостной дайджест». Каждая сцена — одна новость: "
            "цепляющий заголовок (1 строка) + суть в 1–2 предложениях. "
            "Начни с хука-интриги, закончи мягким CTA (подписка). "
            "Тон — уверенный диктор, факты без воды."
        ),
        scene_count=5,
        scene_duration=6.0,
        tone="диктор, уверенно, информативно",
        background_kind="stock_topic",
        default_voice_ru=VOICE_DMITRY,
        default_style="news",
        music_mood="neutral_news",
    ),
    "top": VideoFormatPreset(
        key="top",
        label="Топы / Рейтинги",
        description="Топ-N по теме с обратным отсчётом (5→4→3→2→1).",
        available=True,
        structure_hint=(
            "Формат «Топ-N». Первая сцена — хук («Топ-5 …, ты не поверишь #1»). "
            "Далее по одной сцене на пункт в порядке 5→4→3→2→1, "
            "каждый пункт: короткое название + почему это круто (1 фраза). "
            "Финальная сцена — #1 с усилением + CTA."
        ),
        scene_count=6,
        scene_duration=5.0,
        tone="энергично, с интригой, перечисление",
        background_kind="stock_mix",
        default_voice_ru=VOICE_DMITRY,
        default_style="neon",
        music_mood="upbeat",
    ),
    "facts": VideoFormatPreset(
        key="facts",
        label="Факты",
        description="Подборка удивительных фактов по теме.",
        available=True,
        structure_hint=(
            "Формат «удивительные факты». Хук в первой сцене «Знал ли ты, что…». "
            "Каждая следующая сцена — один самостоятельный факт: "
            "яркое утверждение + короткое пояснение. Факты должны удивлять. "
            "Финал — самый сильный факт + мягкий CTA (сохрани/подпишись)."
        ),
        scene_count=5,
        scene_duration=6.0,
        tone="спокойно, познавательно, с лёгким вау-эффектом",
        background_kind="stock_theme",
        default_voice_ru=VOICE_SVETLANA,
        default_style="minimal",
        music_mood="calm",
    ),

    # --- Заглушки на будущее (available=False) ---
    "quotes": VideoFormatPreset(
        key="quotes",
        label="Цитаты",
        description="Мотивирующие цитаты на эстетичном фоне. (скоро)",
        available=False,
        structure_hint=(
            "Формат «цитаты». Каждая сцена — одна сильная цитата + автор. "
            "Минимум текста, максимум атмосферы."
        ),
        scene_count=4,
        scene_duration=7.0,
        tone="глубоко, вдумчиво",
        background_kind="aesthetic",
        default_voice_ru=VOICE_DMITRY,
        default_style="cinema",
        music_mood="ambient",
    ),
    "stories": VideoFormatPreset(
        key="stories",
        label="Истории",
        description="Короткая захватывающая история/нарратив. (скоро)",
        available=False,
        structure_hint=(
            "Формат «история». Завязка (хук) → развитие → поворот → развязка. "
            "Нарративный тон, эмоциональное вовлечение."
        ),
        scene_count=6,
        scene_duration=6.0,
        tone="нарратив, вовлекающе",
        background_kind="gameplay",
        default_voice_ru=VOICE_DMITRY,
        default_style="cinema",
        music_mood="tense",
    ),
    "sport": VideoFormatPreset(
        key="sport",
        label="Спорт",
        description="Спортивные новости/итоги. (нужен спорт-API)",
        available=False,
        structure_hint=(
            "Формат «спорт». Итоги/новости спорта, эмоционально, "
            "с акцентом на результат и драму момента."
        ),
        scene_count=5,
        scene_duration=5.0,
        tone="эмоционально, азартно",
        background_kind="stock_topic",
        default_voice_ru=VOICE_DMITRY,
        default_style="news",
        music_mood="upbeat",
    ),
    "review": VideoFormatPreset(
        key="review",
        label="Разборы",
        description="Обучающий разбор темы по шагам. (скоро)",
        available=False,
        structure_hint=(
            "Формат «разбор». Проблема → объяснение по шагам → вывод. "
            "Обучающий тон, ясная структура."
        ),
        scene_count=6,
        scene_duration=6.0,
        tone="обучающе, понятно",
        background_kind="stock_theme",
        default_voice_ru=VOICE_SVETLANA,
        default_style="minimal",
        music_mood="calm",
    ),
}


def get_format(key: str) -> VideoFormatPreset:
    preset = FORMAT_PRESETS.get(key)
    if preset is None:
        raise ValueError(
            f"Неизвестный формат: {key}. "
            f"Доступно: {', '.join(FORMAT_PRESETS.keys())}"
        )
    return preset


def list_formats(only_available: bool = False) -> list[VideoFormatPreset]:
    presets = list(FORMAT_PRESETS.values())
    if only_available:
        presets = [p for p in presets if p.available]
    return presets


def list_format_infos(only_available: bool = False) -> list[VideoFormatInfo]:
    return [p.to_info() for p in list_formats(only_available=only_available)]
