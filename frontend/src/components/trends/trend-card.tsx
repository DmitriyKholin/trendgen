"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { Eye, Heart, MessageCircle, FileText, Sparkles, Clapperboard, Info, ExternalLink } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api";

export type TrendListItem = {
  id: number;
  workspace_id: number;
  platform: string;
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
          </div>
          <h3 className="font-semibold truncate">
            {t.author_username ? `@${t.author_username.replace(/^@/, "")}` : "Без автора"}
          </h3>
        </div>
        <div className="text-right shrink-0 group relative">
          <div className="text-2xl font-black text-primary leading-none flex items-center justify-end gap-1">
            {Number(t.trend_score || 0).toFixed(1)}
          </div>
          <div
            className="text-[10px] uppercase tracking-wider text-muted-foreground mt-0.5 flex items-center justify-end gap-1 cursor-help"
            title="Оценка вирусности ролика от 0 до 100. Чем выше — тем сильнее тренд."
          >
            score <Info className="w-3 h-3" />
          </div>
        </div>
      </div>

      {/* metrics */}
      <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
        {t.views > 0 && (
          <span className="inline-flex items-center gap-1">
            <Eye className="h-3.5 w-3.5" /> {formatNum(t.views)}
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