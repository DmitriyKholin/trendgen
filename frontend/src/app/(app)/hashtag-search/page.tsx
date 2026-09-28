"use client";

import { useEffect, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { getWorkspaceId } from "@/lib/workspace";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { HashtagLimitBar } from "@/components/instagram/hashtag-limit-bar";
import { useHashtagLimit, useIgAccounts } from "@/hooks/use-hashtag-search";
import {
  searchHashtag,
  type HashtagEdge,
  type HashtagLimitInfo,
  type HashtagMediaItem,
} from "@/lib/api/instagram-hashtags";
import {
  Hash,
  Search,
  Loader2,
  ExternalLink,
  Heart,
  MessageCircle,
  Flame,
  Clock,
  Recycle,
  AlertCircle,
} from "lucide-react";

function errText(e: unknown): string {
  const ax = e as {
    response?: { data?: { detail?: unknown }; status?: number };
    message?: string;
  };
  const d = ax?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d))
    return d.map((x: { msg?: string }) => x?.msg || JSON.stringify(x)).join("; ");
  if (d && typeof d === "object") return JSON.stringify(d);
  return ax?.message || "Ошибка";
}

function formatNum(n?: number | null): string {
  if (n == null || Number.isNaN(n)) return "—";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n);
}

export default function HashtagSearchPage() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();

  const accountsQ = useIgAccounts(workspaceId);
  const accounts = accountsQ.data ?? [];

  const [accountId, setAccountId] = useState<number | null>(null);
  const [hashtag, setHashtag] = useState("");
  const [edge, setEdge] = useState<HashtagEdge>("top_media");

  const [items, setItems] = useState<HashtagMediaItem[]>([]);
  const [pagingAfter, setPagingAfter] = useState<string | null>(null);
  const [searchedTag, setSearchedTag] = useState<string | null>(null);
  const [wasCached, setWasCached] = useState(false);
  const [limitInfo, setLimitInfo] = useState<HashtagLimitInfo | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // авто-выбор первого аккаунта
  useEffect(() => {
    if (accounts.length && accountId == null) {
      setAccountId(accounts[0].id);
    }
  }, [accounts, accountId]);

  const limitQ = useHashtagLimit(accountId);
  const liveLimit = limitInfo ?? limitQ.data?.limit_info ?? null;

  const noQuota = useMemo(() => {
    const known =
      !!searchedTag &&
      hashtag.trim().replace(/^#/, "").toLowerCase() === searchedTag;
    if (known) return false; // повтор — квоту не тратит
    return (liveLimit?.remaining ?? 1) <= 0;
  }, [liveLimit, hashtag, searchedTag]);

  const doSearch = async (reset = true) => {
    if (!accountId) {
      setError("Сначала подключите Instagram-аккаунт на странице «Instagram».");
      return;
    }
    const tag = hashtag.trim().replace(/^#/, "");
    if (!tag) {
      setError("Введите хэштег");
      return;
    }

    if (reset) setLoading(true);
    else setLoadingMore(true);
    setError(null);
    setNotice(null);

    try {
      const res = await searchHashtag({
        accountId,
        hashtag: tag,
        edge,
        limit: 25,
        after: reset ? null : pagingAfter,
      });

      setItems((prev) => (reset ? res.items : [...prev, ...res.items]));
      setPagingAfter(res.paging_after ?? null);
      setSearchedTag(res.hashtag);
      setWasCached(res.was_cached_tag);
      if (res.limit_info) setLimitInfo(res.limit_info);

      if (res.message && res.message !== "ok") setNotice(res.message);

      // обновим кэш лимита
      void qc.invalidateQueries({ queryKey: ["ig-hashtag-limit", accountId] });
    } catch (e) {
      setError(errText(e));
    } finally {
      if (reset) setLoading(false);
      else setLoadingMore(false);
    }
  };

  const onEdgeChange = (next: HashtagEdge) => {
    setEdge(next);
    // если уже искали — сразу перезапросим (тот же тег, квоту не тратит)
    if (searchedTag) {
      setTimeout(() => void doSearch(true), 0);
    }
  };

  const hasAccounts = accounts.length > 0;

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold flex items-center gap-2">
            <Hash className="h-7 w-7" />
            Поиск по хэштегам
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Легальный поиск топ-медиа по хэштегу через ваш IG Business-аккаунт ·
            Workspace #{workspaceId}
          </p>
        </div>
      </div>

      {/* Лимит */}
      <HashtagLimitBar
        info={liveLimit}
        loading={limitQ.isLoading && !liveLimit}
      />

      {/* Панель управления */}
      <div className="rounded-xl border bg-card p-4 shadow-sm space-y-4">
        {/* выбор аккаунта */}
        {accountsQ.isLoading ? (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> Загрузка аккаунтов…
          </div>
        ) : !hasAccounts ? (
          <div className="text-sm text-muted-foreground">
            Нет подключённых аккаунтов. Перейдите на страницу{" "}
            <b>Instagram аккаунт</b> и подключите Business/Creator-профиль.
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm text-muted-foreground">Аккаунт:</span>
            {accounts.map((a) => (
              <button
                key={a.id}
                type="button"
                onClick={() => setAccountId(a.id)}
                className={`flex items-center gap-2 rounded-lg border px-3 py-1.5 text-sm transition-colors ${
                  accountId === a.id
                    ? "border-primary bg-primary/10 font-medium"
                    : "hover:border-primary/40"
                }`}
              >
                {a.profile_picture_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={a.profile_picture_url}
                    alt=""
                    className="h-5 w-5 rounded-full object-cover"
                  />
                ) : (
                  <Hash className="h-4 w-4" />
                )}
                {a.username ? `@${a.username}` : `IG ${a.ig_user_id}`}
              </button>
            ))}
          </div>
        )}

        {/* строка поиска */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[220px]">
            <Hash className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input
              value={hashtag}
              onChange={(e) => setHashtag(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void doSearch(true);
              }}
              placeholder="например: fitness, маркетинг, рецепты"
              className="pl-9"
              disabled={!hasAccounts}
            />
          </div>

          {/* Top / Recent */}
          <div className="flex rounded-lg border p-0.5">
            <button
              type="button"
              onClick={() => onEdgeChange("top_media")}
              className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors ${
                edge === "top_media"
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <Flame className="h-4 w-4" /> Топ
            </button>
            <button
              type="button"
              onClick={() => onEdgeChange("recent_media")}
              className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors ${
                edge === "recent_media"
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <Clock className="h-4 w-4" /> Свежие
            </button>
          </div>

          <Button
            type="button"
            onClick={() => void doSearch(true)}
            disabled={loading || !hasAccounts || noQuota}
          >
            {loading ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Search className="mr-2 h-4 w-4" />
            )}
            Найти
          </Button>
        </div>

        {/* подсказки/бейджи */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {noQuota && (
            <span className="inline-flex items-center gap-1 rounded-full border border-red-300 bg-red-50 px-2.5 py-1 text-red-700 dark:bg-red-950/30 dark:text-red-300">
              <AlertCircle className="h-3.5 w-3.5" />
              Лимит новых хэштегов исчерпан — ищите уже искомые теги
            </span>
          )}
          {wasCached && searchedTag && (
            <span className="inline-flex items-center gap-1 rounded-full border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-emerald-700 dark:bg-emerald-950/30 dark:text-emerald-300">
              <Recycle className="h-3.5 w-3.5" />
              #{searchedTag} — повтор, квота не потрачена
            </span>
          )}
        </div>
      </div>

      {/* Ошибки/уведомления */}
      {error && (
        <div className="rounded-lg border border-red-300 bg-red-50 dark:bg-red-950/30 px-3 py-2 text-sm text-red-700 dark:text-red-300 break-words flex items-start gap-2">
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {notice && !error && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 dark:bg-amber-950/30 px-3 py-2 text-sm text-amber-800 dark:text-amber-300">
          {notice}
        </div>
      )}

      {/* Результаты */}
      {loading ? (
        <div className="flex items-center justify-center gap-2 text-muted-foreground py-16 text-sm bg-card rounded-xl border">
          <Loader2 className="h-5 w-5 animate-spin" /> Ищем медиа по #{hashtag}…
        </div>
      ) : items.length > 0 ? (
        <>
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold">
              {edge === "top_media" ? "Топ-медиа" : "Свежие медиа"} по #
              {searchedTag} ({items.length})
            </h2>
          </div>

          <div className="grid gap-4 grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
            {items.map((m) => (
              <a
                key={m.ig_media_id}
                href={m.permalink || "#"}
                target="_blank"
                rel="noreferrer"
                className="group rounded-xl border bg-card overflow-hidden shadow-sm hover:border-primary/50 transition-colors"
              >
                <div className="relative aspect-square bg-muted overflow-hidden">
                  {m.media_url ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={m.media_url}
                      alt=""
                      className="h-full w-full object-cover group-hover:scale-105 transition-transform duration-300"
                      loading="lazy"
                    />
                  ) : (
                    <div className="h-full w-full flex items-center justify-center text-muted-foreground">
                      <Hash className="h-8 w-8" />
                    </div>
                  )}
                  <div className="absolute top-2 right-2 rounded-md bg-black/60 p-1.5 opacity-0 group-hover:opacity-100 transition-opacity">
                    <ExternalLink className="h-3.5 w-3.5 text-white" />
                  </div>
                  {m.media_type && (
                    <span className="absolute bottom-2 left-2 rounded bg-black/60 px-1.5 py-0.5 text-[10px] font-medium text-white">
                      {m.media_type}
                    </span>
                  )}
                </div>
                <div className="p-2.5 space-y-1.5">
                  <p className="text-xs text-muted-foreground line-clamp-2 min-h-[2rem]">
                    {m.caption || (
                      <span className="italic">Без описания</span>
                    )}
                  </p>
                  <div className="flex items-center gap-3 text-xs text-muted-foreground">
                    <span className="inline-flex items-center gap-1">
                      <Heart className="h-3.5 w-3.5" />
                      {formatNum(m.like_count)}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <MessageCircle className="h-3.5 w-3.5" />
                      {formatNum(m.comments_count)}
                    </span>
                  </div>
                </div>
              </a>
            ))}
          </div>

          {/* Load more (пагинация — квоту не тратит) */}
          {pagingAfter && (
            <div className="flex justify-center pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => void doSearch(false)}
                disabled={loadingMore}
              >
                {loadingMore ? (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                ) : null}
                Показать ещё
              </Button>
            </div>
          )}
        </>
      ) : searchedTag && !error ? (
        <div className="border border-dashed rounded-xl p-10 text-center text-sm text-muted-foreground bg-card">
          По #{searchedTag} ничего не найдено.
        </div>
      ) : (
        <div className="border border-dashed rounded-xl p-10 text-center text-sm text-muted-foreground bg-card">
          Введите хэштег и нажмите «Найти», чтобы увидеть популярные публикации.
        </div>
      )}
    </div>
  );
}
