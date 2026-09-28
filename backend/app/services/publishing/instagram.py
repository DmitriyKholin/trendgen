"""
InstagramPublisher — публикация Reels через Instagram Graph API v21.0.

account = ORM InstagramAccount (ig_user_id / access_token_encrypted / workspace_id).
db здесь НЕ обязателен (токен долгоживущий, рефреш — отдельный процесс).

Не кидает исключений наружу: при любой ошибке → PublishResult(success=False, message=...).

Instagram-специфика:
  - requires_public_url = True: IG САМ скачивает видео по media_url (нужен HTTPS).
  - Флоу: create container → wait FINISHED (IG транскодит) → media_publish → permalink.
  - Только видео (Reels). Фото/карусели — отдельная задача.
  - caption = caption + hashtags (base._compose_caption).
"""
from __future__ import annotations

from typing import Any, Optional

from app.services.publishing.base import (
    PublishTarget,
    PublishRequest,
    PublishResult,
    MediaKind,
)
from app.services.instagram.publish_api import publish_reel
from app.services.instagram.media import graph_get, GraphAPIError
from app.crud.crud_instagram_account import get_plain_token


class InstagramPublisher(PublishTarget):
    platform = "instagram"
    supported_kinds = (MediaKind.VIDEO,)
    requires_public_url = True  # IG сам скачивает видео по HTTPS URL

    def __init__(self, account: Any = None, db: Any = None) -> None:
        super().__init__(account, db)
        # ORM InstagramAccount
        self._ig_user_id: Optional[str] = getattr(account, "ig_user_id", None)
        self._username: Optional[str] = getattr(account, "username", None)

    def _fail(self, msg: str, raw: Any = None) -> PublishResult:
        return PublishResult(
            success=False,
            platform=self.platform,
            message=msg,
            raw={"error": raw} if raw is not None else None,
        )

    def _token(self) -> Optional[str]:
        if self.account is None:
            return None
        try:
            return get_plain_token(self.account)
        except Exception:
            return None

    # ---------- healthcheck ----------
    async def healthcheck(self) -> bool:
        """Токен валиден И IG-аккаунт доступен (GET {ig_user_id}?fields=id)."""
        if self.account is None or not self._ig_user_id:
            return False
        token = self._token()
        if not token:
            return False
        try:
            resp = await graph_get(self._ig_user_id, token, {"fields": "id"})
            return bool(resp.get("id"))
        except Exception:
            return False

    # ---------- publish ----------
    async def publish(self, request: PublishRequest) -> PublishResult:
        # --- базовые проверки контракта ---
        if self.account is None:
            return self._fail("Instagram: не передан account")
        if not self._ig_user_id:
            return self._fail("Instagram: у аккаунта нет ig_user_id")
        if request.kind != MediaKind.VIDEO:
            return self._fail(
                f"Instagram поддерживает только видео/Reels (получено: {request.kind.value})"
            )
        if not request.media_url:
            return self._fail(
                "Instagram: не задан media_url (публичный HTTPS URL видео обязателен — IG качает сам)"
            )

        token = self._token()
        if not token:
            return self._fail("Instagram: не удалось получить access_token (переподключите аккаунт)")

        # --- caption = caption + hashtags ---
        caption = self._compose_caption(request)

        extra = request.extra or {}
        share_to_feed = bool(extra.get("share_to_feed", True))
        # разумные дефолты polling (Reel обрабатывается IG-ом)
        max_wait = float(extra.get("max_wait", 180.0))
        interval = float(extra.get("interval", 5.0))

        # --- публикация Reel (create → wait → publish) ---
        try:
            result = await publish_reel(
                self._ig_user_id,
                token,
                video_url=request.media_url,
                caption=caption,
                share_to_feed=share_to_feed,
                max_wait=max_wait,
                interval=interval,
            )
        except GraphAPIError as ge:
            return self._fail(f"Instagram publish failed: {ge}", raw=getattr(ge, "body", None))
        except Exception as e:
            return self._fail(f"Instagram publish failed: {e}")

        media_id = result.get("id")
        permalink = result.get("permalink")
        if not media_id:
            return self._fail("Instagram: не получен media_id после публикации", raw=result)

        return PublishResult(
            success=True,
            platform=self.platform,
            external_id=str(media_id),
            external_url=permalink,
            message="Опубликовано в Instagram (Reels)",
            raw=result,
        )
