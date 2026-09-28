"use client";

import { useCallback, useEffect, useState } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { apiClient } from "@/lib/api";
import { getWorkspaceId } from "@/lib/workspace";
import { Button } from "@/components/ui/button";
import {
  MonitorPlay,
  Tv,
  Loader2,
  RefreshCw,
  Unplug,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
  TrendingUp,
  BarChart,
  Play,
  Users,
  Eye,
  Video
} from "lucide-react";

type YtAccount = {
  id: number;
  channel_id?: string | null;
  channel_name?: string | null;
  token_expires_at?: string | null;
};

// Схемы из нашего нового бэкенда
type YtChannelStats = {
  viewCount: string;
  subscriberCount: string;
  videoCount: string;
};

type YtVideoStat = {
  id: string;
  title: string;
  published_at: string;
  thumbnail_url: string;
  view_count: string;
  like_count: string;
  comment_count: string;
};

type YtAnalyticsData = {
  channel_stats: YtChannelStats;
  recent_videos: YtVideoStat[];
};

function errText(e: unknown): string {
  const ax = e as {
    response?: { data?: { detail?: unknown }; status?: number };
    message?: string;
  };
  const d = ax?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    return d.map((x: { msg?: string }) => x?.msg || JSON.stringify(x)).join("; ");
  }
  if (d && typeof d === "object") return JSON.stringify(d);
  return ax?.message || "Ошибка";
}

