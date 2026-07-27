"use client";

import { useCallback, useEffect, useState, useMemo } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { apiClient } from "@/lib/api";
import { getWorkspaceId } from "@/lib/workspace";
import { Button } from "@/components/ui/button";
import {
  Camera,
  Loader2,
  RefreshCw,
  Unplug,
  CheckCircle2,
  AlertCircle,
  Download,
  ExternalLink,
  Play,
  TrendingUp,
  BarChart
} from "lucide-react";

type IgAccount = {
  id: number;
  workspace_id: number;
  ig_user_id: string;
  username?: string | null;
  page_id?: string | null;
  page_name?: string | null;
  expires_at?: string | null;
  profile_picture_url?: string | null;
  followers_count?: number | null;
  is_active: boolean;
  last_synced_at?: string | null;
  created_at: string;
  updated_at: string;
};

type IgMedia = {
  id: number;
  ig_media_id: string;
  permalink?: string | null;
  caption?: string | null;
  media_type?: string | null;
  product_type?: string | null;
  thumbnail_url?: string | null;
  published_at?: string | null;
  like_count?: number | null;
  comments_count?: number | null;
  plays?: number | null;
  reach?: number | null;
  shares?: number | null;
  saves?: number | null;
  total_interactions?: number | null;
  avg_watch_time?: number | null;
  last_synced_at?: string | null;
};

function errText(e: unknown): string {
  const ax = e as {
    response?: { data?: { detail?: unknown }; status?: number };
    message?: string;
  };
  const d = ax?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    return d
      .map((x: { msg?: string }) => x?.msg || JSON.stringify(x))
      .join("; ");
  }
  if (d && typeof d === "object") return JSON.stringify(d);
  return ax?.message || "Ошибка";
}

function formatExpiry(iso?: string | null): string | null {
  if (!iso) return null;
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleDateString("ru-RU", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  } catch {
    return iso;
  }
}

function formatNum(n?: number | null): string {
  if (n == null || Number.isNaN(n)) return "—";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n);
}

