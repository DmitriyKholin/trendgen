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
from app.models.source import Source, SourceSchedule
from app.services.source_sync import sync_source
from app.services import scheduler_service
import asyncio as _asyncio
from datetime import datetime, timedelta, timezone as _tz
from taskiq import TaskiqScheduler
from taskiq.schedule_sources import LabelScheduleSource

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

# --- Фаза 6.2: рендер видео (тема -> готовый mp4 в storage) ---
from app.services.video.render_task import register_render_task
render_video_task = register_render_task(broker)
print("[worker] registered render_video_task")

# --- Шаг 4: публикация в Telegram (PublishJob -> постинг) ---
from app.services.publishing.publish_task import register_publish_task
publish_job_task = register_publish_task(broker)
print("[worker] registered publish_job_task")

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

            # RapidAPI используется ТОЛЬКО для получения прямой ссылки на видео.
            # Метрики (views/likes/...) отсюда НЕ берём — они идут из RSS/офиц. API.
            print(f"📥 [WORKER] Ищу прямую ссылку на видео через RapidAPI для {trend.platform}...")
            try:
                details = await get_universal_video_details(trend.url, trend.platform)
                direct_url = details.get("direct_url")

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
                    return

            except Exception as e:
                print(f"❌ [WORKER] Ошибка получения ссылки на видео через RapidAPI: {e}")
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


MEDIA_TTL_HOURS = int(os.getenv("MEDIA_TTL_HOURS", "24"))
VIDEO_RETENTION_DAYS = int(os.getenv("VIDEO_RETENTION_DAYS", "30"))  # финалки видео-фабрики (renders/)
BG_CACHE_TTL_DAYS = int(os.getenv("BG_CACHE_TTL_DAYS", "14"))        # кэш стоковых фонов (cache/backgrounds)



@broker.task(schedule=[{"cron": "0 * * * *"}])  # каждый час в 00 минут
async def cleanup_expired_media_task():
    """
    Многоуровневая гигиена диска (каждый час):
      1) СЫРЬЁ (storage_path НЕ 'renders/%') — старше MEDIA_TTL_HOURS.
      2) ФИНАЛКИ видео-фабрики ('renders/%') — старше VIDEO_RETENTION_DAYS.
      3) КЭШ фонов (uploads/cache/backgrounds) — файлы старше BG_CACHE_TTL_DAYS (по mtime).
    Записи MediaAsset сохраняются, помечается только file_deleted_at.
    """
    import time
    from pathlib import Path

    now = datetime.now(_tz.utc)
    cutoff_raw = now - timedelta(hours=MEDIA_TTL_HOURS)
    cutoff_final = now - timedelta(days=VIDEO_RETENTION_DAYS)

    deleted_count = 0
    freed_bytes = 0

    async with async_session_maker() as db:
        # ── Уровень 1: сырьё (короткий TTL) ─────────────────────────────
        raw = (await db.execute(
            select(MediaAsset).where(
                MediaAsset.created_at < cutoff_raw,
                MediaAsset.file_deleted_at.is_(None),
                MediaAsset.storage_path.notlike("renders/%"),
            )
        )).scalars().all()

        # ── Уровень 2: финалки фабрики (длинный TTL) ────────────────────
        finals = (await db.execute(
            select(MediaAsset).where(
                MediaAsset.created_at < cutoff_final,
                MediaAsset.file_deleted_at.is_(None),
                MediaAsset.storage_path.like("renders/%"),
            )
        )).scalars().all()

        for asset, label in [(a, "RAW") for a in raw] + [(a, "FINAL") for a in finals]:
            try:
                ok = await storage_service.delete(asset.storage_path)
                asset.file_deleted_at = datetime.now(_tz.utc)
                db.add(asset)
                if ok:
                    deleted_count += 1
                    freed_bytes += (asset.size_bytes or 0)
                    print(f"🗑️ [CLEANUP/{label}] id={asset.id}: {asset.storage_path}")
                else:
                    print(f"⚠️ [CLEANUP/{label}] id={asset.id} нет на диске, помечаю удалённым.")
            except Exception as e:
                print(f"❌ [CLEANUP/{label}] id={asset.id}: {e}")

        await db.commit()

    # ── Уровень 3: файловая уборка кэша фонов (вне БД) ──────────────────
    bg_deleted = 0
    bg_freed = 0
    bg_dir = Path("uploads/cache/backgrounds")
    bg_cutoff_ts = time.time() - BG_CACHE_TTL_DAYS * 86400
    if bg_dir.is_dir():
        for f in bg_dir.iterdir():
            try:
                if f.is_file() and f.stat().st_mtime < bg_cutoff_ts:
                    sz = f.stat().st_size
                    f.unlink()
                    bg_deleted += 1
                    bg_freed += sz
            except Exception as e:
                print(f"❌ [CLEANUP/BG] {f.name}: {e}")

    mb = round(freed_bytes / (1024 * 1024), 2)
    bg_mb = round(bg_freed / (1024 * 1024), 2)
    print(f"✅ [CLEANUP] Медиа: удалено {deleted_count} ({mb} MB) | "
          f"Кэш фонов: удалено {bg_deleted} ({bg_mb} MB)")
    return {
        "status": "success",
        "deleted": deleted_count, "freed_mb": mb,
        "bg_deleted": bg_deleted, "bg_freed_mb": bg_mb,
    }

