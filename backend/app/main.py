from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os
from contextlib import asynccontextmanager

from app.core.worker import broker
from app.api.endpoints.youtube import router as youtube_router
from app.api.auth import router as auth_router
from app.api.endpoints.trends import router as trends_router
from app.api.endpoints.viral_analysis import router as viral_analysis_router
from app.api.endpoints.scripts import router as scripts_router
from app.api.endpoints.brands import router as brands_router
from app.api.endpoints.workspaces import router as workspaces_router
from app.api.endpoints.instagram import router as instagram_router
from app.api.endpoints.browser import router as browser_router
from app.api.endpoints.content_plan import router as content_plan_router
from app.api.endpoints.sources import router as sources_router
from app.api.endpoints.creators import router as creators_router
from app.api.endpoints.telegram import router as telegram_router
from app.api.endpoints import adaptations, video_factory, publish

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Подключаем API к Redis при старте
    print("🚀 Подключение к брокеру задач (Taskiq)...")
    await broker.startup()
    yield
    # Отключаем при остановке
    print("🛑 Отключение от брокера задач...")
    await broker.shutdown()

app = FastAPI(title="TrendGen SaaS", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
        "https://trendgen.pro",
        "https://www.trendgen.pro",
        "https://app.trendgen.pro",
        "https://browser.trendgen.pro",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs("uploads", exist_ok=True)
# Dev: публичные файлы по известному path.
# Prod: заменить на S3/R2 + signed URL (TODO).
app.mount("/files", StaticFiles(directory="uploads"), name="files")

app.include_router(auth_router)
app.include_router(workspaces_router, prefix="/workspaces", tags=["Workspaces"])
app.include_router(brands_router, prefix="/brands", tags=["Brand Profiles"])
app.include_router(instagram_router, prefix="/instagram", tags=["Instagram"])
app.include_router(youtube_router, prefix="/youtube", tags=["YouTube"])
app.include_router(trends_router, prefix="/trends", tags=["Trends"])
app.include_router(sources_router, prefix="/sources", tags=["Sources"])
app.include_router(creators_router, prefix="/creators", tags=["Creators"])
app.include_router(viral_analysis_router, prefix="/trends", tags=["Viral Analysis"])
app.include_router(scripts_router, prefix="/trends", tags=["Scripts"])
app.include_router(content_plan_router, prefix="/content-plan", tags=["Content Plan"])
app.include_router(browser_router, prefix="/browser", tags=["Browser"])
app.include_router(telegram_router, prefix="/telegram", tags=["Telegram"])
# Пути внутри файла УЖЕ начинаются с /trends/... → префикс НЕ нужен
app.include_router(adaptations.router, tags=["adaptations"])
app.include_router(video_factory.router, prefix="/video", tags=["Video Factory"])
app.include_router(publish.router, prefix="/publish", tags=["Publishing"])

@app.get("/")
async def root():
    return {"message": "TrendGen SaaS API is running!"}
