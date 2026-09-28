"""Тонкий сервис-слой для Telegram: привязка session, парсинг, пост-в-сценарий."""
from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.token_crypto import encrypt_token
from app.services.providers.base import ProfileData, ItemData
from app.services.providers.factory import get_provider_for_source
from app.models.trend_item import TrendItem
from app.models.transcript import Transcript


async def link_session(
    db: AsyncSession,
    source,
    session_string: str,
) -> None:
    """Шифрует session и кладёт в source.config['session_encrypted'].

    Важно: update_source перетирает config целиком, поэтому мержим вручную
    и пересоздаём dict (чтобы SQLAlchemy заметил мутацию JSONB).
    """
    encrypted = encrypt_token(session_string)

    new_config = dict(source.config or {})   # копия текущего config
    new_config["session_encrypted"] = encrypted
    source.config = new_config               # присваиваем заново → ORM видит изменение

    db.add(source)
    await db.commit()
    await db.refresh(source)


async def fetch_profile_and_items(
    source,
    query: str,
    limit: int = 20,
) -> tuple[ProfileData, List[ItemData]]:
    """Реальный парсинг канала через провайдер (session берётся из source.config/.env)."""
    provider = get_provider_for_source(source)
    profile = await provider.fetch_profile(query)
    items = await provider.fetch_items(query, limit=limit)
    return profile, items


async def post_to_script(source, url: str) -> ItemData:
    """Достаёт один конкретный пост по ссылке t.me/<channel>/<id>."""
    provider = get_provider_for_source(source)
    return await provider.fetch_post(url)


async def import_post_as_trend(
    db: AsyncSession,
    source,
    url: str,
) -> tuple[TrendItem, bool]:
    """
    Импорт одного Telegram-поста как TrendItem + Transcript.

    Текст поста кладётся в Transcript (status=completed, media_asset_id=None),
    чтобы экран сценариев работал ТОЧНО ТАК ЖЕ, как для видео.

    Защита от дублей: TrendItem.url unique — если пост уже импортирован,
    возвращаем существующий TrendItem (не падаем).
    """
    # 1) достаём пост через провайдер (session из .env)
    provider = get_provider_for_source(source)
    item: ItemData = await provider.fetch_post(url)

    # 2) дубль? — вернём существующий
    existing_res = await db.execute(
        select(TrendItem).where(TrendItem.url == item.url)
    )
    existing = existing_res.scalar_one_or_none()
    if existing:
        return existing, True

    # 3) метрики (ItemData.metrics может быть None)
    metrics = item.metrics
    views = getattr(metrics, "views", None) or 0
    likes = getattr(metrics, "likes", None) or 0
    comments = getattr(metrics, "comments", None) or 0
    shares = getattr(metrics, "shares", None) or 0

    # 4) создаём TrendItem
    trend = TrendItem(
        workspace_id=source.workspace_id,
        platform="telegram",
        source_type="telegram_channel",
        url=item.url,
        author_username=item.author_username or "Unknown",
        caption=item.caption or item.description or "",
        published_at=item.published_at,
        views=views,
        likes=likes,
        comments=comments,
        shares=shares,
        source_id=source.id,
        thumbnail_url=item.thumbnail_url,
        status="new",
    )
    db.add(trend)
    await db.flush()  # получаем trend.id, ещё в той же транзакции

    # 5) текст поста → Transcript (без медиа)
    post_text = (item.caption or item.description or "").strip()
    if post_text:
        transcript = Transcript(
            trend_item_id=trend.id,
            media_asset_id=None,          # ← ключевой момент: текстовый транскрипт без медиа
            language=None,
            text=post_text,
            segments=None,
            duration_seconds=None,
            status="completed",
        )
        db.add(transcript)

    await db.commit()
    await db.refresh(trend)
    return trend, False
