"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { Eye, Heart, MessageCircle, FileText, Sparkles, Clapperboard, Info, ExternalLink, TrendingUp } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api";

export type TrendListItem = {
  id: number;
  workspace_id: number;
  platform: string;
  source_type?: string;
  auto_selected?: boolean;
  auto_pipeline_status?: string | null;
  url: string;
  author_username?: string | null;
  views: number;
  likes: number;
  comments: number;
  published_at?: string | null;
  created_at: string;
  trend_score: number;
  status: string;
  hook?: string | null;
  topic?: string | null;
  has_transcript: boolean;
  has_analysis: boolean;
  has_scripts: boolean;
  creator_avg_views?: number | null;
  views_vs_creator_baseline?: number | null;
  trend_score_breakdown?: {
    velocity?: number;
    engagement?: number;
    creator_outlier?: number;
    brand_relevance?: number;
    creator_multiplier?: number | null;
    weights?: Record<string, number>;
  } | null;
};

export const STATUSES = [
  "new",
  "media_uploaded",
  "transcribed",
  "analyzed",
  "scripts_generated",
  "selected",
  "rejected",
  "in_production",
  "published",
] as const;

export const STATUS_LABELS: Record<string, string> = {
  new: "Новый",
  media_uploaded: "Медиа загружено",
  transcribed: "Транскрибирован",
  analyzed: "Проанализирован",
  scripts_generated: "Сценарии готовы",
  selected: "Взят в работу",
  rejected: "Отклонен",
  in_production: "В производстве",
  published: "Опубликован",
};

export const PLATFORMS = ["instagram", "youtube", "tiktok", "telegram"] as const;

export function statusTone(status: string): string {
  const map: Record<string, string> = {
    new: "bg-slate-500/15 text-slate-600 border-slate-500/30 dark:text-slate-300",
    media_uploaded: "bg-sky-500/15 text-sky-700 border-sky-500/30 dark:text-sky-300",
    transcribed: "bg-indigo-500/15 text-indigo-700 border-indigo-500/30 dark:text-indigo-300",
    analyzed: "bg-violet-500/15 text-violet-700 border-violet-500/30 dark:text-violet-300",
    scripts_generated: "bg-fuchsia-500/15 text-fuchsia-700 border-fuchsia-500/30 dark:text-fuchsia-300",
    selected: "bg-emerald-500/15 text-emerald-700 border-emerald-500/30 dark:text-emerald-300",
    rejected: "bg-rose-500/15 text-rose-700 border-rose-500/30 dark:text-rose-300",
    in_production: "bg-amber-500/15 text-amber-800 border-amber-500/30 dark:text-amber-200",
    published: "bg-green-500/15 text-green-700 border-green-500/30 dark:text-green-300",
  };
  return map[status] || "bg-muted text-muted-foreground border-border";
}

// Цвет бейджа "аномальности относительно автора" по силе множителя.
export function viralTone(mult: number): string {
  if (mult >= 3) return "bg-rose-500/15 text-rose-700 border-rose-500/30 dark:text-rose-300";
  if (mult >= 1.5) return "bg-amber-500/15 text-amber-800 border-amber-500/30 dark:text-amber-200";
  return "bg-muted text-muted-foreground border-border";
}

export function formatNum(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n ?? 0);
}

export function formatDate(value?: string | null): string {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleDateString("ru-RU");
  } catch {
    return "—";
  }
}

