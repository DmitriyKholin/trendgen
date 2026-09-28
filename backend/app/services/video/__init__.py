"""
services.video — AI-Фабрика Faceless-Видео (Ветка 2).

Модули конвейера (создаются по фазам):
  formats.py    — пресеты форматов (news/top/facts/...)      [Фаза 2]
  styles.py     — пресеты стилей оформления (minimal/neon/..) [Фаза 2]
  script_gen.py — тема+формат → LLM → скрипт+сцены            [Фаза 2]
  tts.py        — озвучка (edge-tts)                          [Фаза 3]
  subtitles.py  — караоке .ass (whisper тайминги)             [Фаза 4]
  background.py — сток-фон (Pexels/Pixabay) + фолбэк          [Фаза 5]
  music.py      — фоновая музыка                              [Фаза 5]
  branding.py   — оверлеи/лого/цветокор                       [Фаза 5]
  composer.py   — ffmpeg-сборка 1080x1920                     [Фаза 6]
  pipeline.py   — оркестратор этапов                          [Фаза 6]
  topics.py     — добыча тем (RSS/Sources/Trend)              [Фаза 1]
"""
