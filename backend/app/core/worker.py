import os
import asyncio
import subprocess
import base64
import tempfile
from taskiq_redis import ListQueueBroker, RedisAsyncResultBackend
from dotenv import load_dotenv

from sqlalchemy.future import select
from app.db.database import async_session_maker

from app.models.media_asset import MediaAsset
from app.models.transcript import Transcript
from app.models.trend_item import TrendItem
from app.services.storage import storage_service
from app.services.media_processor import media_processor
from app.services.transcription import transcription_service
from app.services.analysis.viral import run_viral_analysis

from app.models.instagram_account import InstagramAccount
from app.services.instagram.media import sync_account_media
from app.crud.crud_media_asset import create_media_asset
from app.crud.crud_trend_item import recalculate_and_save_score
from app.services.llm.openrouter import OpenRouterProvider

load_dotenv("/opt/trendgen/backend/.env", override=True)

REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6387/0")
print(f"[worker] REDIS_URL={REDIS_URL}")

broker = ListQueueBroker(
    url=REDIS_URL,
    socket_timeout=None,
    socket_connect_timeout=10,
    health_check_interval=0,
).with_result_backend(
    RedisAsyncResultBackend(redis_url=REDIS_URL)
)

import taskiq_redis.redis_broker as _trb
from redis.asyncio import Redis as _Redis
from redis.exceptions import ConnectionError as _RedisConnectionError

async def _safe_listen(self):
    pos = 1
    while True:
        try:
            async with _Redis(connection_pool=self.connection_pool) as redis_conn:
                brpop_result = await redis_conn.brpop(self.queue_name, timeout=5)
                if brpop_result is None:
                    continue
                yield brpop_result[pos]
        except asyncio.CancelledError:
            raise
        except _RedisConnectionError as exc:
            print(f"[worker] redis connection error (recover): {exc}")
            await asyncio.sleep(1)
        except Exception as exc:
            print(f"[worker] listen recover: {type(exc).__name__}: {exc}")
            await asyncio.sleep(1)

_trb.ListQueueBroker.listen = _safe_listen  # type: ignore
print("[worker] patched listen via connection_pool + brpop(timeout=5)")