# ===========================================================================
#  ФАЗА 3.1 — Scheduler + умный Pipeline источников
# ===========================================================================

@broker.task
async def sync_source_items_task(source_id: int, limit: int = 20):
    """Явный синк источника (ручной запуск из UI или из check_source_task)."""
    print(f"🔄 [SYNC] Источник ID {source_id}, limit={limit}")
    async with async_session_maker() as db:
        res = await db.execute(select(Source).where(Source.id == source_id))
        source = res.scalar_one_or_none()
        if not source:
            print(f"❌ [SYNC] Источник {source_id} не найден.")
            return {"status": "failed", "error": "source not found"}
        try:
            result = await sync_source(db, source, limit=limit)
            print(f"✅ [SYNC] Источник {source_id}: {result}")
            return {"status": "success", "source_id": source_id, **result}
        except Exception as e:
            print(f"❌ [SYNC] Источник {source_id} упал: {e}")
            return {"status": "failed", "source_id": source_id, "error": str(e)[:500]}


@broker.task
async def check_source_task(source_id: int, limit: int = 20):
    """Плановая проверка источника: синк + учёт ошибок + авто-пауза."""
    print(f"🕵️ [CHECK] Источник ID {source_id}")
    async with async_session_maker() as db:
        res = await db.execute(select(Source).where(Source.id == source_id))
        source = res.scalar_one_or_none()
        if not source:
            print(f"❌ [CHECK] Источник {source_id} не найден.")
            return {"status": "failed", "error": "source not found"}

        if not source.is_active:
            print(f"⏸️ [CHECK] Источник {source_id} неактивен — пропуск.")
            return {"status": "skipped", "reason": "inactive"}

        try:
            result = await sync_source(db, source, limit=limit)
        except Exception as e:
            # sync_source внутри уже сделал rollback + пометил source error
            async with async_session_maker() as db2:
                await scheduler_service.register_source_error(db2, source_id, str(e))
            print(f"❌ [CHECK] Источник {source_id} ошибка: {e}")
            return {"status": "failed", "source_id": source_id, "error": str(e)[:500]}

        # успех — сбрасываем счётчик ошибок
        async with async_session_maker() as db2:
            await scheduler_service.register_source_success(db2, source_id)
        print(f"✅ [CHECK] Источник {source_id}: {result}")

        # ШАГ 3.5: после успешного синка — попытка авто-pipeline (гейты внутри)
        try:
            await _trigger_auto_pipeline_for_workspace(source.workspace_id)
        except Exception as _ap_e:
            print(f"⚠️ [AUTO-TRIGGER] не удалось запустить для source={source_id}: {_ap_e}")

        return {"status": "success", "source_id": source_id, **result}


