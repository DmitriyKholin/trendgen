"""CRUD для TelegramTarget (Ф10.1 — автопостинг Bot API)."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.telegram_target import TelegramTarget
from app.core.token_crypto import encrypt_token, decrypt_token


async def create_target(
    db: AsyncSession,
    *,
    workspace_id: int,
    title: str,
    bot_token: str,             # plain — шифруем внутри
    channel_ref: str,
    bot_username: Optional[str] = None,
    channel_title: Optional[str] = None,
    created_by_user_id: Optional[int] = None,
) -> TelegramTarget:
    tgt = TelegramTarget(
        workspace_id=workspace_id,
        title=title,
        bot_token_encrypted=encrypt_token(bot_token),
        channel_ref=channel_ref,
        bot_username=bot_username,
        channel_title=channel_title,
        created_by_user_id=created_by_user_id,
        is_active=True,
    )
    db.add(tgt)
    await db.commit()
    await db.refresh(tgt)
    return tgt


async def get_target(
    db: AsyncSession, target_id: int, workspace_id: int
) -> Optional[TelegramTarget]:
    res = await db.execute(
        select(TelegramTarget).where(
            TelegramTarget.id == target_id,
            TelegramTarget.workspace_id == workspace_id,
        )
    )
    return res.scalar_one_or_none()


async def list_targets(
    db: AsyncSession, workspace_id: int, *, only_active: bool = False
) -> list[TelegramTarget]:
    q = select(TelegramTarget).where(
        TelegramTarget.workspace_id == workspace_id
    )
    if only_active:
        q = q.where(TelegramTarget.is_active.is_(True))
    q = q.order_by(TelegramTarget.created_at.desc())
    res = await db.execute(q)
    return list(res.scalars().all())


async def delete_target(
    db: AsyncSession, target_id: int, workspace_id: int
) -> bool:
    tgt = await get_target(db, target_id, workspace_id)
    if not tgt:
        return False
    await db.delete(tgt)
    await db.commit()
    return True


def decrypt_bot_token(target: TelegramTarget) -> str:
    """Расшифровать токен для использования в TelegramPublisher."""
    return decrypt_token(target.bot_token_encrypted)


def to_publisher_account(target: TelegramTarget):
    """Превращает ORM-таргет в лёгкий account-объект для TelegramPublisher
    (publisher ждёт .bot_token + .channel_ref)."""
    class _Acc:
        bot_token = decrypt_token(target.bot_token_encrypted)
        channel_ref = target.channel_ref
    return _Acc()


# ---------- ДОПОЛНЕНО: update + validation (Ф10.1 роутер) ----------
async def update_target(
    db: AsyncSession,
    target_id: int,
    workspace_id: int,
    *,
    title: Optional[str] = None,
    channel_ref: Optional[str] = None,
    bot_token: Optional[str] = None,      # plain — шифруем внутри при ротации
    is_active: Optional[bool] = None,
    bot_username: Optional[str] = None,
    channel_title: Optional[str] = None,
) -> Optional[TelegramTarget]:
    """Частичное обновление таргета. Возвращает None если не найден."""
    tgt = await get_target(db, target_id, workspace_id)
    if not tgt:
        return None

    if title is not None:
        tgt.title = title
    if channel_ref is not None:
        tgt.channel_ref = channel_ref
    if bot_token is not None:
        tgt.bot_token_encrypted = encrypt_token(bot_token)
    if is_active is not None:
        tgt.is_active = is_active
    if bot_username is not None:
        tgt.bot_username = bot_username
    if channel_title is not None:
        tgt.channel_title = channel_title

    await db.commit()
    await db.refresh(tgt)
    return tgt


async def validate_credentials(bot_token: str, channel_ref: str) -> dict:
    """
    Лёгкая проверка кредов ДО сохранения: getMe + getChat.
    Возвращает dict: {ok, bot_username, channel_title, error}.
    НЕ пишет в БД. Использует прямые вызовы Bot API (httpx).
    """
    import httpx

    api = "https://api.telegram.org/bot{token}/{method}"
    timeout = httpx.Timeout(20.0, connect=10.0)
    result = {"ok": False, "bot_username": None,
              "channel_title": None, "error": None}

    if not bot_token or not channel_ref:
        result["error"] = "Не заданы bot_token или channel_ref"
        return result

    try:
        async with httpx.AsyncClient(timeout=timeout) as cli:
            # 1) getMe — валиден ли токен
            me = await cli.get(api.format(token=bot_token, method="getMe"))
            me_json = me.json()
            if not (me.status_code == 200 and me_json.get("ok")):
                desc = me_json.get("description", "невалидный токен")
                result["error"] = f"Токен бота невалиден: {desc}"
                return result
            result["bot_username"] = me_json.get("result", {}).get("username")

            # 2) getChat — есть ли доступ к каналу
            chat = await cli.get(
                api.format(token=bot_token, method="getChat"),
                params={"chat_id": channel_ref},
            )
            chat_json = chat.json()
            if not (chat.status_code == 200 and chat_json.get("ok")):
                code = chat_json.get("error_code")
                desc = chat_json.get("description", "нет доступа к каналу")
                hint = ""
                if code == 403:
                    hint = " (добавьте бота администратором канала)"
                elif code == 400 and "chat not found" in desc.lower():
                    hint = " (проверьте @username / -100…id канала)"
                result["error"] = f"Канал недоступен: {desc}{hint}"
                return result
            result["channel_title"] = chat_json.get("result", {}).get("title")

        result["ok"] = True
        return result
    except httpx.TimeoutException:
        result["error"] = "Таймаут при обращении к Telegram API"
        return result
    except Exception as e:
        result["error"] = f"Ошибка проверки: {e}"
        return result