function formatDate(iso?: string | null): string {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "—";
    return d.toLocaleString("ru-RU", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

// Расчет Engagement Rate для одного ролика
function calcER(m: IgMedia): string {
  try {
    const plays = m.plays || 0;
    if (plays === 0) return "0.00%";
    const eng =
      (m.like_count || 0) +
      (m.comments_count || 0) +
      (m.saves || 0) +
      (m.shares || 0);
    return ((eng / plays) * 100).toFixed(2) + "%";
  } catch {
    return "0.00%";
  }
}

export function InstagramPageClient() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const workspaceId = getWorkspaceId();

  const [accounts, setAccounts] = useState<IgAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [connecting, setConnecting] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [syncingId, setSyncingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ ok: boolean; text: string } | null>(
    null
  );
  const [lastAuthUrl, setLastAuthUrl] = useState<string | null>(null);

  const [selectedAccountId, setSelectedAccountId] = useState<number | null>(null);
  const [media, setMedia] = useState<IgMedia[]>([]);
  const [mediaTotal, setMediaTotal] = useState(0);
  const [mediaLoading, setMediaLoading] = useState(false);
  const [onlyReels, setOnlyReels] = useState(true);

  // Вычисляем бенчмарки на лету (с жесткой защитой от NaN)
  const benchmarks = useMemo(() => {
    if (!media || media.length === 0) return null;
    
    const validMedia = media.filter((m) => m.plays && m.plays > 0);
    const count = validMedia.length || 1;

    const totalPlays = validMedia.reduce((acc, m) => acc + (m.plays || 0), 0);
    const totalLikes = validMedia.reduce((acc, m) => acc + (m.like_count || 0), 0);
    const totalComments = validMedia.reduce((acc, m) => acc + (m.comments_count || 0), 0);
    const totalSaves = validMedia.reduce((acc, m) => acc + (m.saves || 0), 0);
    const totalShares = validMedia.reduce((acc, m) => acc + (m.shares || 0), 0);
    
    const totalEngagements = totalLikes + totalComments + totalSaves + totalShares;

    return {
      avgViews: totalPlays / count,
      avgComments: totalComments / count,
      avgSaves: totalSaves / count,
      avgEngagements: totalEngagements / count,
      avgER: totalPlays > 0 ? (totalEngagements / totalPlays) * 100 : 0,
    };
  }, [media]);

  useEffect(() => {
    const ig = searchParams.get("ig_oauth");
    if (ig === null) return;

    if (ig === "1") {
      const username = searchParams.get("username") || "";
      const accountId = searchParams.get("account_id") || "";
      setBanner({
        ok: true,
        text: username
          ? `Instagram @${username} подключён${accountId ? ` (#${accountId})` : ""}.`
          : "Instagram успешно подключён.",
      });
    } else {
      const err =
        searchParams.get("error_description") ||
        searchParams.get("error") ||
        "OAuth отклонён или завершился с ошибкой";
      setBanner({ ok: false, text: err });
    }

    router.replace("/instagram", { scroll: false });
  }, [searchParams, router]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.get<IgAccount[]>("/instagram/accounts", {
        params: { workspace_id: workspaceId },
      });
      const list = Array.isArray(res.data) ? res.data : [];
      setAccounts(list);
      if (list.length && selectedAccountId == null) {
        setSelectedAccountId(list[0].id);
      }
    } catch (e) {
      setError(errText(e));
      setAccounts([]);
    } finally {
      setLoading(false);
    }
  }, [workspaceId, selectedAccountId]);

  const loadMedia = useCallback(
    async (accountId: number) => {
      setMediaLoading(true);
      try {
        const res = await apiClient.get<{ items: IgMedia[]; total: number }>(
          `/instagram/accounts/${accountId}/media`,
          {
            params: {
              limit: 50,
              offset: 0,
              ...(onlyReels ? { product_type: "REELS" } : {}),
            },
          }
        );
        setMedia(Array.isArray(res.data?.items) ? res.data.items : []);
        setMediaTotal(res.data?.total ?? 0);
      } catch (e) {
        setError(errText(e));
        setMedia([]);
        setMediaTotal(0);
      } finally {
        setMediaLoading(false);
      }
    },
    [onlyReels]
  );

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (selectedAccountId) {
      void loadMedia(selectedAccountId);
    } else {
      setMedia([]);
      setMediaTotal(0);
    }
  }, [selectedAccountId, loadMedia]);

  const connect = async () => {
    setConnecting(true);
    setError(null);
    setLastAuthUrl(null);
    try {
      const res = await apiClient.get<{ authorize_url: string }>(
        "/instagram/oauth/start",
        { params: { workspace_id: workspaceId } }
      );
      const url = res.data?.authorize_url;
      if (!url) throw new Error("API не вернул authorize_url");
      setLastAuthUrl(url);
      window.location.href = url;
    } catch (e: unknown) {
      setError(errText(e));
      setConnecting(false);
    }
  };

  const reconnect = async () => {
    if (lastAuthUrl) {
      window.location.href = lastAuthUrl;
      return;
    }
    await connect();
  };

  const disconnect = async (id: number) => {
    if (!confirm("Отключить этот Instagram-аккаунт?")) return;
    setBusyId(id);
    setError(null);
    try {
      await apiClient.delete(`/instagram/accounts/${id}`);
      if (selectedAccountId === id) setSelectedAccountId(null);
      await load();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusyId(null);
    }
  };

  const syncMedia = async (id: number) => {
    setSyncingId(id);
    setError(null);
    setBanner(null);
    try {
      await apiClient.post(`/instagram/accounts/${id}/sync`, null, {
        params: { max_items: 50, only_reels: onlyReels },
      });
      setBanner({
        ok: true,
        text: "Синхронизация в очереди. Через 10–60 сек нажми «Обновить media».",
      });
      setSelectedAccountId(id);
      setTimeout(() => void loadMedia(id), 8000);
      setTimeout(() => void load(), 10000);
    } catch (e) {
      setError(errText(e));
    } finally {
      setSyncingId(null);
    }
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold flex items-center gap-2">
            <Camera className="h-7 w-7" />
            Instagram
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Meta OAuth · Аналитика твоих Reels · Workspace #{workspaceId}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void load()}
            disabled={loading || connecting}
          >
            <RefreshCw
              className={`h-4 w-4 mr-1.5 ${loading ? "animate-spin" : ""}`}
            />
            Обновить
          </Button>
          <Button
            type="button"
            size="sm"
            onClick={() => void connect()}
            disabled={connecting}
          >
            {connecting ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Переходим в Facebook…
              </>
            ) : (
              <>
                <Camera className="mr-2 h-4 w-4" />
                Подключить аккаунт
              </>
            )}
          </Button>
        </div>
      </div>

      {banner && (
        <div
          className={`rounded-lg border px-3 py-2 text-sm flex items-start gap-2 ${
            banner.ok
              ? "border-emerald-300 bg-emerald-50 text-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-300"
              : "border-red-300 bg-red-50 text-red-700 dark:bg-red-950/30 dark:text-red-300"
          }`}
        >
          {banner.ok ? (
            <CheckCircle2 className="h-4 w-4 mt-0.5 shrink-0" />
          ) : (
            <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          )}
          <span className="break-all">{banner.text}</span>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-red-300 bg-red-50 dark:bg-red-950/30 px-3 py-2 text-sm text-red-700 dark:text-red-300 break-all space-y-2">
          <div>{error}</div>
          {lastAuthUrl && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => void reconnect()}
              disabled={connecting}
            >
              Повторить переход в Facebook
            </Button>
          )}
        </div>
      )}

      {loading ? (
        <div className="flex items-center gap-2 text-muted-foreground py-8">
          <Loader2 className="h-5 w-5 animate-spin" />
          Загрузка аккаунтов…
        </div>
      ) : accounts.length === 0 ? (
        <div className="border border-dashed rounded-xl p-10 text-center text-sm text-muted-foreground">
          Подключённых Instagram-аккаунтов пока нет. <br />
          Подключите аккаунт, чтобы мы могли собрать аналитику ваших Reels.
        </div>
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {accounts.map((a) => {
            const exp = formatExpiry(a.expires_at);
            const selected = selectedAccountId === a.id;
            return (
              <div
                key={a.id}
                className={`rounded-xl border p-4 flex flex-wrap items-center gap-4 shadow-sm cursor-pointer transition-colors ${
                  selected ? "border-primary bg-primary/5" : "bg-card hover:border-primary/40"
                }`}
                onClick={() => setSelectedAccountId(a.id)}
              >
                {a.profile_picture_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={a.profile_picture_url}
                    alt=""
                    className="h-12 w-12 rounded-full object-cover border shrink-0"
                  />
                ) : (
                  <div className="h-12 w-12 rounded-full bg-muted flex items-center justify-center shrink-0">
                    <Camera className="h-5 w-5 text-muted-foreground" />
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <div className="font-semibold">
                    {a.username ? `@${a.username}` : `IG ${a.ig_user_id}`}
                  </div>
                  <div className="text-xs text-muted-foreground space-x-2">
                    {a.followers_count != null && (
                      <span>{a.followers_count.toLocaleString("ru-RU")} подп.</span>
                    )}
                    {exp && <span>· доступ до {exp}</span>}
                  </div>
                  <div className="text-[11px] text-muted-foreground mt-0.5">
                    Синхронизировано: {formatDate(a.last_synced_at)}
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    size="sm"
                    onClick={(e) => { e.stopPropagation(); void syncMedia(a.id); }}
                    disabled={syncingId === a.id}
                  >
                    {syncingId === a.id ? (
                      <Loader2 className="h-4 w-4 mr-1.5 animate-spin" />
                    ) : (
                      <Download className="h-4 w-4 mr-1.5" />
                    )}
                    Синхронизировать
                  </Button>
                  <Button
                    type="button"
                    size="icon"
                    variant="outline"
                    onClick={(e) => { e.stopPropagation(); void disconnect(a.id); }}
                    disabled={busyId === a.id}
                    title="Отключить"
                  >
                    {busyId === a.id ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Unplug className="h-4 w-4 text-red-500" />
                    )}
                  </Button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Analytics & Media Table */}
      {selectedAccountId && (
        <div className="space-y-6 pt-4">
          
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-xl font-bold flex items-center gap-2">
              <TrendingUp className="h-5 w-5 text-primary" />
              Внутренние бенчмарки
            </h2>
            <div className="flex items-center gap-4">
              <label className="flex items-center gap-2 text-sm cursor-pointer bg-card px-3 py-1.5 rounded-lg border shadow-sm">
                <input
                  type="checkbox"
                  checked={onlyReels}
                  onChange={(e) => setOnlyReels(e.target.checked)}
                />
                Только Reels
              </label>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => void loadMedia(selectedAccountId)}
                disabled={mediaLoading}
              >
                <RefreshCw
                  className={`h-4 w-4 mr-1.5 ${mediaLoading ? "animate-spin" : ""}`}
                />
                Обновить
              </Button>
            </div>
          </div>

          {/* Блок бенчмарков (ToDo 12.2) */}
          {benchmarks ? (
            <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
              <div className="p-4 border rounded-xl bg-card shadow-sm flex flex-col justify-between">
                <div className="text-xs text-muted-foreground mb-1">Средние Views</div>
                <div className="text-2xl font-bold text-foreground">
                  {formatNum(Math.round(benchmarks.avgViews || 0))}
                </div>
              </div>
              <div className="p-4 border rounded-xl bg-card shadow-sm flex flex-col justify-between">
                <div className="text-xs text-muted-foreground mb-1">Средний Engagement</div>
                <div className="text-2xl font-bold text-foreground">
                  {formatNum(Math.round(benchmarks.avgEngagements || 0))}
                </div>
              </div>
              <div className="p-4 border rounded-xl bg-card shadow-sm flex flex-col justify-between">
                <div className="text-xs text-muted-foreground mb-1">Средние Saves</div>
                <div className="text-2xl font-bold text-foreground">
                  {formatNum(Math.round(benchmarks.avgSaves || 0))}
                </div>
              </div>
              <div className="p-4 border rounded-xl bg-card shadow-sm flex flex-col justify-between">
                <div className="text-xs text-muted-foreground mb-1">Средние Comments</div>
                <div className="text-2xl font-bold text-foreground">
                  {formatNum(Math.round(benchmarks.avgComments || 0))}
                </div>
              </div>
              <div className="p-4 border rounded-xl bg-primary/10 border-primary/30 shadow-sm flex flex-col justify-between">
                <div className="text-xs text-primary font-medium mb-1">Средний ER</div>
                <div className="text-2xl font-black text-primary">
                  {Number(benchmarks.avgER || 0).toFixed(2)}%
                </div>
              </div>
            </div>
          ) : (
            !mediaLoading && (
              <div className="text-sm text-muted-foreground">Недостаточно данных для расчета бенчмарков.</div>
            )
          )}

          {/* Таблица Reels (ToDo 12.1) */}
          <div className="space-y-3 pt-2">
            <h2 className="text-xl font-bold flex items-center gap-2">
              <BarChart className="h-5 w-5 text-primary" />
              Публикации ({mediaTotal})
            </h2>

            {mediaLoading ? (
              <div className="flex items-center justify-center gap-2 text-muted-foreground py-10 text-sm bg-card rounded-xl border">
                <Loader2 className="h-5 w-5 animate-spin" /> Загрузка публикаций…
              </div>
            ) : media.length === 0 ? (
              <div className="border border-dashed rounded-xl p-10 text-center text-sm text-muted-foreground bg-card">
                Публикаций нет. Нажми «Синхронизировать» для скачивания из Meta.
              </div>
            ) : (
              <div className="overflow-x-auto rounded-xl border bg-card shadow-sm">
                <table className="w-full text-sm text-left whitespace-nowrap">
                  <thead className="bg-muted/50 text-muted-foreground border-b">
                    <tr>
                      <th className="px-4 py-3 font-medium">Дата</th>
                      <th className="px-4 py-3 font-medium">Превью</th>
                      <th className="px-4 py-3 font-medium max-w-[200px]">Caption</th>
                      <th className="px-4 py-3 font-medium text-right">Views</th>
                      <th className="px-4 py-3 font-medium text-right">Reach</th>
                      <th className="px-4 py-3 font-medium text-right">Likes</th>
                      <th className="px-4 py-3 font-medium text-right">Comments</th>
                      <th className="px-4 py-3 font-medium text-right">Saves</th>
                      <th className="px-4 py-3 font-medium text-right">Shares</th>
                      <th className="px-4 py-3 font-medium text-right text-primary">ER</th>
                      <th className="px-4 py-3 font-medium text-center">Ссылка</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {media.map((m) => (
                      <tr key={m.id} className="hover:bg-muted/30 transition-colors">
                        <td className="px-4 py-3 text-muted-foreground">
                          {formatDate(m.published_at)}
                        </td>
                        <td className="px-4 py-3">
                          {m.thumbnail_url ? (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img
                              src={m.thumbnail_url}
                              alt="thumbnail"
                              className="h-10 w-10 rounded object-cover bg-muted"
                            />
                          ) : (
                            <div className="h-10 w-10 rounded bg-muted flex items-center justify-center">
                              <Play className="h-4 w-4 text-muted-foreground" />
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-3 truncate max-w-[200px]" title={m.caption || ""}>
                          {m.caption || <span className="text-muted-foreground italic">Без текста</span>}
                        </td>
                        <td className="px-4 py-3 text-right font-medium">
                          {formatNum(m.plays)}
                        </td>
                        <td className="px-4 py-3 text-right text-muted-foreground">
                          {formatNum(m.reach)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          {formatNum(m.like_count)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          {formatNum(m.comments_count)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          {formatNum(m.saves)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          {formatNum(m.shares)}
                        </td>
                        <td className="px-4 py-3 text-right font-bold text-primary">
                          {calcER(m)}
                        </td>
                        <td className="px-4 py-3 text-center">
                          {m.permalink ? (
                            <a
                              href={m.permalink}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex p-2 rounded-md hover:bg-muted text-blue-500 transition-colors"
                              title="Открыть в Instagram"
                            >
                              <ExternalLink className="h-4 w-4" />
                            </a>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