@broker.task
async def update_metrics_task(source_id: int, limit: int = 50):
    """Обновление метрик уже существующих роликов источника.

    Пока это тот же sync_source (он обновляет метрики существующих TrendItem
    по url). Вынесено отдельной задачей, чтобы можно было в будущем сделать
    более лёгкий/частый апдейт только метрик без создания новых.
    """
    print(f"📊 [METRICS] Источник ID {source_id}")
    async with async_session_maker() as db:
        res = await db.execute(select(Source).where(Source.id == source_id))
        source = res.scalar_one_or_none()
        if not source:
            return {"status": "failed", "error": "source not found"}
        try:
            result = await sync_source(db, source, limit=limit)
            return {"status": "success", "source_id": source_id, **result}
        except Exception as e:
            print(f"❌ [METRICS] Источник {source_id} ошибка: {e}")
            return {"status": "failed", "source_id": source_id, "error": str(e)[:500]}


@broker.task(schedule=[{"cron": "* * * * *"}])  # каждую минуту
async def dispatch_source_schedules_task():
    """Диспетчер: читает SourceSchedule, ставит check_source_task с jitter."""
    dispatched = 0
    async with async_session_maker() as db:
        due = await scheduler_service.collect_due_schedules(db)
        if not due:
            return {"status": "success", "dispatched": 0}

        for schedule in due:
            delay = scheduler_service.compute_jitter_delay(schedule)
            source_id = schedule.source_id

            # checkpoint: двигаем next_run_at СРАЗУ (защита от дублей)
            await scheduler_service.mark_scheduled(db, schedule)

            # ставим задачу в очередь с jitter-задержкой
            async def _enqueue(sid=source_id, d=delay):
                if d > 0:
                    await _asyncio.sleep(d)
                await check_source_task.kiq(sid)

            _asyncio.create_task(_enqueue())
            dispatched += 1
            print(f"📤 [DISPATCH] source_id={source_id} jitter={delay:.1f}s "
                  f"priority={schedule.priority}")

    print(f"✅ [DISPATCH] Поставлено задач: {dispatched}")
    return {"status": "success", "dispatched": dispatched}


scheduler = TaskiqScheduler(
    broker=broker,
    sources=[LabelScheduleSource(broker)],
)    

# ===========================================================================
#  ШАГ 3.4 — АВТО-PIPELINE (оркестратор)
#  Ставится диспетчером/скорингом: auto_pipeline_start_task.kiq(trend_id)
#  Ничего не трогает из существующих тасков — только вызывает их через .kiq
#  и переиспользует сервис-функции (run_viral_analysis, adaptations, scripts).
# ===========================================================================

from app.models.workspace_settings import WorkspaceSettings
from app.models.brand import BrandProfile
from app.services.ai_quota import ai_can_spend, ai_spend, AIQuotaError
from app.services.analysis.viral import enqueue_viral_analysis, run_viral_analysis
from app.services.scripts.adaptation import generate_adaptations_for_trend
from app.services.scripts.generator import generate_scripts_for_trend
from app.schemas.adaptation import GenerateAdaptationsRequest

# Сколько раз опрашиваем БД на готовность транскрипта, и с каким интервалом
_AP_POLL_MAX_ATTEMPTS = 40      # 40 * 15s = 10 минут максимум
_AP_POLL_DELAY_SEC = 15


async def _ap_get_settings(db, workspace_id: int):
    res = await db.execute(
        select(WorkspaceSettings).where(WorkspaceSettings.workspace_id == workspace_id)
    )
    return res.scalar_one_or_none()