@broker.task
async def transcribe_media_task(media_asset_id: int):
    print(f"🚀 [WORKER] Начало обработки медиа ID {media_asset_id}")

    async with async_session_maker() as db:
        result = await db.execute(select(MediaAsset).where(MediaAsset.id == media_asset_id))
        media = result.scalar_one_or_none()

        if not media:
            print(f"❌ [WORKER] Ошибка: Медиа {media_asset_id} не найдено в БД.")
            return

        temp_files = []

        try:
            print(f"📥 [WORKER] Скачиваю файл {media.file_name}...")
            local_ext = media.file_name.split(".")[-1]
            temp_media_path = f"uploads/temp/dl_{media_asset_id}.{local_ext}"

            await storage_service.download(media.storage_path, temp_media_path)
            temp_files.append(temp_media_path)

            # --- VISION AI БЛОК (Анализ картинки) ---
            vision_desc = "⚠️ Анализ не запустился"
            
            if media.file_type == "video" and media.trend_item_id:
                print("👁️ [WORKER] Проверка файла для Vision AI...")
                try:
                    # 1. ПРОВЕРЯЕМ, ЕСТЬ ЛИ ВИДЕО В ФАЙЛЕ
                    try:
                        has_video = subprocess.check_output([
                            "ffprobe", "-v", "error", "-select_streams", "v:0", 
                            "-show_entries", "stream=codec_type", "-of", "csv=p=0", 
                            temp_media_path
                        ]).decode().strip()
                    except Exception:
                        has_video = ""

                    if not has_video:
                        print("⚠️ [WORKER] В файле нет видеопотока, только аудио.")
                        vision_desc = "ℹ️ Визуальный анализ пропущен: Файл содержит только звуковую дорожку (нет видеоряда)."
                    else:
                        # 2. ЕСЛИ ВИДЕО ЕСТЬ - ИЗВЛЕКАЕМ КАДРЫ
                        frames_b64 = []
                        with tempfile.TemporaryDirectory() as tmpdir:
                            try:
                                dur_out = subprocess.check_output([
                                    "ffprobe", "-v", "error", "-show_entries", "format=duration",
                                    "-of", "default=noprint_wrappers=1:nokey=1", temp_media_path
                                ])
                                duration = float(dur_out.decode().strip())
                            except Exception:
                                duration = 60.0
                                
                            max_frames = 60
                            fps_val = 1.0 if duration <= max_frames else (max_frames / duration)
                            
                            cmd = [
                                "ffmpeg", "-y", "-i", temp_media_path,
                                "-vf", f"fps={fps_val:.4f},scale=-2:720", 
                                "-q:v", "5",
                                "-vframes", str(max_frames),
                                f"{tmpdir}/frame_%03d.jpg"
                            ]
                            
                            process = subprocess.run(cmd, capture_output=True, text=True)
                            
                            for file in sorted(os.listdir(tmpdir)):
                                if file.endswith(".jpg"):
                                    with open(os.path.join(tmpdir, file), "rb") as f:
                                        frames_b64.append(base64.b64encode(f.read()).decode("utf-8"))
                        
                        if frames_b64:
                            print(f"👁️ [WORKER] Отправляю {len(frames_b64)} кадров в Vision AI...")
                            vision_model = os.getenv("VISION_MODEL", "google/gemini-2.5-flash")
                            llm = OpenRouterProvider(model=vision_model)
                            vision_prompt = (
                                "Ты ИИ-аналитик трендов. Посмотри на эти кадры из короткого видео. "
                                "Опиши подробно, но лаконично: что происходит, кто в кадре, какая атмосфера, "
                                "есть ли танцы, какие эмоции, какие действия совершаются? Это описание пойдет в базу."
                            )
                            vision_desc = await llm.generate_text(prompt=vision_prompt, images_base64=frames_b64)
                            print("✅ [WORKER] Визуал успешно проанализирован!")
                        else:
                            err_log = process.stderr[-800:] if process.stderr else "Пустой лог"
                            vision_desc = f"⚠️ FFmpeg упал (Код {process.returncode}). Лог: {err_log}"
                except Exception as ve:
                    print(f"⚠️ [WORKER] Ошибка Vision AI: {ve}")
                    vision_desc = f"⚠️ Ошибка кода/API: {ve}"
            else:
                vision_desc = "⚠️ Файл не является видео (возможно это аудио)."
            # ----------------------------------------

            target_audio_path = temp_media_path
            if media.file_type == "video":
                print("🎵 [WORKER] Извлекаю аудио из видео...")
                target_audio_path = await media_processor.extract_audio(temp_media_path)
                temp_files.append(target_audio_path)

            print("🤖 [WORKER] Запуск Whisper транскрибации...")
            transcription_result = await transcription_service.transcribe(target_audio_path)

            print("💾 [WORKER] Сохраняю результат в БД...")
            transcript = Transcript(
                trend_item_id=media.trend_item_id,
                media_asset_id=media.id,
                language=transcription_result["language"],
                duration_seconds=transcription_result["duration_seconds"],
                text=transcription_result["text"],
                segments=transcription_result["segments"],
                status="completed",
            )
            db.add(transcript)

            if media.trend_item_id:
                t_res = await db.execute(
                    select(TrendItem).where(TrendItem.id == media.trend_item_id)
                )
                trend_obj = t_res.scalar_one_or_none()
                if trend_obj:
                    if trend_obj.status in ("new", "media_uploaded"):
                        trend_obj.status = "transcribed"
                    
                    trend_obj.visual_description = vision_desc
                    db.add(trend_obj)

            await db.commit()

            print(
                f"✅ [WORKER] Успешно завершено! "
                f"Язык: {transcript.language}, "
                f"Длина текста: {len(transcript.text)} симв."
            )

        except Exception as e:
            print(f"❌ [WORKER] Критическая ошибка при обработке: {str(e)}")

        finally:
            for file_path in temp_files:
                if os.path.exists(file_path):
                    os.remove(file_path)
            print("🧹 [WORKER] Временные файлы удалены.")

    return {"status": "success", "media_asset_id": media_asset_id}

@broker.task
async def analyze_trend_task(analysis_id: int):
    print(f"🚀 [WORKER] Viral analysis ID {analysis_id}")
    async with async_session_maker() as db:
        try:
            analysis = await run_viral_analysis(db, analysis_id=analysis_id)
            print(f"✅ [WORKER] Analysis {analysis.id} → {analysis.status}; topic={analysis.topic!r}")
            return {"status": analysis.status, "analysis_id": analysis.id, "topic": analysis.topic}
        except Exception as e:
            print(f"❌ [WORKER] Analysis {analysis_id} failed: {e}")
            return {"status": "failed", "analysis_id": analysis_id, "error": str(e)}

