# TrendGen

Платформа для автоматизации работы с трендовым видео-контентом:
поиск трендов, генерация адаптированных сценариев через LLM и публикация
в Instagram / YouTube.

## Стек

- **Backend:** FastAPI, SQLAlchemy (async), Alembic, Taskiq
- **Frontend:** Next.js (TypeScript)
- **Инфраструктура:** PostgreSQL, Redis, Docker Compose
- **Интеграции:** OpenRouter (LLM), Meta Graph API, YouTube Data API, RapidAPI

## Структура проекта
trendgen/
├── backend/          # FastAPI-приложение
│   ├── app/          # исходный код (api, crud, models, services)
│   ├── alembic/      # миграции БД
│   ├── seed.py       # наполнение БД начальными данными
│   └── .env.example  # шаблон переменных окружения
├── frontend/         # Next.js-приложение
└── docker-compose.yml



## Быстрый старт (development)

1. Скопируйте и заполните переменные окружения:
   ```bash
   cp backend/.env.example backend/.env
   # отредактируйте backend/.env, заполнив реальные значения
Поднимите сервисы:

bash

docker compose up -d --build
Примените миграции и наполните БД:

bash

docker compose exec backend alembic upgrade head
docker compose exec backend python seed.py
Переменные окружения
Полный список — в backend/.env.example. Ключевые группы:

База данных (PostgreSQL) и Redis
JWT / безопасность
LLM (OpenRouter)
Интеграции Meta / YouTube / RapidAPI
Разработка
⚠️ Никогда не коммитьте backend/.env с реальными секретами.
Медиа-файлы (uploads/), кэш браузера и билд-артефакты исключены через .gitignore.

Лицензия
Proprietary. Все права защищены.