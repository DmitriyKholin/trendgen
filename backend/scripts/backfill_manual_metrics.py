"""
Backfill метрик для ручных (manual) TrendItem через RapidAPI.

БЕЗОПАСНОСТЬ:
  По умолчанию режим DRY-RUN — ничего не пишет в БД, только печатает отчёт.
  Реальная запись — только с флагом --apply.

Запуск:
  # Посмотреть, что будет сделано (ничего не меняет):
  python -m scripts.backfill_manual_metrics

  # Только одна платформа:
  python -m scripts.backfill_manual_metrics --platform instagram

  # Применить изменения:
  python -m scripts.backfill_manual_metrics --platform instagram --apply

  # Ограничить количество (для теста на 2 записях):
  python -m scripts.backfill_manual_metrics --platform instagram --limit 2
"""
from __future__ import annotations

import argparse
import asyncio
import json

from sqlalchemy import select

from app.db.database import async_session_maker
from app.models.trend_item import TrendItem
from app.services.analysis.enrich import enrich_trend_item


async def run(platform: str | None, limit: int | None, apply: bool):
    async with async_session_maker() as db:
        q = select(TrendItem).where(TrendItem.source_type == "manual")
        if platform:
            q = q.where(TrendItem.platform == platform)
        q = q.order_by(TrendItem.id)
        if limit:
            q = q.limit(limit)

        items = (await db.execute(q)).scalars().all()
        print(f"Найдено manual-записей: {len(items)} "
              f"(platform={platform or 'ALL'}, apply={apply})\n")

        ok = 0
        fail = 0
        for it in items:
            report = await enrich_trend_item(db, it, commit=False)
            tag = "OK " if report["ok"] else "ERR"
            if report["ok"]:
                ok += 1
                b, a = report["before"], report["after"]
                print(f"[{tag}] id={it.id} {it.platform} {it.url}")
                print(f"      likes: {b['likes']} -> {a['likes']} | "
                      f"comments: {b['comments']} -> {a['comments']} | "
                      f"views: {b['views']} -> {a['views']} | "
                      f"score: {b['trend_score']} -> {a['trend_score']} | "
                      f"author: {b['author']} -> {a['author']}")
            else:
                fail += 1
                print(f"[{tag}] id={it.id} {it.platform} {it.url}")
                print(f"      error: {report['error']}")

        print(f"\nИтог: ok={ok}, fail={fail}, всего={len(items)}")

        if apply and ok:
            await db.commit()
            print(">>> Изменения ЗАПИСАНЫ в БД (--apply).")
        else:
            await db.rollback()
            print(">>> DRY-RUN: ничего не записано. Для записи добавь --apply.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--platform", default=None, help="instagram / youtube / tiktok")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--apply", action="store_true", help="реально записать в БД")
    args = p.parse_args()
    asyncio.run(run(args.platform, args.limit, args.apply))


if __name__ == "__main__":
    main()