async def _ap_resolve_brand_id(db, workspace_id: int, settings) -> int | None:
    """Берём бренд из настроек, иначе первый бренд воркспейса."""
    if settings and settings.auto_pipeline_brand_profile_id:
        return settings.auto_pipeline_brand_profile_id
    res = await db.execute(
        select(BrandProfile)
        .where(BrandProfile.workspace_id == workspace_id)
        .order_by(BrandProfile.id.asc())
    )
    brand = res.scalars().first()
    return brand.id if brand else None


@broker.task
async def auto_pipeline_start_task(trend_item_id: int):
    """ФАЗА 1: гейты + запуск скачивания.

    Проверяет настройки/порог/дедуп, тратит квоту rapidapi, ставит
    download_trend_video_task (если видео ещё нет), затем ставит фазу 2 (poll).
    Если видео + транскрипт уже готовы — сразу переходит к фазе 2.
    """
    print(f"🤖 [AUTO] START trend_id={trend_item_id}")
    async with async_session_maker() as db:
        res = await db.execute(select(TrendItem).where(TrendItem.id == trend_item_id))
        trend = res.scalar_one_or_none()
        if not trend:
            print(f"❌ [AUTO] trend {trend_item_id} не найден")
            return {"status": "failed", "error": "trend not found"}

        # ---- ГЕЙТЫ (ничего не тратим, если не проходит) ----
        settings = await _ap_get_settings(db, trend.workspace_id)
        if not settings or not settings.auto_pipeline_enabled:
            print(f"⏸️ [AUTO] auto-pipeline выключен для ws={trend.workspace_id}")
            return {"status": "skipped", "reason": "disabled"}

        # дедуп: уже в работе / уже сделан
        if trend.auto_pipeline_status in ("processing", "done"):
            print(f"⏭️ [AUTO] trend {trend_item_id} уже '{trend.auto_pipeline_status}' — пропуск")
            return {"status": "skipped", "reason": f"already_{trend.auto_pipeline_status}"}

        # порог скора
        threshold = settings.auto_pipeline_threshold or 0.0
        if (trend.trend_score or 0.0) < threshold:
            print(f"⏭️ [AUTO] score {trend.trend_score} < threshold {threshold} — пропуск")
            return {"status": "skipped", "reason": "below_threshold"}

        # бренд обязателен для адаптаций/сценариев
        brand_id = await _ap_resolve_brand_id(db, trend.workspace_id, settings)
        if not brand_id:
            print(f"⏭️ [AUTO] нет бренд-профиля в ws={trend.workspace_id} — пропуск")
            trend.auto_pipeline_status = "skipped_limit"
            db.add(trend)
            await db.commit()
            return {"status": "skipped", "reason": "no_brand"}

        # есть ли уже скачанное медиа?
        media_res = await db.execute(
            select(MediaAsset).where(
                MediaAsset.trend_item_id == trend.id,
                MediaAsset.file_type == "video",
            )
        )
        has_media = media_res.scalars().first() is not None

        # уже транскрибировано + есть визуал? → сразу фаза 2
        has_vision = bool(trend.visual_description and trend.visual_description.strip())
        if has_media and trend.status == "transcribed" and has_vision:
            trend.auto_selected = True
            trend.auto_pipeline_status = "processing"
            db.add(trend)
            await db.commit()
            print(f"✅ [AUTO] медиа+транскрипт готовы → сразу фаза 2")
            await auto_pipeline_run_task.kiq(trend_item_id, 0, brand_id)
            return {"status": "queued_run"}

        # нужно скачать — проверяем квоту rapidapi
        if not has_media:
            if not await ai_can_spend("rapidapi", 1):
                print(f"🚫 [AUTO] лимит rapidapi исчерпан — skipped_limit")
                trend.auto_pipeline_status = "skipped_limit"
                db.add(trend)
                await db.commit()
                return {"status": "skipped", "reason": "quota_rapidapi"}

            if not trend.url:
                print(f"⏭️ [AUTO] у тренда нет URL для скачивания — skipped_no_video")
                trend.auto_pipeline_status = "skipped_no_video"
                db.add(trend)
                await db.commit()
                return {"status": "skipped", "reason": "no_url"}

            await ai_spend("rapidapi", 1)

        # помечаем в работу и запускаем цепочку скачивания
        trend.auto_selected = True
        trend.auto_pipeline_status = "processing"
        db.add(trend)
        await db.commit()

    # вне сессии: ставим существующие таски (у них свои сессии)
    if not has_media:
        print(f"📥 [AUTO] ставлю download_trend_video_task({trend_item_id})")
        await download_trend_video_task.kiq(trend_item_id)

    # ставим фазу 2 (poll ждёт готовность медиа/транскрипта)
    await auto_pipeline_run_task.kiq(trend_item_id, 0, brand_id)
    print(f"📤 [AUTO] фаза 2 (run) поставлена для trend={trend_item_id}")
    return {"status": "queued_run"}


