"use client";

import { Info } from "lucide-react";
import type { HashtagLimitInfo } from "@/lib/api/instagram-hashtags";

function humanizeReset(resetAt?: number | null): string | null {
  if (!resetAt) return null;
  const diffMs = resetAt * 1000 - Date.now();
  if (diffMs <= 0) return "скоро";
  const days = Math.floor(diffMs / (24 * 3600 * 1000));
  const hours = Math.floor((diffMs % (24 * 3600 * 1000)) / (3600 * 1000));
  if (days >= 1) return `через ${days} дн.`;
  if (hours >= 1) return `через ${hours} ч.`;
  return "менее часа";
}

export function HashtagLimitBar({
  info,
  loading,
}: {
  info?: HashtagLimitInfo | null;
  loading?: boolean;
}) {
  const limit = info?.limit ?? 30;
  const used = info?.used ?? 0;
  const remaining = info?.remaining ?? limit;
  const windowDays = info?.window_days ?? 7;
  const pct = Math.min(100, Math.round((used / Math.max(1, limit)) * 100));

  // цветовая градация: зелёный -> жёлтый -> красный
  let barColor = "bg-emerald-500";
  let ringTone =
    "border-emerald-200 bg-emerald-50 dark:bg-emerald-950/20 dark:border-emerald-900/40";
  if (pct >= 90) {
    barColor = "bg-red-500";
    ringTone =
      "border-red-200 bg-red-50 dark:bg-red-950/20 dark:border-red-900/40";
  } else if (pct >= 60) {
    barColor = "bg-amber-500";
    ringTone =
      "border-amber-200 bg-amber-50 dark:bg-amber-950/20 dark:border-amber-900/40";
  }

  const resetText = humanizeReset(info?.reset_at);

  return (
    <div className={`rounded-xl border p-4 shadow-sm ${ringTone}`}>
      <div className="flex items-center justify-between gap-3 mb-2">
        <div className="flex items-center gap-2 text-sm font-medium">
          Лимит хэштегов Instagram
          <span
            className="inline-flex"
            title={`Meta разрешает не более ${limit} уникальных хэштегов за ${windowDays} дней. Повтор уже искомого тега лимит не тратит.`}
          >
            <Info className="h-3.5 w-3.5 text-muted-foreground" />
          </span>
        </div>
        <div className="text-sm font-semibold tabular-nums">
          {loading ? "…" : `${used} / ${limit}`}
        </div>
      </div>

      <div className="h-2.5 w-full rounded-full bg-black/10 dark:bg-white/10 overflow-hidden">
        <div
          className={`h-full ${barColor} transition-all duration-500`}
          style={{ width: `${loading ? 0 : pct}%` }}
        />
      </div>

      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>
          Осталось <b className="text-foreground">{remaining}</b> уникальных за{" "}
          {windowDays} дней
        </span>
        {resetText && used >= limit && (
          <span>Слот освободится {resetText}</span>
        )}
      </div>
    </div>
  );
}
