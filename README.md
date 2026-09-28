# 🎬 TrendGen

> Платформа для поиска трендов и автоматической генерации короткого видео-контента: от анализа источников до готового ролика и публикации в соцсети.

TrendGen собирает тренды из YouTube, Instagram и Telegram, помогает планировать контент, генерирует и адаптирует сценарии через LLM, собирает **faceless-видео** (закадровая озвучка + сток-фоны + музыка) и публикует результат в соцсети — всё в разрезе рабочих пространств и брендов.

---

## 📑 Содержание
- [Обзор](#-обзор)
- [Ключевые возможности](#-ключевые-возможности)
- [Технологический стек](#-технологический-стек)
- [Архитектура](#-архитектура)
- [Структура репозитория](#-структура-репозитория)
- [Требования](#-требования)
- [Настройка окружения (.env)](#-настройка-окружения-env)
- [Запуск](#-запуск)
- [Развёртывание на новом сервере](#-развёртывание-на-новом-сервере)
- [Что НЕ хранится в репозитории](#-что-не-хранится-в-репозитории)
- [Разработка](#-разработка)

---

## 🎯 Обзор

TrendGen автоматизирует конвейер контента для соцсетей:

1. **Сбор трендов** — из источников (YouTube, Instagram, Telegram, RSS);
2. **Контент-план** — что и когда публиковать;
3. **Генерация сценариев** — через LLM (OpenRouter), с адаптацией под площадку и бренд;
4. **Faceless-видео** — озвучка (TTS) + сток-видео/фото + фоновая музыка → готовый ролик;
5. **Публикация** — в Instagram, YouTube и Telegram;
6. **Мультитенантность** — рабочие пространства (workspaces) и бренд-профили.

Состоит из трёх частей:
- **`backend/`** — FastAPI API + фоновый воркер (Taskiq);
- **`frontend/`** — интерфейс на Next.js;
- **`browser/`** — компонент Trend Browser на Playwright для сбора трендов.

---

## ✨ Ключевые возможности

| Категория | Что делает |
|---|---|
| **Тренды** | Сбор и хранение trend items из YouTube / Instagram / Telegram / RSS |
| **Транскрипты** | Извлечение текста из видео-источников |
| **Контент-план** | Планирование публикаций (content plan items) |
| **Генерация сценариев** | LLM-генерация и адаптация сценариев (OpenRouter) |
| **Видео-фабрика** | Faceless-ролики: edge-TTS озвучка + сток-фоны (Pexels/Pixabay) + музыка |
| **Медиа** | Управление media-ассетами + автоочистка по TTL |
| **Публикация** | Постинг в Instagram / YouTube / Telegram targets |
| **Workspaces** | Мультитенантность, бренд-профили, настройки пространства |
| **Интеграции** | Instagram Graph API, YouTube Data API v3, Telegram (Telethon) |

---

## 🧱 Технологический стек

**Backend:** Python · FastAPI · SQLAlchemy (async, asyncpg) · Pydantic · Taskiq (фоновые задачи)
**Frontend:** Next.js · React · TypeScript
**Trend Browser:** Playwright (Chromium)
**Данные:** PostgreSQL · Redis
**LLM:** OpenRouter (по умолчанию `google/gemini-2.0-flash-001`)
**Медиа:** edge-TTS (озвучка) · Pexels / Pixabay (сток-фоны) · FFmpeg-сборка роликов
**Интеграции:** Instagram (Meta Graph API + OAuth + RapidAPI downloader) · YouTube (OAuth + Data API v3) · Telegram (Telethon)
**Инфраструктура:** Docker · Docker Compose

---

## 🏗 Архитектура

```text
                 ┌──────────────────────┐
  Пользователь ► │   frontend (Next.js) │
                 └───────────┬──────────┘
                             ▼
                 ┌──────────────────────┐        ┌──────────────────┐
                 │  backend (FastAPI)   │◄──────► │ Trend Browser    │
                 │  + Taskiq worker     │         │ (Playwright)     │
                 └───────────┬──────────┘         └──────────────────┘
        ┌──────────┬─────────┼──────────┬──────────────┐
        ▼          ▼         ▼          ▼              ▼
  ┌──────────┐┌────────┐┌─────────┐┌──────────┐ ┌──────────────────┐
  │PostgreSQL││ Redis  ││  LLM    ││ Соцсети  │ │ Видео-фабрика     │
  │(данные)  ││(broker)││(OpenR.) ││ IG/YT/TG │ │ TTS+сток+музыка   │
  └──────────┘└────────┘└─────────┘└──────────┘ └──────────────────┘
```

---

## 📂 Структура репозитория

```text
/opt/trendgen
├── backend/
│   ├── app/
│   │   ├── api/endpoints/   # trends, sources, content_plan, instagram, youtube, workspaces
│   │   ├── crud/            # доступ к данным
│   │   ├── models/          # SQLAlchemy: trend_item, source, transcript,
│   │   │                    #   content_plan_item, generated_script, media_asset,
│   │   │                    #   workspace, youtube_account
│   │   ├── schemas/         # Pydantic-схемы
│   │   ├── services/
│   │   │   ├── instagram/   # downloader, media, oauth
│   │   │   ├── youtube/     # api_client, oauth
│   │   │   ├── llm/         # openrouter
│   │   │   ├── scripts/     # adaptation (адаптация сценариев)
│   │   │   ├── video/       # рендер роликов
│   │   │   └── storage.py   # хранение медиа
│   │   ├── core/worker.py   # фоновый воркер (Taskiq)
│   │   └── main.py
│   ├── assets/music/        # фоновая музыка (НЕ в git, переносится отдельно)
│   └── .env.example         # шаблон переменных (без секретов)
├── frontend/                # Next.js (hooks, lib/api, страницы)
├── browser/                 # Trend Browser на Playwright
└── README.md
```

---

## ⚙️ Требования

- **Docker** и **Docker Compose** (рекомендуется), либо:
- **Python 3.11+**, **Node.js 18+**, **PostgreSQL**, **Redis** для локального запуска
- Ключи внешних API (см. `.env.example`)

---

## 🔐 Настройка окружения (.env)

Секреты в репозитории не хранятся. Шаблон — `backend/.env.example`:

```bash
cp backend/.env.example backend/.env
# заполнить реальными значениями
```

Что нужно заполнить (подробно — в `.env.example`):

- **База данных** — `DATABASE_URL` (PostgreSQL, asyncpg)
- **Auth / JWT** — `SECRET_KEY` (сгенерировать: `openssl rand -hex 32`)
- **Redis** — `REDIS_URL` (брокер Taskiq)
- **LLM** — `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`
- **Instagram / Meta** — `META_APP_ID`, `META_APP_SECRET`, `TOKEN_ENCRYPTION_KEY` (Fernet)
- **RapidAPI** — `RAPIDAPI_IG_DOWNLOADER_KEY`
- **YouTube** — `YOUTUBE_CLIENT_ID/SECRET`, `YOUTUBE_API_KEY`
- **Telegram** — `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`
- **Видео-фабрика** — `PEXELS_API_KEY`, `PIXABAY_API_KEY`, `TTS_PROVIDER=edge`
- **Retention** — `MEDIA_TTL_HOURS`, `VIDEO_RETENTION_DAYS`, `BG_CACHE_TTL_DAYS`

> ⚠️ `TOKEN_ENCRYPTION_KEY` (Fernet) шифрует токены соцсетей в БД — генерируется:
> `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`

---

## 🚀 Запуск

**Через Docker:**

```bash
cd /opt/trendgen
docker compose up -d --build
docker compose logs -f
```

**Локально (dev):**

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload

# Frontend
cd frontend
npm install
npm run dev
```

---

## 🌐 Развёртывание на новом сервере

```bash
# 1. Клонировать
git clone git@github.com:DmitriyKholin/trendgen.git /opt/trendgen
cd /opt/trendgen

# 2. Заполнить окружение
cp backend/.env.example backend/.env   # вписать реальные значения

# 3. Перенести музыку (её нет в git — см. ниже)
rsync -av старый_сервер:/opt/trendgen/backend/assets/music/ backend/assets/music/

# 4. Поднять
docker compose up -d --build

# 5. Применить миграции БД (если используется alembic)
docker compose exec backend alembic upgrade head
```

---

## 🧹 Что НЕ хранится в репозитории

| Что | Где | Как переносить |
|---|---|---|
| Музыка (~360 МБ) | `backend/assets/music/` | `rsync` отдельно |
| `.env` с секретами | `backend/.env` | заполнить по `.env.example` |
| Загруженные медиа | `backend/uploads/` | `rsync` / бэкап |
| Профили браузера | `browser-profiles/` | пересоздаются |
| Дамп БД | вне репозитория | `pg_dump` → restore |

---

## 👨‍💻 Разработка

```bash
git checkout -b feature/название
git add .
git commit -m "feat: краткое описание"
git push -u origin feature/название
# затем Pull Request в main
```

Секреты, `node_modules`, `venv`, музыка, `.bak` и дампы уже закрыты в `.gitignore`.
