"""
YouTubePublisher — загрузка видео на YouTube через Data API v3 (resumable upload).

account = ORM YouTubeAccount (access_token / refresh_token / channel_id).
db нужен для ensure_valid_token() — рефреша access_token перед заливкой.

Не кидает исключений наружу: при любой ошибке → PublishResult(success=False, message=...).

YouTube-специфика:
  - title обязателен, ≤100 символов.
  - privacy_status: public | private | unlisted (дефолт private — безопасно).
  - tags: из extra["tags"] или из hashtags запроса.
  - Shorts: вертикаль 1080×1920 ≤60с + #Shorts в описании — YT классифицирует сам.
  - Квота: 1 upload = 1600 units (учёт в Ф2.5).
"""
from __future__ import annotations

from typing import Any, Optional

from app.services.publishing.base import (
    PublishTarget,
    PublishRequest,
    PublishResult,
    MediaKind,
)
from app.services.youtube import api_client as yt_api
from app.services import ai_quota


class YouTubePublisher(PublishTarget):
    platform = "youtube"
    supported_kinds = (MediaKind.VIDEO,)
    requires_public_url = False  # грузим локальный файл напрямую (resumable)

    def __init__(self, account: Any = None, db: Any = None) -> None:
        super().__init__(account, db)
        # ORM YouTubeAccount
        self._channel_id: Optional[str] = getattr(account, "channel_id", None)
        self._channel_name: Optional[str] = getattr(account, "channel_name", None)

    def _fail(self, msg: str, raw: Any = None) -> PublishResult:
        return PublishResult(
            success=False,
            platform=self.platform,
            message=msg,
            raw={"error": raw} if raw is not None else None,
        )

    # ---------- healthcheck ----------
    async def healthcheck(self) -> bool:
        """Токен валиден (рефрешится при необходимости) И канал существует."""
        if self.account is None or self.db is None:
            return False
        try:
            token = await yt_api.ensure_valid_token(self.db, self.account)
            if not self._channel_id:
                return False
            stats = await yt_api.get_channel_stats(token, self._channel_id)
            return bool(stats)  # непустой dict = канал есть
        except Exception:
            return False

    # ---------- publish ----------
    async def publish(self, request: PublishRequest) -> PublishResult:
        # --- базовые проверки контракта ---
        if self.account is None:
            return self._fail("YouTube: не передан account")
        if self.db is None:
            return self._fail("YouTube: не передан db (нужен для refresh токена)")
        if request.kind != MediaKind.VIDEO:
            return self._fail(
                f"YouTube поддерживает только видео (получено: {request.kind.value})"
            )
        if not request.media_path:
            return self._fail("YouTube: не задан media_path (локальный файл видео)")

        # --- title обязателен, ≤100 ---
        title = (request.title or "").strip()
        if not title:
            # fallback: первая строка caption, иначе — имя канала
            if request.caption and request.caption.strip():
                title = request.caption.strip().splitlines()[0][:100]
            if not title:
                return self._fail("YouTube: обязателен заголовок (title)")
        title = title[:100]

        # --- description = caption + hashtags (из base._compose_caption) ---
        description = self._compose_caption(request)

        extra = request.extra or {}

        # --- Shorts: дописать #Shorts в описание, если попросили ---
        is_short = bool(extra.get("is_short") or extra.get("short"))
        if is_short and "#shorts" not in description.lower():
            description = (description + "\n\n#Shorts").strip()

        # --- tags: extra["tags"] приоритетнее, иначе из hashtags ---
        tags = extra.get("tags")
        if not isinstance(tags, list) or not tags:
            tags = [t.lstrip("#") for t in (request.hashtags or []) if t.strip()]

        # --- privacy_status: дефолт private (безопасно) ---
        privacy_status = str(extra.get("privacy_status", "private")).strip().lower()
        if privacy_status not in ("public", "private", "unlisted"):
            privacy_status = "private"

        category_id = str(extra.get("category_id", "22"))
        made_for_kids = bool(extra.get("made_for_kids", False))

        # --- 0) мягкая проверка дневной квоты проекта (fail-soft) ---
        try:
            if not await ai_quota.ai_can_spend("youtube_upload", 1):
                usage = await ai_quota.ai_usage()
                yt_u = usage.get("youtube_upload", {})
                return self._fail(
                    f"YouTube: дневной лимит заливок проекта исчерпан "
                    f"({yt_u.get('used')}/{yt_u.get('limit')}). Попробуйте завтра."
                )
        except Exception as _qe:
            # Redis недоступен — не блокируем постинг (квота лишь предохранитель)
            print(f"⚠️ [YT] проверка квоты пропущена (fail-soft): {_qe}")

        # --- 1) валидный access_token (рефреш при необходимости) ---
        try:
            access_token = await yt_api.ensure_valid_token(self.db, self.account)
        except ValueError as ve:
            # истёк токен + нет refresh_token → нужна переавторизация
            return self._fail(f"YouTube: {ve}")
        except Exception as e:
            return self._fail(f"YouTube: ошибка обновления токена: {e}")

        # --- 2) заливка видео (resumable) ---
        try:
            result = await yt_api.upload_video(
                access_token,
                file_path=request.media_path,
                title=title,
                description=description,
                tags=tags,
                privacy_status=privacy_status,
                category_id=category_id,
                made_for_kids=made_for_kids,
            )
        except Exception as e:
            return self._fail(f"YouTube upload failed: {e}")

        video_id = result.get("video_id")
        url = result.get("url")
        if not video_id:
            return self._fail("YouTube: не получен video_id после заливки", raw=result.get("raw"))

        # --- списываем квоту ТОЛЬКО при успешной заливке (fail-soft) ---
        try:
            await ai_quota.ai_spend("youtube_upload", 1)
        except Exception as _se:
            print(f"⚠️ [YT] списание квоты пропущено (fail-soft): {_se}")

        return PublishResult(
            success=True,
            platform=self.platform,
            external_id=str(video_id),
            external_url=url,
            message=f"Опубликовано на YouTube ({privacy_status})",
            raw=result.get("raw"),
        )
