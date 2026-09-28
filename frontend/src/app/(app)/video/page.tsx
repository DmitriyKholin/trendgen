"use client";

import * as React from "react";
import { useQueryClient, useMutation } from "@tanstack/react-query";
import {
  Loader2,
  Trash2,
  Clapperboard,
  Wand2,
  Play,
  RefreshCcw,
  Sparkles,
  ChevronDown,
  Send,
  CheckCircle2,
  Calendar,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";

import {
  videoFileUrl,
  STATUS_LABELS,
  TERMINAL_STATUSES,
  type SceneItem,
  type VideoJob,
  type VideoFormat,
  type VideoStyle,
} from "@/lib/api/video";
import {
  useVideoMeta,
  useVideoJobs,
  useCreateScript,
  useUpdateScenes,
  useRender,
  useDeleteJob,
} from "@/hooks/use-video";
import { PublishActionSheet } from "@/components/publish/publish-action-sheet";
import { useCreatePublish, usePublishJob } from "@/hooks/use-publish";
import { contentPlanApi } from "@/lib/api/content-plan";
import { getWorkspaceId } from "@/lib/workspace";

// ── helpers ───────────────────────────────────────────────────────────
function fmtDate(iso?: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("ru-RU");
}

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    queued: "bg-slate-500/15 text-slate-600 dark:text-slate-300",
    processing: "bg-blue-500/15 text-blue-600 dark:text-blue-400",
    tts: "bg-blue-500/15 text-blue-600 dark:text-blue-400",
    subs: "bg-blue-500/15 text-blue-600 dark:text-blue-400",
    bg: "bg-blue-500/15 text-blue-600 dark:text-blue-400",
    composing: "bg-blue-500/15 text-blue-600 dark:text-blue-400",
    completed: "bg-green-500/15 text-green-600 dark:text-green-400",
    done: "bg-green-500/15 text-green-600 dark:text-green-400",
    failed: "bg-red-500/15 text-red-600 dark:text-red-400",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${
        map[status] ?? "bg-muted text-muted-foreground"
      }`}
    >
      {STATUS_LABELS[status] ?? status}
    </span>
  );
}

function extractScenes(raw: unknown): SceneItem[] {
  if (!raw) return [];
  if (Array.isArray(raw)) return raw as SceneItem[];
  const obj = raw as { scenes?: unknown };
  if (Array.isArray(obj.scenes)) return obj.scenes as SceneItem[];
  return [];
}

// ══════════════════════════════════════════════════════════════════════
//  СТРАНИЦА
// ══════════════════════════════════════════════════════════════════════
export default function VideoPage() {
  const meta = useVideoMeta();
  const jobsQ = useVideoJobs();
  const createScript = useCreateScript();
  const updateScenes = useUpdateScenes();
  const render = useRender();
  const deleteJob = useDeleteJob();

  // ── форма ──
  const [topic, setTopic] = React.useState("");
  const [format, setFormat] = React.useState<VideoFormat>("facts");
  const [style, setStyle] = React.useState<VideoStyle>("minimal");
  const [voice, setVoice] = React.useState<string>("");
  const [music, setMusic] = React.useState<string>("calm");
  const [formError, setFormError] = React.useState<string | null>(null);

  // ── черновик сцен (после /script, до /render) ──
  const [draftJob, setDraftJob] = React.useState<VideoJob | null>(null);
  const [draftScenes, setDraftScenes] = React.useState<SceneItem[]>([]);

  const formats = meta.data?.formats ?? [];
  const styles = meta.data?.styles ?? [];
  const voices = meta.data?.voices ?? [];
  const musics = meta.data?.music ?? [];
  const jobs = jobsQ.data ?? [];

  const formatLabel = formats.find((f) => f.key === format)?.label ?? format;
  const styleLabel = styles.find((s) => s.key === style)?.label ?? style;
  const voiceLabel = voices.find((v) => v.key === voice)?.label ?? "По умолчанию";
  const musicLabel = musics.find((m) => m.key === music)?.label ?? music;

  function buildPayload() {
    return {
      topic: topic.trim(),
      format,
      style,
      voice: voice || null,
      music_on: music !== "none",
    };
  }

  const handleRenderNow = () => {
    setFormError(null);
    if (!topic.trim()) {
      setFormError("Введите тему ролика");
      return;
    }
    render.mutate(buildPayload(), {
      onSuccess: () => {
        setTopic("");
        setDraftJob(null);
        setDraftScenes([]);
      },
      onError: (e: unknown) => setFormError(errMsg(e)),
    });
  };

  const handleGenScript = () => {
    setFormError(null);
    if (!topic.trim()) {
      setFormError("Введите тему ролика");
      return;
    }
    createScript.mutate(buildPayload(), {
      onSuccess: (job) => {
        setDraftJob(job);
        setDraftScenes(extractScenes(job.scenes));
      },
      onError: (e: unknown) => setFormError(errMsg(e)),
    });
  };

  const handleRenderDraft = async () => {
    if (!draftJob) return;
    setFormError(null);
    try {
      await updateScenes.mutateAsync({
        jobId: draftJob.id,
        payload: { scenes: draftScenes },
      });
      await render.mutateAsync({ job_id: draftJob.id });
      setDraftJob(null);
      setDraftScenes([]);
      setTopic("");
    } catch (e) {
      setFormError(errMsg(e));
    }
  };

  const busy = createScript.isPending || render.isPending || updateScenes.isPending;

  return (
    <div className="mx-auto max-w-5xl space-y-8">
      {/* Заголовок */}
      <div>
        <h2 className="flex items-center gap-2 text-2xl font-semibold">
          <Clapperboard className="size-6" /> Видеофабрика
        </h2>
        <p className="text-sm text-muted-foreground">
          Генерация коротких вертикальных роликов (1080×1920) из темы: сценарий →
          озвучка → субтитры → сборка. Готовый MP4 появится в списке ниже.
        </p>
      </div>

      {/* ── ФОРМА СОЗДАНИЯ ── */}
      <div className="space-y-4 rounded-lg border bg-card p-5">
        <div className="space-y-1.5">
          <label className="text-sm font-medium">Тема ролика</label>
          <Input
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="Напр. Топ-5 фактов о космосе"
            disabled={busy || !!draftJob}
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-4">
          <PickerField label="Формат" value={formatLabel} disabled={busy || !!draftJob}>
            {formats.map((f) => (
              <DropdownMenuItem key={f.key} disabled={!f.available} onClick={() => setFormat(f.key)}>
                {f.label} {!f.available && " (скоро)"}
              </DropdownMenuItem>
            ))}
          </PickerField>

          <PickerField label="Стиль" value={styleLabel} disabled={busy || !!draftJob}>
            {styles.map((s) => (
              <DropdownMenuItem key={s.key} onClick={() => setStyle(s.key)}>
                {s.label}
              </DropdownMenuItem>
            ))}
          </PickerField>

          <PickerField label="Голос" value={voiceLabel} disabled={busy || !!draftJob}>
            <DropdownMenuItem onClick={() => setVoice("")}>По умолчанию</DropdownMenuItem>
            {voices.map((v) => (
              <DropdownMenuItem key={v.key} onClick={() => setVoice(v.key)}>
                {v.label}
              </DropdownMenuItem>
            ))}
          </PickerField>

          <PickerField label="Музыка" value={musicLabel} disabled={busy || !!draftJob}>
            {musics.map((m) => (
              <DropdownMenuItem key={m.key} onClick={() => setMusic(m.key)}>
                {m.label}
              </DropdownMenuItem>
            ))}
          </PickerField>
        </div>

        {formError && <p className="text-sm text-red-500">{formError}</p>}

        {!draftJob && (
          <div className="flex flex-wrap gap-2">
            <Button onClick={handleRenderNow} disabled={busy}>
              {render.isPending ? <Loader2 className="mr-2 size-4 animate-spin" /> : <Play className="mr-2 size-4" />}
              Сразу рендерить
            </Button>
            <Button variant="outline" onClick={handleGenScript} disabled={busy}>
              {createScript.isPending ? <Loader2 className="mr-2 size-4 animate-spin" /> : <Wand2 className="mr-2 size-4" />}
              Сначала сценарий (правка)
            </Button>
          </div>
        )}
      </div>

      {/* ── ЧЕРНОВИК СЦЕН ── */}
      {draftJob && (
        <div className="space-y-4 rounded-lg border border-blue-500/30 bg-blue-500/5 p-5">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-2 font-semibold">
              <Sparkles className="size-4" /> Сценарий готов — отредактируйте сцены
            </h3>
            <Button variant="ghost" size="sm" onClick={() => { setDraftJob(null); setDraftScenes([]); }}>
              Отмена
            </Button>
          </div>

          <div className="space-y-3">
            {draftScenes.map((sc, i) => (
              <div key={i} className="space-y-1.5 rounded-md border bg-background p-3">
                <label className="text-xs font-medium text-muted-foreground">
                  Сцена {i + 1} {sc.title ? ` · ${sc.title}` : ""}
                </label>
                <Textarea
                  value={sc.text}
                  rows={2}
                  onChange={(e) => {
                    const next = [...draftScenes];
                    next[i] = { ...next[i], text: e.target.value };
                    setDraftScenes(next);
                  }}
                />
              </div>
            ))}
          </div>

          <Button onClick={handleRenderDraft} disabled={busy}>
            {busy ? <Loader2 className="mr-2 size-4 animate-spin" /> : <Play className="mr-2 size-4" />}
            Рендерить с этими сценами
          </Button>
        </div>
      )}

      {/* ── СПИСОК ДЖОБ ── */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-semibold">История роликов</h3>
          <Button variant="ghost" size="sm" onClick={() => jobsQ.refetch()} disabled={jobsQ.isFetching}>
            <RefreshCcw className={`mr-1.5 size-4 ${jobsQ.isFetching ? "animate-spin" : ""}`} />
            Обновить
          </Button>
        </div>

        {jobsQ.isLoading && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" /> Загрузка…
          </div>
        )}
        {!jobsQ.isLoading && jobs.length === 0 && (
          <p className="text-sm text-muted-foreground">Пока нет роликов. Создайте первый выше.</p>
        )}

        {jobs.map((job) => (
          <JobCard
            key={job.id}
            job={job}
            onDelete={() => { if (confirm(`Удалить ролик #${job.id}?`)) deleteJob.mutate(job.id); }}
            deleting={deleteJob.isPending && deleteJob.variables === job.id}
          />
        ))}
      </div>
    </div>
  );
}

