"""
TelegramPublisher — публикация через Bot API (метод A).

Креды приходят ИЗВНЕ (per-workspace): объект `account` с полями
  - bot_token   : str  (расшифрованный токен бота @BotFather)
  - channel_ref : str  (@channel_username ИЛИ -100xxxxxxxxxx)

Publisher НЕ знает откуда креды (из БД TelegramTarget / из .env для теста) —
это забота вызывающего кода. Готов к мультитенантности из коробки.

Bot API: https://core.telegram.org/bots/api
Лимит файла при отправке: 50 МБ (наши ролики ~46 МБ проходят).
"""
from __future__ import annotations

import os
from typing import Any, Optional

import httpx

from app.services.publishing.base import (
    PublishTarget,
    PublishRequest,
    PublishResult,
    MediaKind,
)

_API = "https://api.telegram.org/bot{token}/{method}"
_TIMEOUT = httpx.Timeout(120.0, connect=15.0)  # видео грузится долго


class TelegramPublisher(PublishTarget):
    platform = "telegram"
    supported_kinds = (MediaKind.VIDEO, MediaKind.PHOTO, MediaKind.TEXT)
    requires_public_url = False  # грузим файл напрямую, публичный URL не нужен

    def __init__(self, account: Any = None, db: Any = None) -> None:
        super().__init__(account, db)
        self._bot_token: Optional[str] = getattr(account, "bot_token", None)
        self._channel_ref: Optional[str] = getattr(account, "channel_ref", None)

    # ---------- helpers ----------
    def _url(self, method: str) -> str:
        return _API.format(token=self._bot_token, method=method)

    @staticmethod
    def _post_link(channel_ref: str, message_id: int | str) -> Optional[str]:
        """Строит t.me-ссылку на пост (только для публичных @-каналов)."""
        ref = (channel_ref or "").strip()
        if ref.startswith("@"):
            return f"https://t.me/{ref.lstrip('@')}/{message_id}"
        # для числовых -100… публичной ссылки нет
        return None

    def _fail(self, msg: str, raw: Any = None) -> PublishResult:
        return PublishResult(
            success=False, platform=self.platform, message=msg,
            raw={"error": raw} if raw is not None else None,
        )

    # ---------- healthcheck ----------
    async def healthcheck(self) -> bool:
        """Токен валиден И бот имеет доступ к каналу."""
        if not self._bot_token or not self._channel_ref:
            return False
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as cli:
                me = await cli.get(self._url("getMe"))
                if not (me.status_code == 200 and me.json().get("ok")):
                    return False
                chat = await cli.get(
                    self._url("getChat"),
                    params={"chat_id": self._channel_ref},
                )
                return chat.status_code == 200 and chat.json().get("ok", False)
        except Exception:
            return False

    # ---------- publish ----------
    async def publish(self, request: PublishRequest) -> PublishResult:
        if not self._bot_token:
            return self._fail("Не задан bot_token таргета")
        if not self._channel_ref:
            return self._fail("Не задан канал (channel_ref) таргета")

        caption = self._compose_caption(request)  # caption + хэштеги (из base)

        try:
            if request.kind == MediaKind.TEXT:
                return await self._send_text(caption or request.title or "")
            if request.kind == MediaKind.PHOTO:
                return await self._send_media("sendPhoto", "photo", request, caption)
            # default: VIDEO
            return await self._send_media("sendVideo", "video", request, caption)
        except httpx.TimeoutException:
            return self._fail("Telegram: таймаут при отправке (файл слишком большой?)")
        except Exception as e:
            return self._fail(f"Telegram: неожиданная ошибка: {e}")

    # ---------- senders ----------
    async def _send_text(self, text: str) -> PublishResult:
        if not text.strip():
            return self._fail("Пустой текст для sendMessage")
        async with httpx.AsyncClient(timeout=_TIMEOUT) as cli:
            r = await cli.post(self._url("sendMessage"), data={
                "chat_id": self._channel_ref,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": "false",
            })
        return self._parse_response(r)

    async def _send_media(
        self, method: str, field: str,
        request: PublishRequest, caption: str,
    ) -> PublishResult:
        path = request.media_path
        if not path or not os.path.exists(path):
            return self._fail(f"Файл не найден: {path}")

        size_mb = os.path.getsize(path) / (1024 * 1024)
        if size_mb > 50:
            return self._fail(
                f"Файл {size_mb:.1f} МБ > 50 МБ (лимит Bot API). "
                f"Понадобится userbot-метод (позже)."
            )

        data = {
            "chat_id": self._channel_ref,
            "caption": caption or "",
            "parse_mode": "HTML",
        }
        if method == "sendVideo":
            data["supports_streaming"] = "true"

        async with httpx.AsyncClient(timeout=_TIMEOUT) as cli:
            with open(path, "rb") as fh:
                files = {field: (os.path.basename(path), fh, "application/octet-stream")}
                r = await cli.post(self._url(method), data=data, files=files)
        return self._parse_response(r)

    # ---------- response parsing ----------
    def _parse_response(self, r: httpx.Response) -> PublishResult:
        try:
            payload = r.json()
        except Exception:
            return self._fail(f"Telegram: не-JSON ответ (HTTP {r.status_code})",
                              raw=r.text[:500])

        if r.status_code == 200 and payload.get("ok"):
            msg = payload.get("result", {})
            mid = msg.get("message_id")
            return PublishResult(
                success=True,
                platform=self.platform,
                external_id=str(mid) if mid is not None else None,
                external_url=self._post_link(self._channel_ref, mid) if mid else None,
                message="Опубликовано в Telegram",
                raw=payload,
            )

        # Telegram-ошибка (ok=false): description + error_code
        desc = payload.get("description", "неизвестная ошибка")
        code = payload.get("error_code")
        hint = ""
        if code == 403:
            hint = " (бот не админ канала или заблокирован — добавьте бота админом)"
        elif code == 400 and "chat not found" in desc.lower():
            hint = " (канал не найден — проверьте @username / -100…id)"
        return self._fail(f"Telegram [{code}]: {desc}{hint}", raw=payload)
