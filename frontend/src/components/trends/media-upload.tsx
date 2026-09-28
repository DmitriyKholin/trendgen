"use client";

import { useState } from "react";
import { apiClient } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Loader2, Download, FileAudio, Upload } from "lucide-react";

type Props = {
  trendId: number | string;
  mediaUrl?: string; // Эта ссылка теперь будет приходить с бэкенда!
  isAvailable?: boolean; // false = исходник удалён (хранится 24ч)
  onUploaded?: () => void;
};

export function MediaUpload({ trendId, mediaUrl, isAvailable = true, onUploaded }: Props) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  
  const forceDownload = async () => {
    if (!mediaUrl) return;
    try {
      // Пытаемся скачать файл напрямую (может упасть из-за CORS от Instagram)
      const res = await fetch(mediaUrl);
      if (!res.ok) throw new Error("CORS or Network Error");
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `video_trend_${trendId}.mp4`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch(e) {
      // Если браузер блочит CORS - просто открываем в новой вкладке
      window.open(mediaUrl, '_blank');
    }
  };

  const upload = async () => {
    if (!file) return;
    setLoading(true); setError(null); setOk(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      await apiClient.post(`/trends/${trendId}/media`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      setOk("Файл успешно загружен!");
      setFile(null);
      onUploaded?.();
    } catch (e: any) {
      setError(e?.response?.data?.detail || "Ошибка при загрузке файла");
    } finally {
      setLoading(false);
    }
  };

  const triggerTranscription = async () => {
    setLoading(true); setError(null); setOk(null);
    try {
      await apiClient.post(`/trends/${trendId}/transcribe`);
      setOk("Процесс запущен! Подождите 1-3 минуты и обновите страницу.");
    } catch(e: any) {
      setError(e?.response?.data?.detail || "Ошибка запуска транскрибации");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="rounded-xl border bg-card p-5 space-y-4 shadow-sm">
      <div>
        <h3 className="font-semibold text-base flex items-center gap-2">
          <FileAudio className="w-5 h-5 text-primary" />
          Медиафайл и Транскрибация
        </h3>
        <p className="text-sm text-muted-foreground mt-1">
          Запустите транскрибацию, чтобы ИИ смог проанализировать ролик.
        </p>
      </div>

      {mediaUrl && isAvailable ? (
        <div className="space-y-3 pt-4 border-t">
          <p className="text-xs text-muted-foreground bg-muted/50 p-3 rounded-md border">
            ℹ️ Исходный видеофайл хранится на сервере <b>24 часа</b> после загрузки.
            Если он понадобится позже — скачайте исходник сейчас. Транскрипт и анализ
            сохраняются навсегда.
          </p>
          <div className="flex flex-col sm:flex-row gap-3">
            <Button variant="outline" className="w-full sm:w-auto" onClick={forceDownload}>
              <Download className="h-4 w-4 mr-2" />
              Скачать видео (.mp4)
            </Button>
            <Button onClick={triggerTranscription} disabled={loading} className="w-full sm:w-auto bg-primary text-primary-foreground">
              {loading ? (
                <Loader2 className="h-4 w-4 mr-2 animate-spin" />
              ) : (
                <FileAudio className="h-4 w-4 mr-2" />
              )}
              {loading ? "Запускаем..." : "Запустить ИИ-Транскрибацию"}
            </Button>
          </div>
        </div>
      ) : mediaUrl && !isAvailable ? (
        <div className="pt-4 border-t space-y-3">
          <p className="text-sm text-muted-foreground bg-muted/50 p-3 rounded-md border">
            🗑️ Исходный видеофайл был удалён (хранится 24 часа после загрузки).
            Транскрипт и анализ по-прежнему доступны. Чтобы снова скачать видео —
            загрузите файл заново.
          </p>
          <div className="flex flex-col sm:flex-row items-center gap-3">
            <input
              type="file"
              accept="video/*,audio/*"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="w-full sm:max-w-[250px] cursor-pointer"
            />
            <Button className="w-full sm:w-auto" onClick={upload} disabled={loading || !file}>
              {loading ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : <Upload className="h-4 w-4 mr-2" />}
              Загрузить заново
            </Button>
          </div>
        </div>
      ) : (
        <div className="pt-4 border-t space-y-4">
          <p className="text-sm text-amber-600 font-medium bg-amber-50 p-3 rounded-md border border-amber-100">
            Медиафайл пока не найден. Загрузите его вручную:
          </p>
          <div className="flex flex-col sm:flex-row items-center gap-3">
            <input
              type="file"
              accept="video/*,audio/*"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="w-full sm:max-w-[250px] cursor-pointer"
            />
            <Button className="w-full sm:w-auto" onClick={upload} disabled={loading || !file}>
              {loading ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : <Upload className="h-4 w-4 mr-2" />}
              Загрузить на сервер
            </Button>
          </div>
        </div>
      )}

      {(error || ok) && (
        <div className="pt-2">
          {error && <p className="text-sm text-red-600 font-medium p-2 bg-red-50 rounded-md border border-red-100">{error}</p>}
          {ok && <p className="text-sm text-emerald-600 font-medium p-2 bg-emerald-50 rounded-md border border-emerald-100">{ok}</p>}
        </div>
      )}
    </div>
  );
}