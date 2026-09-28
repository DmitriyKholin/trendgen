"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { apiClient } from "@/lib/api";
import { Loader2, ExternalLink } from "lucide-react";
import { TranscriptViewer } from "@/components/transcript-viewer";
import ViralAnalysisCard from "@/components/ViralAnalysisCard";
import ScriptsSection from "@/components/ScriptsSection";
import { MediaUpload } from "@/components/trends/media-upload";

export default function TrendDetailPage() {
  const params = useParams();
  const trendId = params.id;

  const { data: trend, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["trend", trendId],
    enabled: !!trendId,
    retry: false,
    queryFn: async () => {
      const res = await apiClient.get(`/trends/${trendId}`);
      return res.data;
    },
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return false;

      const hasMedia = (data.media_assets?.length ?? 0) > 0;
      const transcripts = data.transcripts ?? [];

      if (hasMedia && transcripts.length === 0) return 5000;

      const first = transcripts[0];
      if (first && first.status !== "completed") return 5000;

      return false;
    },
  });

  if (isLoading) {
    return (
      <div className="flex h-[50vh] flex-col items-center justify-center gap-3">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        <p className="text-sm text-muted-foreground">
          Загружаем тренд #{String(trendId)}...
        </p>
      </div>
    );
  }

  if (isError) {
    const ax: any = error;
    const status = ax?.response?.status;
    const detail = ax?.response?.data?.detail || ax?.message || "Неизвестная ошибка";

    return (
      <div className="p-8 max-w-xl mx-auto text-center space-y-3">
        <h2 className="text-xl font-semibold">
          {status === 404 ? "Тренд не найден" : "Не удалось загрузить тренд"}
        </h2>
        <p className="text-sm text-muted-foreground break-all">{detail}</p>
        <button className="text-sm underline" onClick={() => refetch()}>
          Повторить
        </button>
      </div>
    );
  }

  if (!trend) {
    return <div className="p-8">Тренд не найден</div>;
  }

  const mainMedia =
    trend.media_assets?.find((m: any) => m.file_type === "video") ||
    trend.media_assets?.[0];
  const transcript = trend.transcripts?.[0];
  const mediaAvailable = mainMedia ? mainMedia.is_available !== false : false;

  const hasStats =
    Number(trend.views || 0) > 0 ||
    Number(trend.likes || 0) > 0 ||
    Number(trend.comments || 0) > 0;

  const authorLabel =
    trend.author_username && trend.author_username !== "неизвестно"
      ? trend.author_username
      : "Неизвестный автор";

  const score = Number(trend.trend_score || 0);

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-6">
      {/* Шапка */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-3 mb-2">
            <span className="capitalize px-3 py-1 bg-primary/10 text-primary rounded-full text-xs font-semibold">
              {trend.platform}
            </span>
            <span className="text-sm text-muted-foreground">
              Опубликовано:{" "}
              {trend.published_at
                ? new Date(trend.published_at).toLocaleDateString()
                : "Неизвестно"}
            </span>
            {isFetching && (
              <span className="text-xs text-muted-foreground flex items-center gap-1">
                <Loader2 className="w-3 h-3 animate-spin" /> обновление
              </span>
            )}
          </div>
          <h1 className="text-2xl font-bold">{authorLabel}</h1>
          <a
            href={trend.url}
            target="_blank"
            rel="noreferrer"
            className="text-blue-500 hover:underline flex items-center gap-1 text-sm mt-1"
          >
            Ссылка на оригинал <ExternalLink className="w-3 h-3" />
          </a>
        </div>

        <div className="text-right">
          <div
            className="text-3xl font-black text-primary cursor-help"
            title="Оценка вовлечённости ролика. Чем выше — тем сильнее реакция аудитории относительно охвата и автора. Значения сопоставимы внутри одной платформы."
          >
            {score.toFixed(1)}
          </div>
          <div className="text-xs text-muted-foreground uppercase tracking-widest font-semibold">
            Trend Score
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {/* Левая колонка: только видео + окно загрузки/ссылки */}
        <div className="space-y-6">
          {mainMedia && mainMedia.file_type === "video" && mainMedia.url && mediaAvailable && (
            <div className="bg-card rounded-xl border overflow-hidden shadow-sm aspect-video bg-black flex items-center justify-center">
              <video
                src={`${apiClient.defaults.baseURL}${mainMedia.url}`}
                controls
                className="max-h-full max-w-full"
              />
            </div>
          )}

          <MediaUpload
            trendId={String(trendId)}
            mediaUrl={mainMedia ? `${apiClient.defaults.baseURL}${mainMedia.url}` : undefined}
            isAvailable={mediaAvailable}
            onUploaded={() => refetch()}
          />
        </div>

        {/* Правая колонка: Статистика + Транскрибация */}
        <div className="space-y-6">
          {(hasStats || trend.caption) && (
            <div className="bg-card p-6 rounded-xl border shadow-sm">
              {hasStats && (
                <>
                  <h3 className="font-semibold mb-4">Статистика</h3>
                  <div className="grid grid-cols-3 gap-4">
                    {Number(trend.views || 0) > 0 && (
                      <div>
                        <div className="text-2xl font-bold">
                          {Number(trend.views).toLocaleString()}
                        </div>
                        <div className="text-xs text-muted-foreground">Просмотров</div>
                      </div>
                    )}
                    {Number(trend.likes || 0) > 0 && (
                      <div>
                        <div className="text-2xl font-bold">
                          {Number(trend.likes).toLocaleString()}
                        </div>
                        <div className="text-xs text-muted-foreground">Лайков</div>
                      </div>
                    )}
                    {Number(trend.comments || 0) > 0 && (
                      <div>
                        <div className="text-2xl font-bold">
                          {Number(trend.comments).toLocaleString()}
                        </div>
                        <div className="text-xs text-muted-foreground">Комментариев</div>
                      </div>
                    )}
                  </div>
                </>
              )}

              {trend.caption && (
                <div className={hasStats ? "mt-6 pt-6 border-t" : ""}>
                  <h4 className="text-sm font-semibold mb-2">Описание (Caption)</h4>
                  <p className="text-sm text-muted-foreground whitespace-pre-wrap">
                    {trend.caption}
                  </p>
                </div>
              )}
            </div>
          )}

          {transcript ? (
            <TranscriptViewer
              transcript={transcript}
              visualDescription={trend.visual_description || transcript.visual_description}
              onUpdated={refetch}
            />
          ) : (
            <div className="border border-dashed rounded-xl p-12 text-center text-muted-foreground bg-card">
              <p>Транскрипт пока не сгенерирован.</p>
              <p className="text-sm mt-2">
                Загрузите медиа и нажмите кнопку транскрибации для анализа аудио и видеоряда.
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Разбор вирусности */}
      <ViralAnalysisCard trendId={String(trendId)} />

      {/* Адаптации и Сценарии */}
      <ScriptsSection trendId={String(trendId)} />
    </div>
  );
}
