"""
Ф0.2–0.4: Резолвер таргетов публикации — единая точка «куда постим».

Знает про РАЗНЫЕ таблицы аккаунтов (telegram_targets / youtube_accounts /
instagram_accounts) и приводит их к единому виду. Воркер, диспетчер и API
зовут только отсюда — убираем Telegram-хардкод.

Публичное API:
  - resolve_publish_account(...)  -> ResolvedTarget   (0.2, ядро)
  - validate_target(...)          -> None (кидает TargetError) (0.3)
  - list_all_targets(...)         -> list[TargetDTO]   (0.4, для фронта)
  - TargetError                    (понятная ошибка для UI/диспетчера)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import (
    crud_telegram_target,
    crud_instagram_account,
    crud_youtube_account,
)
from app.models.youtube_account import YouTubeAccount


# ---------------------------------------------------------------------------
# Ошибка резолва (понятная человеку — уходит в UI / диспетчер)
# ---------------------------------------------------------------------------
class TargetError(Exception):
    """Таргет не найден / отключён / принадлежит другому воркспейсу."""


# ---------------------------------------------------------------------------
# DTO: результат резолва для ПАБЛИШЕРА
# ---------------------------------------------------------------------------
@dataclass
class ResolvedTarget:
    """Готовый к публикации таргет.

    account_obj        — объект, который ждёт get_publisher(platform, account, db):
                         telegram → _Acc (.bot_token + .channel_ref);
                         youtube/instagram → ORM-аккаунт.
    platform           — "telegram" | "youtube" | "instagram".
    requires_public_url— нужен ли публичный HTTPS URL медиа (True для IG).
    is_active          — активен ли таргет.
    display_name       — человекочитаемое имя (для логов/UI).
    needs_db           — нужен ли паблишеру db (YT рефрешит токен, IG ходит в Graph).
    """
    account_obj: Any
    platform: str
    requires_public_url: bool
    is_active: bool
    display_name: str
    needs_db: bool


# ---------------------------------------------------------------------------
# DTO: элемент списка для ФРОНТА
# ---------------------------------------------------------------------------
@dataclass
class TargetDTO:
    platform: str          # "telegram" | "youtube" | "instagram"
    id: int                # id записи в своей таблице
    title: str             # основное имя канала/аккаунта
    subtitle: str | None   # доп. инфо (@username, ref, channel_id)
    is_active: bool
    requires_media: bool   # обязателен ли медиафайл для постинга

    def as_dict(self) -> dict:
        return {
            "platform": self.platform,
            "id": self.id,
            "title": self.title,
            "subtitle": self.subtitle,
            "is_active": self.is_active,
            "requires_media": self.requires_media,
        }


# метаданные платформ (единый источник правды по флагам)
_REQUIRES_MEDIA = {"telegram": False, "youtube": True, "instagram": True}
_REQUIRES_PUBLIC_URL = {"telegram": False, "youtube": False, "instagram": True}
_NEEDS_DB = {"telegram": False, "youtube": True, "instagram": True}


def requires_media(platform: str) -> bool:
    """Обязателен ли медиафайл для постинга в эту платформу.

    Единый источник правды для диспетчера/API (Фаза 4):
      telegram → False (можно текст), youtube/instagram → True.
    Неизвестная платформа → False (не блокируем, резолвер отсеет позже).
    """
    return _REQUIRES_MEDIA.get((platform or "").strip().lower(), False)


def _norm_platform(platform: str) -> str:
    return (platform or "").strip().lower()


def _parse_target_id(target_id: Any) -> int:
    try:
        return int(target_id)
    except (TypeError, ValueError):
        raise TargetError(
            f"Некорректный id таргета: {target_id!r} (ожидалось число)"
        )


# ---------------------------------------------------------------------------
# 0.2 — ЯДРО: резолв аккаунта для публикации
# ---------------------------------------------------------------------------
async def resolve_publish_account(
    db: AsyncSession,
    *,
    platform: str,
    target_id: Any,
    workspace_id: int,
) -> ResolvedTarget:
    """По (platform, target_id, workspace_id) вернуть готовый ResolvedTarget.

    Кидает TargetError с понятным сообщением, если таргет не найден,
    отключён или принадлежит другому воркспейсу.
    """
    p = _norm_platform(platform)
    tid = _parse_target_id(target_id)

    if p == "telegram":
        return await _resolve_telegram(db, tid, workspace_id)
    if p == "youtube":
        return await _resolve_youtube(db, tid, workspace_id)
    if p == "instagram":
        return await _resolve_instagram(db, tid, workspace_id)

    raise TargetError(f"Неизвестная платформа публикации: «{platform}»")


async def _resolve_telegram(
    db: AsyncSession, target_id: int, workspace_id: int
) -> ResolvedTarget:
    target = await crud_telegram_target.get_target(
        db, target_id, workspace_id=workspace_id
    )
    if not target:
        raise TargetError(
            f"Telegram-канал id={target_id} не найден в этом воркспейсе"
        )
    if not target.is_active:
        raise TargetError("Telegram-канал отключён (is_active=False)")

    account = crud_telegram_target.to_publisher_account(target)
    display = target.channel_title or target.title or target.channel_ref
    return ResolvedTarget(
        account_obj=account,
        platform="telegram",
        requires_public_url=_REQUIRES_PUBLIC_URL["telegram"],
        is_active=True,
        display_name=display,
        needs_db=_NEEDS_DB["telegram"],
    )


async def _resolve_youtube(
    db: AsyncSession, target_id: int, workspace_id: int
) -> ResolvedTarget:
    # Ф2.4: резолвим строго по workspace_id через CRUD-метод.
    account = await crud_youtube_account.get_account_by_workspace(
        db, target_id, workspace_id
    )
    if not account:
        raise TargetError(
            f"YouTube-канал id={target_id} не найден в этом воркспейсе "
            f"(проверьте, что аккаунт привязан к workspace)"
        )
    if not account.is_active:
        raise TargetError("YouTube-канал отключён (is_active=False)")

    display = account.channel_name or account.channel_id or f"YouTube #{account.id}"
    return ResolvedTarget(
        account_obj=account,
        platform="youtube",
        requires_public_url=_REQUIRES_PUBLIC_URL["youtube"],
        is_active=True,
        display_name=display,
        needs_db=_NEEDS_DB["youtube"],
    )


async def _resolve_instagram(
    db: AsyncSession, target_id: int, workspace_id: int
) -> ResolvedTarget:
    account = await crud_instagram_account.get_by_id(db, target_id)
    if not account:
        raise TargetError(f"Instagram-аккаунт id={target_id} не найден")
    if account.workspace_id != workspace_id:
        raise TargetError(
            f"Instagram-аккаунт id={target_id} принадлежит другому воркспейсу"
        )
    if not account.is_active:
        raise TargetError("Instagram-аккаунт отключён (is_active=False)")

    display = account.username or account.ig_user_id or f"Instagram #{account.id}"
    return ResolvedTarget(
        account_obj=account,
        platform="instagram",
        requires_public_url=_REQUIRES_PUBLIC_URL["instagram"],
        is_active=True,
        display_name=display,
        needs_db=_NEEDS_DB["instagram"],
    )


# ---------------------------------------------------------------------------
# 0.3 — Валидатор (для UI / диспетчера). Переиспользует резолвер.
# ---------------------------------------------------------------------------
async def validate_target(
    db: AsyncSession,
    platform: str,
    target_id: Any,
    workspace_id: int,
) -> None:
    """Проверить, что таргет годен к публикации. Кидает TargetError, если нет.

    Ничего не возвращает (побочка — только исключение). Удобно вызывать
    перед постановкой PublishJob в очередь.
    """
    await resolve_publish_account(
        db,
        platform=platform,
        target_id=target_id,
        workspace_id=workspace_id,
    )


# ---------------------------------------------------------------------------
# 0.4 — Единый список ВСЕХ таргетов воркспейса (для дропдауна на фронте)
# ---------------------------------------------------------------------------
async def list_all_targets(
    db: AsyncSession,
    workspace_id: int,
) -> List[TargetDTO]:
    """Собрать Telegram + YouTube + Instagram таргеты воркспейса в единый список.

    Включает и неактивные (is_active=False) — фронт сам решит, показывать ли
    их серыми/дизейбленными. Группировка по платформам — на стороне UI.
    """
    out: List[TargetDTO] = []

    # --- Telegram ---
    tg_targets = await crud_telegram_target.list_targets(
        db, workspace_id, only_active=False
    )
    for t in tg_targets:
        out.append(TargetDTO(
            platform="telegram",
            id=t.id,
            title=t.channel_title or t.title,
            subtitle=t.channel_ref,
            is_active=t.is_active,
            requires_media=_REQUIRES_MEDIA["telegram"],
        ))

    # --- YouTube (по workspace_id; записи без workspace_id не попадут — это ок) ---
    yt_res = await db.execute(
        select(YouTubeAccount)
        .where(YouTubeAccount.workspace_id == workspace_id)
        .order_by(YouTubeAccount.id.desc())
    )
    for y in yt_res.scalars().all():
        out.append(TargetDTO(
            platform="youtube",
            id=y.id,
            title=y.channel_name or (y.channel_id or f"YouTube #{y.id}"),
            subtitle=y.channel_id,
            is_active=y.is_active,
            requires_media=_REQUIRES_MEDIA["youtube"],
        ))

    # --- Instagram ---
    ig_accounts = await crud_instagram_account.list_by_workspace(
        db, workspace_id, active_only=False
    )
    for ig in ig_accounts:
        subtitle = f"@{ig.username}" if ig.username else ig.ig_user_id
        out.append(TargetDTO(
            platform="instagram",
            id=ig.id,
            title=ig.username or ig.ig_user_id or f"Instagram #{ig.id}",
            subtitle=subtitle,
            is_active=ig.is_active,
            requires_media=_REQUIRES_MEDIA["instagram"],
        ))

    return out