@broker.task
async def sync_instagram_media_task(account_id: int, max_items: int = 50, only_reels: bool = False):
    print(f"🚀 [WORKER] Sync IG media account_id={account_id} max_items={max_items}")
    async with async_session_maker() as db:
        try:
            res = await db.execute(select(InstagramAccount).where(InstagramAccount.id == account_id))
            account = res.scalar_one_or_none()
            if not account or not account.is_active:
                return {"status": "failed", "error": "account not found or inactive"}

            result = await sync_account_media(db, account, max_items=max_items, only_reels=only_reels)
            print(f"✅ [WORKER] IG sync OK account={account_id}")
            return {"status": "success", **result}
        except Exception as e:
            print(f"❌ [WORKER] IG sync account={account_id} failed: {e}")
            return {"status": "failed", "account_id": account_id, "error": str(e)[:1000]}

@broker.task
async def download_trend_video_task(trend_id: int):
    import tempfile
    import httpx
    from app.services.instagram.downloader import get_universal_video_details

    print(f"🚀 [WORKER] Начало авто-скачивания видео по ссылке для тренда ID {trend_id}")

    async with async_session_maker() as db:
        result = await db.execute(select(TrendItem).where(TrendItem.id == trend_id))
        trend = result.scalar_one_or_none()

        if not trend or not trend.url:
            print(f"❌ [WORKER] Тренд {trend_id} не найден или нет URL")
            return

        with tempfile.TemporaryDirectory() as tmpdir:
            local_filepath = None

            print(f"📥 [WORKER] Ищу прямую ссылку через RapidAPI для {trend.platform}...")
            try:
                details = await get_universal_video_details(trend.url, trend.platform)
                direct_url = details.get("direct_url")
                metrics = details.get("metrics", {})

                if metrics:
                    print(f"📊 [WORKER] Найдены метрики: {metrics}")
                    trend.views = max(trend.views or 0, metrics.get("views", 0))
                    trend.likes = max(trend.likes or 0, metrics.get("likes", 0))
                    trend.comments = max(trend.comments or 0, metrics.get("comments", 0))
                    trend.shares = max(trend.shares or 0, metrics.get("shares", 0))
                    trend.saves = max(trend.saves or 0, metrics.get("saves", 0))

                if direct_url:
                    local_filepath = os.path.join(tmpdir, f"video_{trend.id}.mp4")
                    print(f"📥 [WORKER] Прямая ссылка найдена, скачиваю файл на сервер...")
                    
                    async with httpx.AsyncClient(follow_redirects=True, timeout=120.0) as client:
                        async with client.stream("GET", direct_url) as r:
                            r.raise_for_status()
                            with open(local_filepath, "wb") as f:
                                async for chunk in r.aiter_bytes():
                                    f.write(chunk)
                else:
                    print(f"❌ [WORKER] RapidAPI ответил успешно, но прямая ссылка на видео (.mp4) не найдена в JSON.")
                    if metrics:
                        await recalculate_and_save_score(db, trend)
                        print("✅ [WORKER] Оценка пересчитана на основе метрик, несмотря на ошибку скачивания видео.")
                    return

            except Exception as e:
                print(f"❌ [WORKER] Ошибка получения данных через RapidAPI: {e}")
                return

            if not local_filepath or not os.path.exists(local_filepath):
                print("❌ [WORKER] Не удалось сохранить файл видео.")
                return

            file_size = os.path.getsize(local_filepath)
            file_name = os.path.basename(local_filepath)

            print(f"📥 [WORKER] Файл успешно сохранен локально: {file_name}")

            storage_path = await storage_service.upload_local_file(
                local_filepath, directory=f"trends/{trend.id}"
            )

            media_asset = await create_media_asset(
                db=db,
                workspace_id=trend.workspace_id,
                trend_item_id=trend.id,
                file_type="video",
                mime_type="video/mp4",
                file_name=file_name,
                storage_path=storage_path,
                size_bytes=file_size,
            )

            trend.status = "media_uploaded"
            db.add(trend)
            
            await recalculate_and_save_score(db, trend)

            print(f"✅ [WORKER] Видео скачано, метрики обновлены, оценка пересчитана! Жду ручного запуска транскрибации.")