@broker.task
async def auto_pipeline_run_task(trend_item_id: int, attempt: int = 0, brand_id: int | None = None):
    """ФАЗА 2: ждёт транскрипт/vision (poll) → viral → adaptations → scripts."""
    print(f"🤖 [AUTO-RUN] trend={trend_item_id} attempt={attempt}")

    async with async_session_maker() as db:
        res = await db.execute(select(TrendItem).where(TrendItem.id == trend_item_id))
        trend = res.scalar_one_or_none()
        if not trend:
            return {"status": "failed", "error": "trend not found"}

        settings = await _ap_get_settings(db, trend.workspace_id)
        if not settings or not settings.auto_pipeline_enabled:
            return {"status": "skipped", "reason": "disabled"}

        if brand_id is None:
            brand_id = await _ap_resolve_brand_id(db, trend.workspace_id, settings)
        if not brand_id:
            trend.auto_pipeline_status = "skipped_limit"
            db.add(trend)
            await db.commit()
            return {"status": "skipped", "reason": "no_brand"}

        # есть ли уже медиа? если после download-таска файла нет и попытки кончились → no_video
        media_res = await db.execute(
            select(MediaAsset).where(
                MediaAsset.trend_item_id == trend.id,
                MediaAsset.file_type == "video",
            )
        )
        has_media = media_res.scalars().first() is not None
        has_vision = bool(trend.visual_description and trend.visual_description.strip())
        is_transcribed = trend.status in ("transcribed", "analyzed")

        # если медиа скачано, но транскрибация ещё не запускалась — запустим её
        if has_media and not is_transcribed and not has_vision:
            # берём последний media asset и ставим транскрибацию (если ещё не в процессе)
            mres = await db.execute(
                select(MediaAsset)
                .where(MediaAsset.trend_item_id == trend.id, MediaAsset.file_type == "video")
                .order_by(MediaAsset.id.desc())
            )
            media = mres.scalars().first()
            # запускаем транскрибацию только один раз, на attempt==0..1
            if media and attempt <= 1:
                print(f"🤖 [AUTO-RUN] ставлю transcribe_media_task({media.id})")
                await transcribe_media_task.kiq(media.id)

    # ---- POLL: не готово → перепланируем себя ----
    if not (has_media and (is_transcribed or has_vision)):
        if attempt >= _AP_POLL_MAX_ATTEMPTS:
            print(f"⏱️ [AUTO-RUN] таймаут ожидания транскрипта trend={trend_item_id}")
            async with async_session_maker() as db2:
                r = await db2.execute(select(TrendItem).where(TrendItem.id == trend_item_id))
                t = r.scalar_one_or_none()
                if t:
                    t.auto_pipeline_status = "skipped_no_video" if not has_media else "failed"
                    db2.add(t)
                    await db2.commit()
            return {"status": "failed", "reason": "timeout_waiting_transcript"}

        async def _repoll(tid=trend_item_id, at=attempt + 1, bid=brand_id):
            await _asyncio.sleep(_AP_POLL_DELAY_SEC)
            await auto_pipeline_run_task.kiq(tid, at, bid)

        _asyncio.create_task(_repoll())
        print(f"⏳ [AUTO-RUN] не готово, повтор через {_AP_POLL_DELAY_SEC}s (attempt {attempt+1})")
        return {"status": "waiting", "attempt": attempt}

    # ---- ГОТОВО: viral → adaptations → scripts ----
    async with async_session_maker() as db:
        try:
            res = await db.execute(select(TrendItem).where(TrendItem.id == trend_item_id))
            trend = res.scalar_one_or_none()
            if not trend:
                return {"status": "failed", "error": "trend not found (phase run)"}

            settings = await _ap_get_settings(db, trend.workspace_id)
            ideas_per_video = (settings.auto_pipeline_ideas_per_video if settings else 3) or 3

            # 1) VIRAL ANALYSIS
            print(f"🧬 [AUTO-RUN] viral analysis для trend={trend_item_id}")
            analysis = await enqueue_viral_analysis(db, trend_item_id=trend_item_id)
            analysis = await run_viral_analysis(db, analysis_id=analysis.id)
            if analysis.status != "completed":
                raise RuntimeError(f"viral analysis не completed: {analysis.status}")

            # 2) ADAPTATIONS (создаёт AdaptationIdea в БД)
            print(f"💡 [AUTO-RUN] адаптации (brand={brand_id})")
            req = GenerateAdaptationsRequest(
                viral_analysis_id=analysis.id,
                use_manual_filters=False,
                brand_profile_id=brand_id,
                folder="live_video",
            )
            ideas = await generate_adaptations_for_trend(
                db,
                trend=trend,
                analysis=analysis,
                req=req,
                workspace_id=trend.workspace_id,
            )
            if not ideas:
                raise RuntimeError("адаптации не сгенерированы")

            # берём первую идею и генерим по ней сценарии
            first_idea = ideas[0]
            print(f"✍️ [AUTO-RUN] сценарии по idea={first_idea.id} count={ideas_per_video}")
            scripts = await generate_scripts_for_trend(
                db,
                trend_item_id=trend_item_id,
                adaptation_idea_id=first_idea.id,
                viral_analysis_id=analysis.id,
                count=ideas_per_video,
            )

            trend.auto_pipeline_status = "done"
            db.add(trend)
            await db.commit()
            print(f"✅ [AUTO-RUN] DONE trend={trend_item_id}: "
                  f"analysis={analysis.id}, ideas={len(ideas)}, scripts={len(scripts)}")
            return {
                "status": "done",
                "trend_item_id": trend_item_id,
                "analysis_id": analysis.id,
                "ideas": len(ideas),
                "scripts": len(scripts),
            }

        except AIQuotaError as e:
            print(f"🚫 [AUTO-RUN] квота исчерпана: {e}")
            await db.rollback()
            async with async_session_maker() as db3:
                r = await db3.execute(select(TrendItem).where(TrendItem.id == trend_item_id))
                t = r.scalar_one_or_none()
                if t:
                    t.auto_pipeline_status = "skipped_limit"
                    db3.add(t)
                    await db3.commit()
            return {"status": "skipped", "reason": "quota"}

        except Exception as e:
            print(f"❌ [AUTO-RUN] ошибка pipeline trend={trend_item_id}: {e}")
            await db.rollback()
            async with async_session_maker() as db3:
                r = await db3.execute(select(TrendItem).where(TrendItem.id == trend_item_id))
                t = r.scalar_one_or_none()
                if t:
                    t.auto_pipeline_status = "failed"
                    db3.add(t)
                    await db3.commit()
            return {"status": "failed", "error": str(e)[:500]}