function formatNum(s?: string | number | null): string {
  if (!s) return "0";
  const n = Number(s);
  if (Number.isNaN(n)) return "—";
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

// Расчет Engagement Rate для YouTube (Лайки + Комменты / Просмотры)
function calcER(m: YtVideoStat): string {
  try {
    const views = parseInt(m.view_count || "0", 10);
    if (views === 0) return "0.00%";
    const eng = parseInt(m.like_count || "0", 10) + parseInt(m.comment_count || "0", 10);
    return ((eng / views) * 100).toFixed(2) + "%";
  } catch {
    return "0.00%";
  }
}

export function YoutubePageClient() {
  const searchParams = useSearchParams();
  const router = useRouter();

  const [accounts, setAccounts] = useState<YtAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [connecting, setConnecting] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ ok: boolean; text: string } | null>(null);

  const [selectedAccountId, setSelectedAccountId] = useState<number | null>(null);
  
  // Состояния для аналитики
  const [analyticsData, setAnalyticsData] = useState<YtAnalyticsData | null>(null);
  const [analyticsLoading, setAnalyticsLoading] = useState(false);

  useEffect(() => {
    const yt = searchParams.get("yt_oauth");
    if (yt === null) return;

    if (yt === "1") {
      const channelName = searchParams.get("channel_name");
      setBanner({
        ok: true,
        text: channelName
          ? `YouTube канал "${channelName}" успешно подключён.`
          : "YouTube успешно подключён.",
      });
    } else {
      const err = searchParams.get("error_description") || searchParams.get("error") || "Ошибка авторизации";
      setBanner({ ok: false, text: err });
    }
    router.replace("/youtube", { scroll: false });
  }, [searchParams, router]);

  const loadAccounts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const wid = getWorkspaceId();
      const res = await apiClient.get<YtAccount[]>(`/youtube/accounts?workspace_id=${wid}`);
      const list = Array.isArray(res.data) ? res.data : [];
      setAccounts(list);
      if (list.length && selectedAccountId == null) {
        setSelectedAccountId(list[0].id);
      }
    } catch (e: any) {
      setError(e?.response?.data?.detail || e.message || "Ошибка загрузки каналов");
      setAccounts([]);
    } finally {
      setLoading(false);
    }
  }, [selectedAccountId]);

  const loadAnalytics = useCallback(async (accountId: number) => {
    setAnalyticsLoading(true);
    setAnalyticsData(null);
    try {
      const res = await apiClient.get<YtAnalyticsData>(`/youtube/accounts/${accountId}/analytics`);
      setAnalyticsData(res.data);
    } catch (e) {
      setError(errText(e));
    } finally {
      setAnalyticsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  useEffect(() => {
    if (selectedAccountId) {
      void loadAnalytics(selectedAccountId);
    } else {
      setAnalyticsData(null);
    }
  }, [selectedAccountId, loadAnalytics]);

  const connect = async () => {
    setConnecting(true);
    setError(null);
    try {
      const wid = getWorkspaceId();
      const res = await apiClient.get<{ authorize_url: string }>(`/youtube/oauth/start?workspace_id=${wid}`);
      if (!res.data?.authorize_url) throw new Error("API не вернул URL");
      window.location.href = res.data.authorize_url;
    } catch (e: any) {
      setError(e?.response?.data?.detail || "Ошибка перенаправления в Google");
      setConnecting(false);
    }
  };

  const disconnect = async (id: number) => {
    if (!confirm("Отключить этот YouTube канал?")) return;
    setBusyId(id);
    try {
      await apiClient.delete(`/youtube/accounts/${id}`);
      if (selectedAccountId === id) setSelectedAccountId(null);
      await loadAccounts();
    } catch (e: any) {
      setError(e?.response?.data?.detail || "Ошибка при отключении");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold flex items-center gap-2">
            <MonitorPlay className="h-7 w-7 text-red-600" />
            YouTube
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Аналитика твоего канала и статистика по последним видео
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" variant="outline" size="sm" onClick={() => void loadAccounts()} disabled={loading || connecting}>
            <RefreshCw className={`h-4 w-4 mr-1.5 ${loading ? "animate-spin" : ""}`} />
            Обновить каналы
          </Button>
          <Button type="button" size="sm" onClick={() => void connect()} disabled={connecting} className="bg-red-600 hover:bg-red-700 text-white">
            {connecting ? (
              <><Loader2 className="mr-2 h-4 w-4 animate-spin" /> Переход…</>
            ) : (
              <><Tv className="mr-2 h-4 w-4" /> Подключить канал</>
            )}
          </Button>
        </div>
      </div>

      {banner && (
        <div className={`rounded-lg border px-3 py-2 text-sm flex items-start gap-2 ${banner.ok ? "border-emerald-300 bg-emerald-50 text-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-300" : "border-red-300 bg-red-50 text-red-700 dark:bg-red-950/30 dark:text-red-300"}`}>
          {banner.ok ? <CheckCircle2 className="h-4 w-4 mt-0.5 shrink-0" /> : <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />}
          <span className="break-all">{banner.text}</span>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-700 break-all space-y-2">
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex items-center gap-2 text-muted-foreground py-8">
          <Loader2 className="h-5 w-5 animate-spin" /> Загрузка каналов…
        </div>
      ) : accounts.length === 0 ? (
        <div className="border border-dashed rounded-xl p-10 text-center text-sm text-muted-foreground">
          Подключённых YouTube-каналов пока нет. <br />
          Подключите канал, чтобы мы могли собирать аналитику видео.
        </div>
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {accounts.map((a) => {
            const selected = selectedAccountId === a.id;
            return (
              <div
                key={a.id}
                className={`rounded-xl border p-4 flex flex-wrap items-center gap-4 shadow-sm cursor-pointer transition-colors ${
                  selected ? "border-red-500/50 bg-red-50/50 dark:bg-red-950/20" : "bg-card hover:border-red-500/30"
                }`}
                onClick={() => setSelectedAccountId(a.id)}
              >
                <div className="h-12 w-12 rounded-full bg-red-100 dark:bg-red-900/30 flex items-center justify-center shrink-0">
                  <MonitorPlay className="h-6 w-6 text-red-600 dark:text-red-500" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="font-semibold text-lg">{a.channel_name || "Неизвестный канал"}</div>
                  <div className="text-xs text-muted-foreground mt-0.5">ID: {a.channel_id}</div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    size="icon"
                    variant="outline"
                    onClick={(e) => { e.stopPropagation(); void disconnect(a.id); }}
                    disabled={busyId === a.id}
                    title="Отключить канал"
                  >
                    {busyId === a.id ? <Loader2 className="h-4 w-4 animate-spin" /> : <Unplug className="h-4 w-4 text-red-500" />}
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
              <TrendingUp className="h-5 w-5 text-red-600" />
              Статистика канала (Real-time)
            </h2>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => void loadAnalytics(selectedAccountId)}
              disabled={analyticsLoading}
            >
              <RefreshCw className={`h-4 w-4 mr-1.5 ${analyticsLoading ? "animate-spin" : ""}`} />
              Синхронизировать данные
            </Button>
          </div>

          {analyticsLoading && !analyticsData ? (
             <div className="flex items-center justify-center gap-2 text-muted-foreground py-10 text-sm bg-card rounded-xl border">
               <Loader2 className="h-5 w-5 animate-spin" /> Получаем данные от Google...
             </div>
          ) : analyticsData ? (
            <>
              {/* Блок бенчмарков */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="p-5 border rounded-xl bg-card shadow-sm flex items-center gap-4">
                  <div className="p-3 bg-red-100 dark:bg-red-900/30 rounded-full">
                    <Users className="h-6 w-6 text-red-600" />
                  </div>
                  <div>
                    <div className="text-sm text-muted-foreground">Подписчики</div>
                    <div className="text-2xl font-bold">{formatNum(analyticsData.channel_stats.subscriberCount)}</div>
                  </div>
                </div>
                <div className="p-5 border rounded-xl bg-card shadow-sm flex items-center gap-4">
                  <div className="p-3 bg-blue-100 dark:bg-blue-900/30 rounded-full">
                    <Eye className="h-6 w-6 text-blue-600" />
                  </div>
                  <div>
                    <div className="text-sm text-muted-foreground">Всего просмотров</div>
                    <div className="text-2xl font-bold">{formatNum(analyticsData.channel_stats.viewCount)}</div>
                  </div>
                </div>
                <div className="p-5 border rounded-xl bg-card shadow-sm flex items-center gap-4">
                  <div className="p-3 bg-green-100 dark:bg-green-900/30 rounded-full">
                    <Video className="h-6 w-6 text-green-600" />
                  </div>
                  <div>
                    <div className="text-sm text-muted-foreground">Загружено видео</div>
                    <div className="text-2xl font-bold">{formatNum(analyticsData.channel_stats.videoCount)}</div>
                  </div>
                </div>
              </div>

              {/* Таблица Видео */}
              <div className="space-y-3 pt-2">
                <h2 className="text-xl font-bold flex items-center gap-2">
                  <BarChart className="h-5 w-5 text-red-600" />
                  Последние видео
                </h2>

                {analyticsData.recent_videos.length === 0 ? (
                  <div className="border border-dashed rounded-xl p-10 text-center text-sm text-muted-foreground bg-card">
                    На канале пока нет видео.
                  </div>
                ) : (
                  <div className="overflow-x-auto rounded-xl border bg-card shadow-sm">
                    <table className="w-full text-sm text-left whitespace-nowrap">
                      <thead className="bg-muted/50 text-muted-foreground border-b">
                        <tr>
                          <th className="px-4 py-3 font-medium">Дата</th>
                          <th className="px-4 py-3 font-medium">Превью</th>
                          <th className="px-4 py-3 font-medium min-w-[250px]">Название видео</th>
                          <th className="px-4 py-3 font-medium text-right">Просмотры</th>
                          <th className="px-4 py-3 font-medium text-right">Лайки</th>
                          <th className="px-4 py-3 font-medium text-right">Комменты</th>
                          <th className="px-4 py-3 font-medium text-right text-red-600">ER</th>
                          <th className="px-4 py-3 font-medium text-center">Ссылка</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y">
                        {analyticsData.recent_videos.map((m) => (
                          <tr key={m.id} className="hover:bg-muted/30 transition-colors">
                            <td className="px-4 py-3 text-muted-foreground">{formatDate(m.published_at)}</td>
                            <td className="px-4 py-3">
                              {m.thumbnail_url ? (
                                <img src={m.thumbnail_url} alt="thumbnail" className="h-10 w-16 rounded object-cover bg-muted" />
                              ) : (
                                <div className="h-10 w-16 rounded bg-muted flex items-center justify-center">
                                  <Play className="h-4 w-4 text-muted-foreground" />
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-3 truncate max-w-[300px] font-medium" title={m.title || ""}>
                              {m.title || "Без названия"}
                            </td>
                            <td className="px-4 py-3 text-right font-medium">{formatNum(m.view_count)}</td>
                            <td className="px-4 py-3 text-right">{formatNum(m.like_count)}</td>
                            <td className="px-4 py-3 text-right">{formatNum(m.comment_count)}</td>
                            <td className="px-4 py-3 text-right font-bold text-red-600">{calcER(m)}</td>
                            <td className="px-4 py-3 text-center">
                              <a
                                href={`https://www.youtube.com/watch?v=${m.id}`}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex p-2 rounded-md hover:bg-muted text-red-500 transition-colors"
                                title="Смотреть на YouTube"
                              >
                                <ExternalLink className="h-4 w-4" />
                              </a>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </>
          ) : null}
        </div>
      )}
    </div>
  );
}