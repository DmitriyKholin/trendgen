"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Loader2, Filter, RefreshCw } from "lucide-react";

import { apiClient } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { getWorkspaceId } from "@/lib/workspace";
import {
  TrendCard,
  TrendListItem,
  PLATFORMS,
  STATUSES,
  STATUS_LABELS,
} from "./trend-card";

type TrendListResponse = {
  items: TrendListItem[];
  total: number;
  limit: number;
  offset: number;
};

type FiltersState = {
  platform: string;
  topic: string;
  status: string;
  score_min: string;
  score_max: string;
  date_from: string;
  date_to: string;
  sort_by: string;
  sort_order: string;
  source_mode: string; // "" | "auto" | "manual"
};

const emptyFilters: FiltersState = {
  platform: "",
  topic: "",
  status: "",
  score_min: "",
  score_max: "",
  date_from: "",
  date_to: "",
  sort_by: "created_at",
  sort_order: "desc",
  source_mode: "",
};

// Тумблер источника ленты
const SOURCE_MODES = [
  { key: "", label: "Все" },
  { key: "auto", label: "🤖 AI выбрал" },
  { key: "manual", label: "Вручную" },
] as const;

export function TrendsRadar() {
  const [draft, setDraft] = useState<FiltersState>(emptyFilters);
  const [applied, setApplied] = useState<FiltersState>(emptyFilters);
  const [showFilters, setShowFilters] = useState(true);

  const queryParams = useMemo(() => {
    const p: Record<string, string | number | boolean> = {
      workspace_id: getWorkspaceId(),
      limit: 50,
      offset: 0,
      sort_by: applied.sort_by || "created_at",
      sort_order: applied.sort_order || "desc",
    };
    if (applied.platform) p.platform = applied.platform;
    if (applied.source_mode) p.source_mode = applied.source_mode;
    if (applied.topic.trim()) p.topic = applied.topic.trim();
    if (applied.status) p.status = applied.status;
    if (applied.score_min !== "") p.score_min = Number(applied.score_min);
    if (applied.score_max !== "") p.score_max = Number(applied.score_max);
    if (applied.date_from) p.date_from = new Date(applied.date_from).toISOString();
    if (applied.date_to) {
      const d = new Date(applied.date_to);
      d.setHours(23, 59, 59, 999);
      p.date_to = d.toISOString();
    }
    return p;
  }, [applied]);

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["trends", queryParams],
    queryFn: async () => {
      const res = await apiClient.get<TrendListResponse>("/trends", {
        params: queryParams,
      });
      return res.data;
    },
  });

  const applyFilters = () => setApplied({ ...draft });
  const resetFilters = () => {
    setDraft(emptyFilters);
    setApplied(emptyFilters);
  };

  // Тумблер применяется мгновенно (и в draft, и в applied)
  const setSourceMode = (mode: string) => {
    setDraft((d) => ({ ...d, source_mode: mode }));
    setApplied((a) => ({ ...a, source_mode: mode }));
  };

  const items = data?.items ?? [];
  const total = data?.total ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold">Архив трендов</h2>
          <p className="text-sm text-muted-foreground mt-0.5">
            {isLoading ? "Загрузка…" : `Найдено идей: ${total}`}
            {isFetching && !isLoading && (
              <span className="ml-2 inline-flex items-center gap-1 text-xs">
                <Loader2 className="h-3 w-3 animate-spin" /> обновление
              </span>
            )}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setShowFilters((v) => !v)}
          >
            <Filter className="h-4 w-4 mr-1.5" />
            {showFilters ? "Скрыть фильтры" : "Фильтры"}
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => refetch()}
            disabled={isFetching}
          >
            <RefreshCw
              className={`h-4 w-4 mr-1.5 ${isFetching ? "animate-spin" : ""}`}
            />
            Обновить
          </Button>
        </div>
      </div>

      {/* Тумблер источника: Все / 🤖 AI выбрал / Вручную (применяется сразу) */}
      <div className="inline-flex rounded-lg border bg-card p-1 shadow-sm">
        {SOURCE_MODES.map((opt) => {
          const active = applied.source_mode === opt.key;
          return (
            <button
              key={opt.key || "all"}
              type="button"
              onClick={() => setSourceMode(opt.key)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                active
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {opt.label}
            </button>
          );
        })}
      </div>

      {showFilters && (
        <div className="rounded-xl border bg-card p-4 shadow-sm space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <label className="text-xs space-y-1 block">
              <span className="text-muted-foreground">Платформа</span>
              <select
                value={draft.platform}
                onChange={(e) => setDraft({ ...draft, platform: e.target.value })}
                className="flex h-9 w-full rounded-lg border border-input bg-transparent px-3 py-1 text-sm"
              >
                <option value="">Все</option>
                {PLATFORMS.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs space-y-1 block">
              <span className="text-muted-foreground">Тема</span>
              <Input
                placeholder="Например: маркетинг"
                value={draft.topic}
                onChange={(e) => setDraft({ ...draft, topic: e.target.value })}
              />
            </label>

            <label className="text-xs space-y-1 block">
              <span className="text-muted-foreground">Статус</span>
              <select
                value={draft.status}
                onChange={(e) => setDraft({ ...draft, status: e.target.value })}
                className="flex h-9 w-full rounded-lg border border-input bg-transparent px-3 py-1 text-sm"
              >
                <option value="">Все</option>
                {STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {STATUS_LABELS[s] || s}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs space-y-1 block">
              <span className="text-muted-foreground">Сортировка</span>
              <div className="flex gap-2">
                <select
                  value={draft.sort_by}
                  onChange={(e) => setDraft({ ...draft, sort_by: e.target.value })}
                  className="flex h-9 w-full rounded-lg border border-input bg-transparent px-2 py-1 text-sm"
                >
                  <option value="created_at">Дата добавления</option>
                  <option value="published_at">Дата публикации</option>
                  <option value="trend_score">Trend Score</option>
                  <option value="views">Просмотры</option>
                  <option value="likes">Лайки</option>
                </select>
                <select
                  value={draft.sort_order}
                  onChange={(e) =>
                    setDraft({ ...draft, sort_order: e.target.value })
                  }
                  className="flex h-9 w-16 rounded-lg border border-input bg-transparent px-2 py-1 text-sm"
                >
                  <option value="desc">↓</option>
                  <option value="asc">↑</option>
                </select>
              </div>
            </label>
          </div>

          <div className="flex flex-wrap gap-2 pt-1">
            <Button type="button" size="sm" onClick={applyFilters}>
              Применить
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={resetFilters}
            >
              Сбросить
            </Button>
          </div>
        </div>
      )}

      {isError && (
        <div className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-700">
          {(error as any)?.message || "Ошибка загрузки списка"}
        </div>
      )}

      {isLoading && (
        <div className="flex items-center justify-center gap-2 py-16 text-muted-foreground">
          <Loader2 className="h-6 w-6 animate-spin" /> Загружаем банк идей…
        </div>
      )}

      {!isLoading && !isError && items.length === 0 && (
        <div className="border border-dashed rounded-xl p-12 text-center text-muted-foreground">
          <p className="font-medium">Трендов пока нет</p>
        </div>
      )}

      {!isLoading && items.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {items.map((t) => (
            <TrendCard key={t.id} t={t} />
          ))}
        </div>
      )}
    </div>
  );
}