# ===========================================================================
#  ШАГ 3.5 — Триггер авто-pipeline после синка источника
# ===========================================================================

async def _trigger_auto_pipeline_for_workspace(workspace_id: int) -> int:
    """После синка: выбрать top-N кандидатов выше порога и запустить pipeline.

    N = settings.auto_pipeline_max_videos. Дедуп: берём только тренды, у которых
    auto_pipeline_status пуст (ещё не запускался). Каждый auto_pipeline_start_task
    сам перепроверит все гейты (порог/квоты/бренд) — здесь лишь грубый отбор.
    Возвращает число поставленных задач.
    """
    async with async_session_maker() as db:
        settings = await _ap_get_settings(db, workspace_id)
        if not settings or not settings.auto_pipeline_enabled:
            return 0

        threshold = settings.auto_pipeline_threshold or 0.0
        max_videos = settings.auto_pipeline_max_videos or 1

        # кандидаты: выше порога, pipeline ещё не запускался, есть URL
        res = await db.execute(
            select(TrendItem.id)
            .where(
                TrendItem.workspace_id == workspace_id,
                TrendItem.trend_score >= threshold,
                TrendItem.auto_pipeline_status.is_(None),
                TrendItem.url.isnot(None),
            )
            .order_by(TrendItem.trend_score.desc())
            .limit(max_videos)
        )
        candidate_ids = [row[0] for row in res.all()]

    if not candidate_ids:
        return 0

    for tid in candidate_ids:
        await auto_pipeline_start_task.kiq(tid)
        print(f"🤖 [AUTO-TRIGGER] ws={workspace_id} → auto_pipeline_start_task({tid})")

    print(f"✅ [AUTO-TRIGGER] ws={workspace_id}: поставлено {len(candidate_ids)} задач")
    return len(candidate_ids)