// ── Карточка джобы ────────────────────────────────────────────────────
function JobCard({ job, onDelete, deleting }: { job: VideoJob; onDelete: () => void; deleting: boolean }) {
  const isDone = job.status === "completed" || job.status === "done";
  const isActive = !TERMINAL_STATUSES.includes(job.status as never);

  return (
    <div className="rounded-lg border bg-card p-4">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 space-y-1">
          <div className="flex items-center gap-2">
            <span className="truncate font-medium">{job.topic || `Ролик #${job.id}`}</span>
            <StatusBadge status={job.status} />
          </div>
          <div className="text-xs text-muted-foreground">
            #{job.id} · {job.format} · {job.style} {job.voice ? ` · ${job.voice}` : ""} · {fmtDate(job.created_at)}
          </div>
          {job.error_message && <p className="text-xs text-red-500">⚠ {job.error_message}</p>}
        </div>
        <Button variant="ghost" size="icon" className="shrink-0 text-red-500 hover:text-red-600" onClick={onDelete} disabled={deleting}>
          {deleting ? <Loader2 className="size-4 animate-spin" /> : <Trash2 className="size-4" />}
        </Button>
      </div>

      {isActive && (
        <div className="mt-3">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
            <div className="h-full bg-blue-500 transition-all" style={{ width: `${job.progress || 0}%` }} />
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {job.progress || 0}% · {STATUS_LABELS[job.status] ?? job.status}
          </p>
        </div>
      )}

      {isDone && job.output_path && (
        <div className="mt-3">
          <video src={videoFileUrl(job.output_path)} controls className="max-h-[420px] w-auto rounded-md border bg-black" style={{ aspectRatio: "9 / 16" }} />
          <a href={videoFileUrl(job.output_path)} download className="mt-2 mb-2 block text-xs text-blue-500 hover:underline">
            ⬇ Скачать MP4
          </a>
          <PublishButton job={job} />
        </div>
      )}
    </div>
  );
}