function ScoreRow({
  label,
  value,
  weight,
}: {
  label: string;
  value?: number;
  weight: number;
}) {
  const v = typeof value === "number" ? value : 0;
  // вклад компонента в итоговый балл (value * weight)
  const contribution = v * weight;
  const pct = Math.max(0, Math.min(100, v));
  return (
    <div className="space-y-0.5">
      <div className="flex items-center justify-between text-[11px]">
        <span className="text-muted-foreground">{label}</span>
        <span className="font-medium text-foreground">
          +{contribution.toFixed(1)}
        </span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
        <div
          className="h-full rounded-full bg-primary/70"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

// Авто-ролик = НЕ добавлен вручную (пришёл из источника → "AI выбрал").
export function isAutoTrend(t?: { auto_selected?: boolean; source_type?: string }): boolean {
  if (!t) return false;
  // Вариант Б: бейдж по флагу auto_selected (fallback на source_type для старых данных)
  if (typeof t.auto_selected === "boolean") return t.auto_selected;
  return !!t.source_type && t.source_type !== "manual";
}

export function TrendCard({ t }: { t: TrendListItem }) {
  const router = useRouter();
  const queryClient = useQueryClient();

  const statusMutation = useMutation({
    mutationFn: async ({ id, status }: { id: number; status: string }) => {
      const res = await apiClient.patch(`/trends/${id}/status`, { status });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["trends"] });
    },
  });

  const mult = t.views_vs_creator_baseline;
  const showMult = typeof mult === "number" && mult > 0;

  return (
    <article className="group h-full rounded-xl border bg-card p-4 shadow-sm hover:border-primary/40 hover:shadow-md transition-all flex flex-col gap-3">
      {/* top */}
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="capitalize text-xs font-semibold px-2 py-0.5 rounded-full bg-primary/10 text-primary">
              {t.platform}
            </span>
            <span className={`text-[11px] font-medium px-2 py-0.5 rounded-full border ${statusTone(t.status)}`}>
              {STATUS_LABELS[t.status] || t.status}
            </span>
            {isAutoTrend(t) && (
              <span
                className="text-[11px] font-semibold px-2 py-0.5 rounded-full border bg-primary/10 text-primary border-primary/30"
                title="Ролик автоматически подобран системой из отслеживаемого источника"
              >
                🤖 AI
              </span>
            )}
          </div>
          <h3 className="font-semibold truncate">
            {t.author_username ? `@${t.author_username.replace(/^@/, "")}` : "Без автора"}
          </h3>
        </div>
        <div className="text-right shrink-0 relative group/score">
          <div className="text-2xl font-black text-primary leading-none flex items-center justify-end gap-1">
            {Number(t.trend_score || 0).toFixed(1)}
          </div>
          <div className="text-[10px] uppercase tracking-wider text-muted-foreground mt-0.5 flex items-center justify-end gap-1 cursor-help">
            score <Info className="w-3 h-3" />
          </div>

          {/* Тултип с разбивкой скора (Шаг 3.3) */}
          <div className="pointer-events-none absolute right-0 top-full z-20 mt-2 w-60 origin-top-right scale-95 opacity-0 transition-all duration-150 group-hover/score:scale-100 group-hover/score:opacity-100">
            <div className="rounded-xl border bg-popover p-3 text-left shadow-xl">
              <div className="mb-2 text-xs font-semibold text-foreground">
                Из чего складывается score
              </div>
              {t.trend_score_breakdown ? (
                <div className="space-y-1.5">
                  <ScoreRow label="Скорость (velocity)" value={t.trend_score_breakdown.velocity} weight={0.3} />
                  <ScoreRow label="Вовлечённость" value={t.trend_score_breakdown.engagement} weight={0.25} />
                  <ScoreRow label="Аномалия автора" value={t.trend_score_breakdown.creator_outlier} weight={0.25} />
                  <ScoreRow label="Релевантность бренду" value={t.trend_score_breakdown.brand_relevance} weight={0.2} />
                  {typeof t.trend_score_breakdown.creator_multiplier === "number" && (
                    <div className="mt-1.5 border-t pt-1.5 text-[11px] text-muted-foreground">
                      Множитель к автору: ×{t.trend_score_breakdown.creator_multiplier!.toFixed(1)}
                    </div>
                  )}
                </div>
              ) : (
                <p className="text-[11px] leading-relaxed text-muted-foreground">
                  Разбивка появится после следующей синхронизации источника.
                  Оценка вирусности ролика от 0 до 100 — чем выше, тем сильнее тренд.
                </p>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* metrics */}
      <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
        {t.views > 0 && (
          <span className="inline-flex items-center gap-1">
            <Eye className="h-3.5 w-3.5" /> {formatNum(t.views)}
          </span>
        )}
        {showMult && (
          <span
            className={`inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-md border ${viralTone(mult!)} cursor-help`}
            title={
              t.creator_avg_views
                ? `Ролик набрал в ${mult!.toFixed(1)}× больше просмотров, чем в среднем у автора (~${formatNum(Math.round(t.creator_avg_views))}). Аномалия относительно автора важнее абсолютных цифр.`
                : `Ролик набрал в ${mult!.toFixed(1)}× больше среднего у автора.`
            }
          >
            <TrendingUp className="h-3 w-3" /> ×{mult!.toFixed(1)}
          </span>
        )}
        {t.likes > 0 && (
          <span className="inline-flex items-center gap-1">
            <Heart className="h-3.5 w-3.5" /> {formatNum(t.likes)}
          </span>
        )}
        {t.comments > 0 && (
          <span className="inline-flex items-center gap-1">
            <MessageCircle className="h-3.5 w-3.5" /> {formatNum(t.comments)}
          </span>
        )}
        <span className="ml-auto">{formatDate(t.published_at || t.created_at)}</span>
      </div>

      {/* topic / hook */}
      {(t.topic || t.hook) && (
        <div className="rounded-lg bg-muted/40 border px-3 py-2 space-y-1">
          {t.topic && (
            <div className="text-xs">
              <span className="text-muted-foreground">Тема: </span>
              <span className="font-medium">{t.topic}</span>
            </div>
          )}
          {t.hook && (
            <p className="text-xs text-muted-foreground line-clamp-2">
              <span className="text-foreground/80 font-medium">Hook: </span>
              {t.hook}
            </p>
          )}
        </div>
      )}

      {/* flags */}
      <div className="flex flex-wrap gap-1.5">
        <span
          className={`inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-md border ${
            t.has_transcript
              ? "bg-emerald-500/10 text-emerald-700 border-emerald-500/20 dark:text-emerald-300"
              : "bg-muted text-muted-foreground"
          }`}
        >
          <FileText className="h-3 w-3" />
          текст
        </span>
        <span
          className={`inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-md border ${
            t.has_analysis
              ? "bg-violet-500/10 text-violet-700 border-violet-500/20 dark:text-violet-300"
              : "bg-muted text-muted-foreground"
          }`}
        >
          <Sparkles className="h-3 w-3" />
          разбор
        </span>
        <span
          className={`inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-md border ${
            t.has_scripts
              ? "bg-fuchsia-500/10 text-fuchsia-700 border-fuchsia-500/20 dark:text-fuchsia-300"
              : "bg-muted text-muted-foreground"
          }`}
        >
          <Clapperboard className="h-3 w-3" />
          сценарий
        </span>
      </div>

      {/* link */}
      <a
        href={t.url}
        target="_blank"
        rel="noreferrer"
        className="text-xs text-blue-500 hover:underline inline-flex items-center gap-1 truncate"
        onClick={(e) => e.stopPropagation()}
      >
        Смотреть оригинал <ExternalLink className="h-3 w-3 shrink-0" />
      </a>

      {/* actions */}
      <div className="mt-auto pt-1 flex flex-wrap gap-2">
        <Button type="button" size="sm" className="flex-1" onClick={() => router.push(`/trends/${t.id}`)}>
          Открыть идеи
        </Button>
        <select
          className="h-8 rounded-lg border border-input bg-transparent px-2 text-xs max-w-[140px]"
          value={t.status}
          disabled={statusMutation.isPending}
          onChange={(e) => {
            const next = e.target.value;
            if (next !== t.status) {
              statusMutation.mutate({ id: t.id, status: next });
            }
          }}
          title="Изменить статус"
        >
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {STATUS_LABELS[s] || s}
            </option>
          ))}
        </select>
      </div>
    </article>
  );
}
