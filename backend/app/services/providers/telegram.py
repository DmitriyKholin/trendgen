"""
Telegram-провайдер (Telethon / MTProto).

Читает ПУБЛИЧНЫЕ каналы: посты, views, реакции, форварды, дату.
Работает под тех-аккаунтом: session string берётся из .env
(TELEGRAM_SESSION_STRING, единая на весь сервис). Для обратной
совместимости также поддерживается зашифрованная сессия в
source.config['session_encrypted'].
api_id/api_hash — из .env.

Контракт — как у остальных провайдеров (PlatformProvider):
  • fetch_profile(query)          -> ProfileData
  • fetch_items(query, limit)     -> List[ItemData]
  • fetch_metrics(external_id)    -> MetricsData
  • fetch_post(query, message_id) -> ItemData   (доп. метод для "пост → сценарий")

external_id формат: "channel_username:message_id"  (напр. "durov:123")

query может быть:
  • @username
  • username
  • https://t.me/username
  • https://t.me/username/123   (ссылка на конкретный пост)
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv

from app.core.token_crypto import decrypt_token
from app.services.providers.base import (
    PlatformProvider,
    ProfileData,
    ItemData,
    MetricsData,
)

load_dotenv()

_API_ID_RAW = os.getenv("TELEGRAM_API_ID", "").strip()
_API_HASH = os.getenv("TELEGRAM_API_HASH", "").strip()

TME_URL = "https://t.me/{username}/{msg_id}"
TME_CHANNEL_URL = "https://t.me/{username}"


class TelegramProvider(PlatformProvider):
    platform = "telegram"
    supported_source_types = ("telegram_channel",)

    # ---------- config / auth ----------
    @property
    def _api_id(self) -> int:
        if not _API_ID_RAW:
            raise RuntimeError("TELEGRAM_API_ID не задан в .env")
        try:
            return int(_API_ID_RAW)
        except ValueError:
            raise RuntimeError(f"TELEGRAM_API_ID должен быть числом: {_API_ID_RAW!r}")

    @property
    def _api_hash(self) -> str:
        if not _API_HASH:
            raise RuntimeError("TELEGRAM_API_HASH не задан в .env")
        return _API_HASH

    def _get_session_string(self) -> str:
        """
        Session string тех-аккаунта — общая на весь сервис.

        Приоритет:
          1) legacy: source.config['session_encrypted'] (зашифрована) —
             чтобы не ломать уже привязанные источники;
          2) основной путь: TELEGRAM_SESSION_STRING из .env (plain).
        """
        # 1) legacy — если у источника уже привязана своя сессия
        enc = (self.config or {}).get("session_encrypted")
        if enc:
            return decrypt_token(enc)

        # 2) единая сессия сервиса из .env
        env_session = os.getenv("TELEGRAM_SESSION_STRING", "").strip()
        if env_session:
            return env_session

        raise RuntimeError(
            "Telegram session не найдена. Задай TELEGRAM_SESSION_STRING в .env "
            "(получить через telegram_login.py) либо привяжи сессию через API."
        )

    def _make_client(self):
        """Создаёт (не подключает) Telethon-клиент из session string."""
        # Импорт внутри метода: telethon тяжёлый, не нужен при импорте фабрики.
        from telethon import TelegramClient
        from telethon.sessions import StringSession

        session_string = self._get_session_string()
        return TelegramClient(
            StringSession(session_string),
            self._api_id,
            self._api_hash,
        )

    # ---------- helpers ----------
    @staticmethod
    def _parse_query(query: str) -> Tuple[str, Optional[int]]:
        """Возвращает (username, message_id|None) из разных форматов query."""
        if not query:
            raise ValueError("Пустой query для Telegram")
        q = query.strip()

        # https://t.me/username/123  или  https://t.me/username
        m = re.search(r"t\.me/([A-Za-z0-9_]+)(?:/(\d+))?", q)
        if m:
            username = m.group(1)
            msg_id = int(m.group(2)) if m.group(2) else None
            return username, msg_id

        # @username / username
        username = q.lstrip("@")
        if not re.fullmatch(r"[A-Za-z0-9_]{3,}", username):
            raise ValueError(f"Не удалось распознать Telegram-канал из: {query!r}")
        return username, None

    @staticmethod
    def _sum_reactions(message: Any) -> Optional[int]:
        """Сумма всех реакций поста (👍❤️🔥...)."""
        reactions = getattr(message, "reactions", None)
        if not reactions:
            return None
        results = getattr(reactions, "results", None)
        if not results:
            return None
        total = 0
        for r in results:
            total += getattr(r, "count", 0) or 0
        return total or None

    def _message_to_item(
        self,
        message: Any,
        username: str,
        display_name: Optional[str] = None,
    ) -> ItemData:
        """Конвертирует Telethon Message -> ItemData (нейтральный DTO)."""
        msg_id = message.id
        text = message.message or ""

        published_at: Optional[datetime] = getattr(message, "date", None)

        views = getattr(message, "views", None)
        forwards = getattr(message, "forwards", None)
        likes = self._sum_reactions(message)

        # comments/replies — если у канала есть чат обсуждений
        comments = None
        replies = getattr(message, "replies", None)
        if replies is not None:
            comments = getattr(replies, "replies", None)

        return ItemData(
            external_id=f"{username}:{msg_id}",
            url=TME_URL.format(username=username, msg_id=msg_id),
            platform=self.platform,
            title=None,
            description=text,
            caption=text,
            author_username=username,
            author_external_id=str(getattr(message, "peer_id", "") or username),
            published_at=published_at,
            metrics=MetricsData(
                views=views,
                likes=likes,
                comments=comments,
                shares=forwards,
                raw={
                    "views": views,
                    "forwards": forwards,
                    "reactions_total": likes,
                },
            ),
            raw={
                "source": "telethon",
                "message_id": msg_id,
                "grouped_id": getattr(message, "grouped_id", None),
                "has_media": message.media is not None,
            },
        )

    # ---------- Публичный интерфейс ----------
    async def fetch_profile(self, query: str) -> ProfileData:
        from telethon.tl.functions.channels import GetFullChannelRequest

        username, _ = self._parse_query(query)
        client = self._make_client()
        await client.connect()
        try:
            if not await client.is_user_authorized():
                raise RuntimeError(
                    "Telegram session недействительна (переавторизуй тех-аккаунт)."
                )
            entity = await client.get_entity(username)
            full = await client(GetFullChannelRequest(channel=entity))

            followers = getattr(full.full_chat, "participants_count", None)
            about = getattr(full.full_chat, "about", None)

            return ProfileData(
                external_id=str(getattr(entity, "id", "") or username),
                username=getattr(entity, "username", None) or username,
                display_name=getattr(entity, "title", None),
                url=TME_CHANNEL_URL.format(username=username),
                platform=self.platform,
                followers_count=followers,
                bio=about,
                raw={"source": "telethon_get_full_channel"},
            )
        finally:
            await client.disconnect()

    async def fetch_items(self, query: str, *, limit: int = 20) -> List[ItemData]:
        username, _ = self._parse_query(query)
        client = self._make_client()
        await client.connect()
        try:
            if not await client.is_user_authorized():
                raise RuntimeError(
                    "Telegram session недействительна (переавторизуй тех-аккаунт)."
                )
            entity = await client.get_entity(username)
            display_name = getattr(entity, "title", None)

            items: List[ItemData] = []
            async for message in client.iter_messages(entity, limit=limit):
                # пропускаем служебные/пустые сообщения без текста и медиа
                if not (message.message or message.media):
                    continue
                items.append(
                    self._message_to_item(message, username, display_name)
                )
            return items
        finally:
            await client.disconnect()

    async def fetch_post(self, query: str, message_id: Optional[int] = None) -> ItemData:
        """Один конкретный пост. message_id можно передать явно
        или зашить в query как t.me/username/123."""
        username, parsed_msg_id = self._parse_query(query)
        mid = message_id if message_id is not None else parsed_msg_id
        if mid is None:
            raise ValueError(
                "Не указан message_id (ни в query t.me/user/123, ни аргументом)."
            )

        client = self._make_client()
        await client.connect()
        try:
            if not await client.is_user_authorized():
                raise RuntimeError(
                    "Telegram session недействительна (переавторизуй тех-аккаунт)."
                )
            entity = await client.get_entity(username)
            display_name = getattr(entity, "title", None)

            message = await client.get_messages(entity, ids=mid)
            if message is None:
                raise ValueError(f"Пост не найден: {username}/{mid}")

            return self._message_to_item(message, username, display_name)
        finally:
            await client.disconnect()

    async def fetch_metrics(self, external_id: str) -> MetricsData:
        """external_id формата 'username:message_id'."""
        if ":" not in external_id:
            raise ValueError(
                f"external_id должен быть 'username:message_id', получено: {external_id!r}"
            )
        username, msg_id_raw = external_id.split(":", 1)
        try:
            msg_id = int(msg_id_raw)
        except ValueError:
            raise ValueError(f"message_id должен быть числом: {msg_id_raw!r}")

        client = self._make_client()
        await client.connect()
        try:
            if not await client.is_user_authorized():
                raise RuntimeError(
                    "Telegram session недействительна (переавторизуй тех-аккаунт)."
                )
            entity = await client.get_entity(username)
            message = await client.get_messages(entity, ids=msg_id)
            if message is None:
                raise ValueError(f"Пост не найден: {external_id}")

            views = getattr(message, "views", None)
            forwards = getattr(message, "forwards", None)
            likes = self._sum_reactions(message)
            comments = None
            replies = getattr(message, "replies", None)
            if replies is not None:
                comments = getattr(replies, "replies", None)

            return MetricsData(
                views=views,
                likes=likes,
                comments=comments,
                shares=forwards,
                raw={"views": views, "forwards": forwards, "reactions_total": likes},
            )
        finally:
            await client.disconnect()

    async def healthcheck(self) -> bool:
        """Проверка: заданы ключи + сессия расшифровывается + авторизована."""
        try:
            client = self._make_client()
        except Exception:
            return False
        try:
            await client.connect()
            ok = await client.is_user_authorized()
            return bool(ok)
        except Exception:
            return False
        finally:
            try:
                await client.disconnect()
            except Exception:
                pass