// ── Переиспользуемый селект ───────────────────────────────────────────
function PickerField({ label, value, disabled, children }: { label: string; value: string; disabled?: boolean; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label className="text-sm font-medium">{label}</label>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button type="button" variant="outline" className="w-full justify-between" disabled={disabled}>
            <span className="truncate">{value}</span>
            <ChevronDown className="size-4 opacity-60" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent className="w-[--radix-dropdown-menu-trigger-width]">
          {children}
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}

// ── Кнопка публикации / планирования (общий мультиплатформенный шит) ──
function PublishButton({ job }: { job: VideoJob }) {
  const [isOpen, setIsOpen] = React.useState(false);

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button
        variant="outline"
        size="sm"
        onClick={() => setIsOpen(true)}
        className="h-9 font-medium shadow-sm hover:bg-slate-100 dark:hover:bg-zinc-800"
      >
        <Send className="mr-1.5 size-3.5" />
        Опубликовать / Запланировать
      </Button>

      <PublishActionSheet
        isOpen={isOpen}
        onClose={() => setIsOpen(false)}
        source={{
          title: job.topic || `Ролик #${job.id}`,
          media_asset_id: job.media_asset_id ?? null,
          media_path: job.media_asset_id ? null : job.output_path,
          platform: "telegram",
          caption: job.topic || "",
        }}
      />
    </div>
  );
}

function errMsg(e: unknown): string {
  console.error("API ERROR DUMP:", e);
  const axErr = e as any;
  if (axErr?.response?.data) {
    const detail = axErr.response.data.detail;
    if (Array.isArray(detail)) {
      return detail.map((d: any) => `${d.loc?.join('->')}: ${d.msg}`).join(' | ');
    }
    if (typeof detail === 'string') return detail;
    return JSON.stringify(axErr.response.data);
  }
  return axErr?.message || "Что-то пошло не так";
}
