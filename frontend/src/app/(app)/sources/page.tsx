"use client";

import * as React from "react";
import {
  ChevronDown,
  Trash2,
  Loader2,
  RefreshCw,
  RefreshCcw,
  Film,
  ExternalLink,
  Flame,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  SOURCE_TYPES,
  SOURCE_TYPE_LABELS,
  type SourceType,
  type SourceStatus,
} from "@/lib/api/sources";
import {
  useSources,
  useCreateSource,
  useToggleSource,
  useDeleteSource,
  useSyncSource,
  useSourceVideos,
} from "@/hooks/use-sources";

const INTERVALS = [
  { label: "Раз в час", value: 60 },
  { label: "Раз в 6 часов", value: 360 },
  { label: "Раз в сутки", value: 1440 },
];

function fmtDate(iso?: string | null) {
  if (!iso) return "ещё не проверялся";
  return new Date(iso).toLocaleString("ru-RU");
}

function fmtNum(n: number) {
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
  if (n >= 1_000) return (n / 1_000).toFixed(1) + "K";
  return String(n);
}

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    active: "bg-green-500/15 text-green-600 dark:text-green-400",
    paused: "bg-yellow-500/15 text-yellow-600 dark:text-yellow-400",
    error: "bg-red-500/15 text-red-600 dark:text-red-400",
  };
  const labels: Record<string, string> = {
    active: "Активен",
    paused: "На паузе",
    error: "Ошибка",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${
        map[status] ?? "bg-muted text-muted-foreground"
      }`}
    >
      {labels[status] ?? status}
    </span>
  );
}

// ── Панель роликов источника ──────────────────────────────────────────
function SourceVideos({ sourceId }: { sourceId: number }) {
  const {
    data,
    isLoading,
    isError,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useSourceVideos(sourceId, true);

  const items = data?.pages.flatMap((p) => p.items) ?? [];
  const total = data?.pages[0]?.total ?? 0;

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 p-4 text-sm text-muted-foreground">
        <Loader2 className="size-4 animate-spin" /> Загрузка роликов…
      </div>
    );
  }
  if (isError) {
    return (
      <p className="p-4 text-sm text-red-500">Не удалось загрузить ролики.</p>
    );
  }
  if (items.length === 0) {
    return (
      <p className="p-4 text-sm text-muted-foreground">
        Пока нет роликов. Нажмите «Синхронизировать», чтобы собрать свежие.
      </p>
    );
  }

  return (
    <div className="p-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {items.map((v) => (
          <a
            key={v.id}
            href={v.url}
            target="_blank"
            rel="noopener noreferrer"
            className="group overflow-hidden rounded-lg border bg-background transition hover:shadow-md"
          >
            <div className="relative aspect-video w-full overflow-hidden bg-muted">
              {v.thumbnail_url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={v.thumbnail_url}
                  alt={v.caption ?? ""}
                  className="size-full object-cover transition group-hover:scale-105"
                  loading="lazy"
                />
              ) : (
                <div className="flex size-full items-center justify-center text-muted-foreground">
                  <Film className="size-6" />
                </div>
              )}
              <span className="absolute right-1.5 top-1.5 inline-flex items-center gap-1 rounded-full bg-black/70 px-2 py-0.5 text-xs font-medium text-white">
                <Flame className="size-3" /> {v.trend_score.toFixed(1)}
              </span>
            </div>
            <div className="space-y-1 p-2.5">
              <p className="line-clamp-2 text-xs font-medium">
                {v.caption?.trim() || "(без описания)"}
              </p>
              <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                <span className="truncate">
                  {v.author_username ? `@${v.author_username}` : v.platform}
                </span>
                <span className="inline-flex items-center gap-1">
                  {fmtNum(v.views)} 👁 · {fmtNum(v.likes)} ❤
                  <ExternalLink className="size-3 opacity-60" />
                </span>
              </div>
            </div>
          </a>
        ))}
      </div>

      <div className="mt-4 flex items-center justify-center">
        {hasNextPage ? (
          <Button
            variant="outline"
            size="sm"
            disabled={isFetchingNextPage}
            onClick={() => fetchNextPage()}
          >
            {isFetchingNextPage && (
              <Loader2 className="mr-1.5 size-4 animate-spin" />
            )}
            Показать ещё
          </Button>
        ) : (
          <p className="text-xs text-muted-foreground">
            Показаны все ролики ({total})
          </p>
        )}
      </div>
    </div>
  );
}

export default function SourcesPage() {
  const { data, isLoading, isError } = useSources();
  const createMut = useCreateSource();
  const toggleMut = useToggleSource();
  const deleteMut = useDeleteSource();
  const syncMut = useSyncSource();

  const [sourceType, setSourceType] =
    React.useState<SourceType>("youtube_channel");
  const [title, setTitle] = React.useState("");
  const [query, setQuery] = React.useState("");
  const [interval, setInterval] = React.useState(1440);
  const [priority, setPriority] = React.useState(100);
  const [maxErrors, setMaxErrors] = React.useState(5);
  const [jitter, setJitter] = React.useState(60);
  const [showAdvanced, setShowAdvanced] = React.useState(false);
  const [formError, setFormError] = React.useState<string | null>(null);
  const [openVideos, setOpenVideos] = React.useState<number | null>(null);
  const [syncMsg, setSyncMsg] = React.useState<
    Record<number, { text: string; error?: boolean }>
  >({});

  const items = data?.items ?? [];

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!title.trim()) {
      setFormError("Укажите название источника");
      return;
    }
    createMut.mutate(
      {
        source_type: sourceType,
        title: title.trim(),
        query: query.trim() || null,
        is_active: true,
        schedule: {
          interval_minutes: interval,
          is_enabled: true,
          priority,
          max_errors: maxErrors,
          jitter_seconds: jitter,
        },
      },
      {
        onSuccess: () => {
          setTitle("");
          setQuery("");
        },
        onError: (err: unknown) => {
          const msg =
            (err as { response?: { data?: { detail?: string } } })?.response
              ?.data?.detail ?? "Не удалось создать источник";
          setFormError(String(msg));
        },
      }
    );
  };

  const handleSync = (id: number) => {
    setSyncMsg((m) => ({ ...m, [id]: { text: "" } }));
    syncMut.mutate(
      { id, limit: 12 },
      {
        onSuccess: (res) => {
          setSyncMsg((m) => ({
            ...m,
            [id]: {
              text: `Готово: +${res.created} новых, ${res.updated} обновлено (всего ${res.total})`,
            },
          }));
          setOpenVideos(id);
        },
        onError: (err: unknown) => {
          const msg =
            (err as { response?: { data?: { detail?: string } } })?.response
              ?.data?.detail ?? "Ошибка синхронизации";
          setSyncMsg((m) => ({
            ...m,
            [id]: { text: String(msg), error: true },
          }));
        },
      }
    );
  };

  return (
    <div className="mx-auto max-w-4xl space-y-8">
      <div>
        <h2 className="text-2xl font-semibold">Источники</h2>
        <p className="text-sm text-muted-foreground">
          Каналы и профили, за которыми система следит автоматически. Новые
          ролики попадают в Тренд-радар. Можно собрать вручную кнопкой
          «Синхронизировать».
        </p>
      </div>

      {/* Форма добавления */}
      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-lg border bg-card p-5"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          {/* Тип */}
          <div className="space-y-1.5">
            <label className="text-sm font-medium">Тип источника</label>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  type="button"
                  variant="outline"
                  className="w-full justify-between"
                >
                  {SOURCE_TYPE_LABELS[sourceType]}
                  <ChevronDown className="size-4 opacity-60" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent className="w-[--radix-dropdown-menu-trigger-width]">
                {SOURCE_TYPES.map((t) => (
                  <DropdownMenuItem key={t} onClick={() => setSourceType(t)}>
                    {SOURCE_TYPE_LABELS[t]}
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          </div>

          {/* Частота */}
          <div className="space-y-1.5">
            <label className="text-sm font-medium">Частота проверки</label>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  type="button"
                  variant="outline"
                  className="w-full justify-between"
                >
                  {INTERVALS.find((i) => i.value === interval)?.label}
                  <ChevronDown className="size-4 opacity-60" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent className="w-[--radix-dropdown-menu-trigger-width]">
                {INTERVALS.map((i) => (
                  <DropdownMenuItem
                    key={i.value}
                    onClick={() => setInterval(i.value)}
                  >
                    {i.label}
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          </div>

          {/* Название */}
          <div className="space-y-1.5">
            <label className="text-sm font-medium">Название</label>
            <Input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Напр. Конкурент №1"
            />
          </div>

          {/* Query / ссылка */}
          <div className="space-y-1.5">
            <label className="text-sm font-medium">
              Юзернейм / ссылка / запрос
            </label>
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Напр. @channelname"
            />
          </div>
        </div>

        {/* Дополнительно: приоритет / лимит ошибок / джиттер */}
        <div className="space-y-3">
          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            {showAdvanced ? "− Скрыть" : "+ Дополнительно"} (приоритет, лимит
            ошибок, разброс)
          </button>

          {showAdvanced && (
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <label className="text-sm font-medium">Приоритет</label>
                <Input
                  type="number"
                  min={1}
                  value={priority}
                  onChange={(e) => setPriority(Number(e.target.value) || 0)}
                />
                <p className="text-[11px] text-muted-foreground">
                  Меньше = раньше в очереди
                </p>
              </div>
              <div className="space-y-1.5">
                <label className="text-sm font-medium">Макс. ошибок</label>
                <Input
                  type="number"
                  min={1}
                  value={maxErrors}
                  onChange={(e) => setMaxErrors(Number(e.target.value) || 0)}
                />
                <p className="text-[11px] text-muted-foreground">
                  После лимита источник встанет на паузу
                </p>
              </div>
              <div className="space-y-1.5">
                <label className="text-sm font-medium">Разброс, сек</label>
                <Input
                  type="number"
                  min={0}
                  value={jitter}
                  onChange={(e) => setJitter(Number(e.target.value) || 0)}
                />
                <p className="text-[11px] text-muted-foreground">
                  Случайная задержка старта
                </p>
              </div>
            </div>
          )}
        </div>

        {formError && <p className="text-sm text-red-500">{formError}</p>}

        <Button type="submit" disabled={createMut.isPending}>
          {createMut.isPending && (
            <Loader2 className="mr-2 size-4 animate-spin" />
          )}
          Добавить источник
        </Button>
      </form>

      {/* Список */}
      <div className="space-y-3">
        {isLoading && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" /> Загрузка…
          </div>
        )}
        {isError && (
          <p className="text-sm text-red-500">
            Не удалось загрузить источники.
          </p>
        )}
        {!isLoading && !isError && items.length === 0 && (
          <p className="text-sm text-muted-foreground">
            Пока нет ни одного источника. Добавьте первый выше.
          </p>
        )}

        {items.map((s) => {
          const isActive = s.status === "active";
          const isSyncingThis =
            syncMut.isPending && syncMut.variables?.id === s.id;
          const isVideosOpen = openVideos === s.id;
          const msg = syncMsg[s.id];

          return (
            <div key={s.id} className="rounded-lg border bg-card">
              <div className="flex items-center justify-between gap-4 p-4">
                <div className="min-w-0 space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-medium">{s.title}</span>
                    <StatusBadge status={s.status} />
                  </div>
                  <div className="text-xs text-muted-foreground">
                    {SOURCE_TYPE_LABELS[s.source_type as SourceType] ??
                      s.source_type}
                    {s.query ? ` · ${s.query}` : ""}
                  </div>
                  <div className="flex items-center gap-1 text-xs text-muted-foreground">
                    <RefreshCw className="size-3" />
                    Проверка: {fmtDate(s.last_checked_at)}
                  </div>
                  {msg?.text && (
                    <div
                      className={`text-xs ${
                        msg.error
                          ? "text-red-500"
                          : "text-green-600 dark:text-green-400"
                      }`}
                    >
                      {msg.text}
                    </div>
                  )}
                </div>

                <div className="flex shrink-0 flex-wrap items-center justify-end gap-2">
                  <Button
                    variant="default"
                    size="sm"
                    disabled={isSyncingThis}
                    onClick={() => handleSync(s.id)}
                  >
                    {isSyncingThis ? (
                      <Loader2 className="mr-1.5 size-4 animate-spin" />
                    ) : (
                      <RefreshCcw className="mr-1.5 size-4" />
                    )}
                    Синхронизировать
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setOpenVideos(isVideosOpen ? null : s.id)}
                  >
                    <Film className="mr-1.5 size-4" />
                    {isVideosOpen ? "Скрыть" : "Ролики"}
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={toggleMut.isPending || s.status === "error"}
                    onClick={() =>
                      toggleMut.mutate({
                        id: s.id,
                        status: (isActive
                          ? "paused"
                          : "active") as SourceStatus,
                      })
                    }
                  >
                    {isActive ? "Пауза" : "Включить"}
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="text-red-500 hover:text-red-600"
                    disabled={deleteMut.isPending}
                    onClick={() => {
                      if (confirm(`Удалить источник «${s.title}»?`)) {
                        deleteMut.mutate(s.id);
                        if (openVideos === s.id) setOpenVideos(null);
                      }
                    }}
                  >
                    <Trash2 className="size-4" />
                  </Button>
                </div>
              </div>

              {isVideosOpen && (
                <div className="border-t">
                  <SourceVideos sourceId={s.id} />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