# ===========================================================================
#  Ф10.1-b — Диспетчер автопостинга из КОНТЕНТ-ПЛАНА
#  Аналог dispatch_source_schedules_task, но для ContentPlanItem.
#  Ничего не публикует сам: создаёт PublishJob(queued) и дёргает
#  существующий publish_job_task.kiq(job_id). Защита от дублей: пункт
#  переводится в publishing ДО .kiq (внутри build_publish_job_for_item).
# ===========================================================================

from app.crud import crud_content_plan_item as _cpi_crud
from app.services.publishing.content_plan_dispatch import (
    build_publish_job_for_item as _build_publish_job_for_item,
    DispatchSkip as _DispatchSkip,
)


@broker.task(schedule=[{"cron": "* * * * *"}])  # каждую минуту
async def dispatch_content_plan_publish_task():
    """Диспетчер: scheduled + scheduled_at<=now → PublishJob → publish_job_task."""
    dispatched = 0
    skipped = 0
    async with async_session_maker() as db:
        due = await _cpi_crud.list_due_for_publish(db, limit=50)
        if not due:
            return {"status": "success", "dispatched": 0}

        for item in due:
            item_id = item.id
            try:
                job_id = await _build_publish_job_for_item(db, item)
            except _DispatchSkip as e:
                skipped += 1
                print(f"⏭️ [CP-PUBLISH] item={item_id} пропущен: {e}")
                continue
            except Exception as e:
                skipped += 1
                print(f"❌ [CP-PUBLISH] item={item_id} ошибка сборки job: {e}")
                # не роняем весь тик из-за одного пункта
                try:
                    await db.rollback()
                except Exception:
                    pass
                continue

            # ставим публикацию в очередь (исполнитель — существующий таск)
            await publish_job_task.kiq(job_id)
            dispatched += 1
            print(f"📤 [CP-PUBLISH] item={item_id} → publish_job_task(job={job_id})")

    print(f"✅ [CP-PUBLISH] dispatched={dispatched} skipped={skipped}")
    return {"status": "success", "dispatched": dispatched, "skipped": skipped}
