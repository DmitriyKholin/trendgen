"""Логика умного планировщика источников (Шаг 3.1).

Диспетчер (dispatch_source_schedules_task) раз в минуту:
  • читает SourceSchedule c is_enabled=True и next_run_at <= now (или NULL);
  • сортирует по priority (меньше = раньше);
  • для каждого ставит в очередь check_source_task с jitter;
  • сразу двигает next_run_at, чтобы не поставить задачу дважды (checkpoint).

check_source (внутри задачи) вызывает sync_source(), при ошибке инкрементит
error_count; при достижении max_errors — авто-пауза источника.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.source import Source, SourceSchedule
from app.services.source_sync import sync_source


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _compute_next_run(schedule: SourceSchedule, *, from_time: datetime | None = None) -> datetime:
    """Следующий запуск = base + interval_minutes.
    cron игнорируем в простом варианте (задел на будущее)."""
    base = from_time or _now()
    interval = max(int(schedule.interval_minutes or 1440), 1)
    return base + timedelta(minutes=interval)


async def collect_due_schedules(db: AsyncSession) -> list[SourceSchedule]:
    """Все активные расписания, которым пора запуститься."""
    now = _now()
    q = (
        select(SourceSchedule)
        .where(
            SourceSchedule.is_enabled.is_(True),
            (SourceSchedule.next_run_at.is_(None)) | (SourceSchedule.next_run_at <= now),
        )
        .order_by(
            SourceSchedule.priority.asc(),
            SourceSchedule.next_run_at.asc().nulls_first(),
        )
    )
    res = await db.execute(q)
    return list(res.scalars().all())


async def mark_scheduled(db: AsyncSession, schedule: SourceSchedule) -> None:
    """Checkpoint: сдвигаем next_run_at СРАЗУ при постановке в очередь,
    чтобы диспетчер не продублировал задачу на следующей минуте."""
    schedule.last_run_at = _now()
    schedule.next_run_at = _compute_next_run(schedule)
    db.add(schedule)
    await db.commit()


async def register_source_error(db: AsyncSession, source_id: int, error: str) -> None:
    """Инкремент error_count у расписаний источника + авто-пауза при лимите."""
    res = await db.execute(
        select(SourceSchedule).where(SourceSchedule.source_id == source_id)
    )
    schedules = list(res.scalars().all())

    paused = False
    for sch in schedules:
        sch.error_count = (sch.error_count or 0) + 1
        if sch.error_count >= (sch.max_errors or 5):
            sch.is_enabled = False
            paused = True
        db.add(sch)

    # если превышен лимит — паузим сам источник
    if paused:
        src_res = await db.execute(select(Source).where(Source.id == source_id))
        source = src_res.scalar_one_or_none()
        if source:
            source.status = "error"
            source.is_active = False
            source.last_error = f"Авто-пауза: превышен лимит ошибок. {error[:300]}"
            db.add(source)

    await db.commit()


async def register_source_success(db: AsyncSession, source_id: int) -> None:
    """Сброс error_count у расписаний источника после успешного синка."""
    res = await db.execute(
        select(SourceSchedule).where(SourceSchedule.source_id == source_id)
    )
    for sch in res.scalars().all():
        if sch.error_count:
            sch.error_count = 0
            db.add(sch)
    await db.commit()


def compute_jitter_delay(schedule: SourceSchedule) -> float:
    """Случайная задержка (сек) в пределах jitter_seconds."""
    j = max(int(schedule.jitter_seconds or 0), 0)
    return random.uniform(0, j) if j else 0.0
