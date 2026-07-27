"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Edit2, Save, X, Loader2, Clock, FileText, Eye, MessageSquare } from "lucide-react";
import { apiClient } from "@/lib/api";

type Segment = {
  start: number;
  end: number;
  text: string;
  visual?: string | null; // <-- Добавили поддержку визуального описания (что в кадре)
};

type TranscriptViewerProps = {
  transcript: {
    id: number;
    status: string;
    text: string;
    language?: string | null;
    duration_seconds?: number | null;
    segments: Segment[] | null;
  };
  visualDescription?: string | null;
  onUpdated?: () => void;
};

export function TranscriptViewer({ transcript, visualDescription, onUpdated }: TranscriptViewerProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [segments, setSegments] = useState<Segment[]>(transcript.segments || []);
  const [fullText, setFullText] = useState(transcript.text || "");
  const [isSaving, setIsSaving] = useState(false);
  
  const [viewMode, setViewMode] = useState<"segments" | "full" | "vision">(
    visualDescription ? "vision" : "segments"
  );

  // Синхронизация, когда данные пришли/обновились с сервера
  useEffect(() => {
    if (!isEditing) {
      setSegments(transcript.segments || []);
      setFullText(transcript.text || "");
    }
  }, [transcript, isEditing]);

  const formatTime = (seconds: number) => {
    const m = Math.floor(seconds / 60).toString().padStart(2, "0");
    const s = Math.floor(seconds % 60).toString().padStart(2, "0");
    return `${m}:${s}`;
  };

  const handleSegmentChange = (index: number, newText: string) => {
    const next = [...segments];
    next[index] = { ...next[index], text: newText };
    setSegments(next);
    setFullText(next.map((s) => s.text).join(" "));
  };

  const handleSave = async () => {
    setIsSaving(true);
    try {
      const textToSave =
        segments.length > 0
          ? segments.map((s) => s.text).join(" ")
          : fullText;

      await apiClient.put(`/trends/transcripts/${transcript.id}`, {
        text: textToSave,
        segments: segments, // Сохраняем сегменты целиком
      });

      setIsEditing(false);
      if (onUpdated) onUpdated();
    } catch (error) {
      console.error("Ошибка сохранения транскрипта:", error);
      alert("Не удалось сохранить транскрипт");
    } finally {
      setIsSaving(false);
    }
  };

  const handleCancel = () => {
    setSegments(transcript.segments || []);
    setFullText(transcript.text || "");
    setIsEditing(false);
  };

  // Статус: ещё обрабатывается
  if (transcript.status !== "completed") {
    return (
      <div className="flex flex-col items-center justify-center p-12 border rounded-xl bg-card text-muted-foreground">
        <Loader2 className="h-8 w-8 animate-spin mb-4 text-primary" />
        <p className="font-medium">Идёт транскрибация...</p>
        <p className="text-sm mt-1">Статус: {transcript.status}</p>
        <p className="text-xs mt-2">Обычно это занимает 1–3 минуты</p>
      </div>
    );
  }

  const hasSegments = segments.length > 0;

  return (
    <div className="border rounded-xl bg-card overflow-hidden flex flex-col h-full max-h-[700px]">
      {/* Шапка */}
      <div className="flex items-center justify-between p-4 border-b bg-muted/30 gap-3 flex-wrap">
        <div className="space-y-1">
          <h3 className="font-semibold flex items-center gap-2">
            Транскрибация
            <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full dark:bg-green-900 dark:text-green-300">
              {transcript.status === "completed" ? "Готово" : transcript.status}
            </span>
          </h3>
          <div className="text-xs text-muted-foreground flex items-center gap-3">
            {transcript.language && <span>Язык: {transcript.language}</span>}
            {transcript.duration_seconds != null && (
              <span>Длительность: {formatTime(transcript.duration_seconds)}</span>
            )}
            {hasSegments && <span>Сегментов: {segments.length}</span>}
          </div>
        </div>

        <div className="flex items-center gap-2">
          {/* Переключатель вид: сегменты / полный текст / что в кадре */}
          {!isEditing && (
            <div className="flex rounded-lg border overflow-hidden text-xs">
              <button
                type="button"
                onClick={() => setViewMode("segments")}
                className={`px-2.5 py-1 ${
                  viewMode === "segments"
                    ? "bg-primary text-primary-foreground"
                    : "bg-background hover:bg-muted"
                }`}
              >
                Сегменты
              </button>
              <button
                type="button"
                onClick={() => setViewMode("full")}
                className={`px-2.5 py-1 border-l ${
                  viewMode === "full"
                    ? "bg-primary text-primary-foreground"
                    : "bg-background hover:bg-muted"
                }`}
              >
                Полный текст
              </button>
              {visualDescription && (
                <button
                  type="button"
                  onClick={() => setViewMode("vision")}
                  className={`px-2.5 py-1 border-l flex items-center gap-1 ${
                    viewMode === "vision"
                      ? "bg-primary text-primary-foreground"
                      : "bg-background hover:bg-muted font-medium text-primary"
                  }`}
                >
                  <Eye className="w-3 h-3" /> В кадре
                </button>
              )}
            </div>
          )}

          {!isEditing && viewMode !== "vision" ? (
            <Button variant="outline" size="sm" onClick={() => setIsEditing(true)}>
              <Edit2 className="w-4 h-4 mr-2" />
              Редактировать
            </Button>
          ) : isEditing ? (
            <div className="flex items-center gap-2">
              <Button variant="ghost" size="sm" onClick={handleCancel}>
                <X className="w-4 h-4 mr-1" /> Отмена
              </Button>
              <Button size="sm" onClick={handleSave} disabled={isSaving}>
                {isSaving ? (
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                ) : (
                  <Save className="w-4 h-4 mr-2" />
                )}
                Сохранить
              </Button>
            </div>
          ) : null}
        </div>
      </div>

      {/* Контент */}
      <div className="p-4 overflow-y-auto flex-1 space-y-4">
        {/* Режим редактирования */}
        {isEditing ? (
          hasSegments ? (
            <div className="space-y-3">
              <p className="text-xs text-muted-foreground">
                Редактируйте текст по сегментам. Полный текст пересоберётся автоматически.
              </p>
              {segments.map((seg, idx) => (
                <div key={idx} className="flex gap-3 items-start border-b pb-3 last:border-0">
                  <div className="text-xs font-mono text-muted-foreground w-16 shrink-0 pt-2">
                    {formatTime(seg.start)}
                  </div>
                  <div className="w-full space-y-2">
                    <Textarea
                      className="min-h-[60px] resize-y text-sm"
                      value={seg.text}
                      onChange={(e) => handleSegmentChange(idx, e.target.value)}
                    />
                    {/* В режиме редактирования тоже показываем визуал (только чтение), чтобы понимать контекст */}
                    {seg.visual && (
                       <div className="text-xs text-muted-foreground bg-muted/30 p-2 rounded flex gap-2">
                         <Eye className="w-3 h-3 mt-0.5" /> {seg.visual}
                       </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="space-y-2">
              <p className="text-xs text-muted-foreground">
                Сегментов нет — редактируем полный текст.
              </p>
              <Textarea
                className="min-h-[240px] resize-y text-sm"
                value={fullText}
                onChange={(e) => setFullText(e.target.value)}
              />
            </div>
          )
        ) : viewMode === "vision" ? (
          /* Режим: Что в кадре (Общее описание) */
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-sm font-medium text-primary">
              <Eye className="w-4 h-4" />
              Что происходит в кадре (Vision AI)
            </div>
            <p className="text-sm leading-relaxed whitespace-pre-wrap italic bg-primary/5 p-4 rounded-lg border border-primary/10">
              {visualDescription}
            </p>
          </div>
        ) : viewMode === "full" || !hasSegments ? (
          /* Полный текст */
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
              <FileText className="w-4 h-4" />
              Полный текст
            </div>
            <p className="text-sm leading-relaxed whitespace-pre-wrap">
              {fullText || "Текст пустой"}
            </p>
          </div>
        ) : (
          /* --- ВОТ ЗДЕСЬ МАГИЯ --- Сегменты с таймкодами И визуалом */
          <div className="space-y-4">
            {segments.map((seg, idx) => (
              <div key={idx} className="flex gap-4 group border-b border-border/40 pb-3 last:border-0">
                <div className="text-xs font-mono text-muted-foreground w-16 shrink-0 pt-0.5 flex items-start gap-1">
                  <Clock className="w-3 h-3 mt-0.5" />
                  {formatTime(seg.start)}
                </div>
                
                <div className="flex flex-col gap-2 w-full">
                  {/* Текст (речь) */}
                  {seg.text && (
                    <div className="text-sm leading-relaxed group-hover:text-primary transition-colors flex items-start gap-2">
                      <MessageSquare className="w-3.5 h-3.5 text-muted-foreground shrink-0 mt-1 opacity-50" />
                      <span>{seg.text}</span>
                    </div>
                  )}

                  {/* Визуальное описание (ЧТО В КАДРЕ) */}
                  {seg.visual && (
                    <div className="text-sm text-emerald-700 dark:text-emerald-300 bg-emerald-500/10 p-2 rounded-md flex items-start gap-2 italic">
                      <Eye className="w-4 h-4 shrink-0 mt-0.5 opacity-80" />
                      <span>{seg.visual}</span>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}