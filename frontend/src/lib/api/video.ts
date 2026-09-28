import { apiClient } from "@/lib/api";

// ══════════════════════════════════════════════════════════════════════
//  Video Factory API — зеркало app/schemas/video_render_job.py
//  Готово (Режим A): formats/styles/voices/music, script, render, batch,
//                    jobs, PATCH scenes, delete.
//  501 «Фаза 1»    : topics (Режим B), from-trend (Режим C).
// ══════════════════════════════════════════════════════════════════════

// ── Форматы (VideoFormat Literal — 7 шт) ──────────────────────────────
export const VIDEO_FORMATS = [
  "news", "top", "facts", "quotes", "stories", "sport", "review",
] as const;
export type VideoFormat = (typeof VIDEO_FORMATS)[number];

export const VIDEO_FORMAT_LABELS: Record<VideoFormat, string> = {
  news: "Новости",
  top: "Топы / Рейтинги",
  facts: "Факты",
  quotes: "Цитаты",
  stories: "Истории",
  sport: "Спорт",
  review: "Обзоры",
};

// ── Стили (VideoStyle Literal — 5 шт) ─────────────────────────────────
export const VIDEO_STYLES = [
  "minimal", "neon", "news", "cinema", "meme",
] as const;
export type VideoStyle = (typeof VIDEO_STYLES)[number];

// ── Статусы рендера ───────────────────────────────────────────────────
export type RenderStatus =
  | "queued" | "processing" | "tts" | "subs" | "bg" | "composing"
  | "completed" | "done" | "failed";

export const TERMINAL_STATUSES: RenderStatus[] = ["completed", "done", "failed"];

export const STATUS_LABELS: Record<string, string> = {
  queued: "В очереди",
  processing: "Рендеринг",
  tts: "Озвучка",
  subs: "Субтитры",
  bg: "Фоны",
  composing: "Сборка",
  completed: "Готово",
  done: "Готово",
  failed: "Ошибка",
};

// ── Мета-справочники (для селектов формы) ─────────────────────────────
export interface VideoFormatInfo {
  key: VideoFormat;
  label: string;
  description?: string | null;
  available: boolean;
}

export interface VideoStyleInfo {
  key: VideoStyle;
  label: string;
  description?: string | null;
  preview_url?: string | null;
}

export interface KeyLabel {
  key: string;
  label: string;
}

// ── Сцена ролика (SceneItem) ──────────────────────────────────────────
export interface SceneItem {
  index: number;
  text: string;
  duration?: number | null;
  background_path?: string | null;
  background_query?: string | null;
  title?: string | null;
}

// ── Джоба (VideoRenderJobResponse) ────────────────────────────────────
export interface VideoJob {
  id: number;
  workspace_id: number;
  created_by_user_id?: number | null;
  generated_script_id?: number | null;
  media_asset_id?: number | null;

  format: string;
  style: string;
  topic?: string | null;
  source_ref?: string | null;
  voice?: string | null;
  music_on: boolean;

  status: RenderStatus | string;
  progress: number;

  voiceover_path?: string | null;
  subtitles_path?: string | null;
  music_path?: string | null;
  output_path?: string | null;

  scenes?: unknown;
  background_paths?: unknown;

  error_message?: string | null;

  created_at: string;
  updated_at: string;
}

// ── Payload на создание/рендер (VideoRenderJobCreate) ─────────────────
export interface RenderPayload {
  job_id?: number | null;        // запустить готовую джобу (из /script)
  format?: VideoFormat | null;
  style?: VideoStyle;            // default "minimal"
  topic?: string | null;
  source_ref?: string | null;
  generated_script_id?: number | null;
  voice?: string | null;
  music_on?: boolean;           // default true
}

// ── Payload на PATCH scenes (VideoRenderJobUpdate) ────────────────────
export interface UpdateScenesPayload {
  topic?: string | null;
  style?: VideoStyle | null;
  voice?: string | null;
  music_on?: boolean | null;
  scenes?: SceneItem[] | null;
}

// ── Batch (BatchRenderRequest / Result) ───────────────────────────────
export interface BatchItem {
  job_id?: number | null;
  topic?: string | null;
  format?: VideoFormat | null;
  style?: VideoStyle;
  voice?: string | null;
  music_on?: boolean;
}
export interface BatchResult {
  queued: number[];
  failed: { index?: number; topic?: string; error: string }[];
  total: number;
  queued_count: number;
}

// ── Параметры списка джоб ─────────────────────────────────────────────
export interface ListJobsParams {
  workspace_id: number;
  status?: string;
  limit?: number;
  offset?: number;
}

// ══════════════════════════════════════════════════════════════════════
//  API-модуль (через apiClient — токен цепляется интерсептором)
// ══════════════════════════════════════════════════════════════════════
export const videoApi = {
  // ── меты (справочники) ──
  async formats(): Promise<VideoFormatInfo[]> {
    const { data } = await apiClient.get<VideoFormatInfo[]>("/video/formats");
    return data;
  },
  async styles(): Promise<VideoStyleInfo[]> {
    const { data } = await apiClient.get<VideoStyleInfo[]>("/video/styles");
    return data;
  },
  async voices(): Promise<KeyLabel[]> {
    const { data } = await apiClient.get<KeyLabel[]>("/video/voices");
    return data;
  },
  async music(): Promise<KeyLabel[]> {
    const { data } = await apiClient.get<KeyLabel[]>("/video/music");
    return data;
  },
  // topics — 501 (Фаза 1, Режим B). Заглушка на будущее.
  async topics(source_id: number): Promise<KeyLabel[]> {
    const { data } = await apiClient.get<KeyLabel[]>("/video/topics", {
      params: { source_id },
    });
    return data;
  },

  // ── основной поток ──
  async createScript(
    payload: RenderPayload,
    workspace_id: number
  ): Promise<VideoJob> {
    const { data } = await apiClient.post<VideoJob>("/video/script", payload, {
      params: { workspace_id },
    });
    return data;
  },

  async updateScenes(
    jobId: number,
    payload: UpdateScenesPayload,
    workspace_id: number
  ): Promise<VideoJob> {
    const { data } = await apiClient.patch<VideoJob>(
      `/video/jobs/${jobId}/scenes`,
      payload,
      { params: { workspace_id } }
    );
    return data;
  },

  async render(
    payload: RenderPayload,
    workspace_id: number
  ): Promise<VideoJob> {
    const { data } = await apiClient.post<VideoJob>("/video/render", payload, {
      params: { workspace_id },
    });
    return data;
  },

  async renderBatch(
    items: BatchItem[],
    workspace_id: number
  ): Promise<BatchResult> {
    const { data } = await apiClient.post<BatchResult>(
      "/video/render/batch",
      { items },
      { params: { workspace_id } }
    );
    return data;
  },

  // from-trend — 501 (Фаза 1, Режим C). Заглушка на будущее.
  async renderFromTrend(
    trendId: number,
    workspace_id: number
  ): Promise<VideoJob> {
    const { data } = await apiClient.post<VideoJob>(
      `/video/render/from-trend/${trendId}`,
      null,
      { params: { workspace_id } }
    );
    return data;
  },

  // ── джобы ──
  async listJobs(params: ListJobsParams): Promise<VideoJob[]> {
    const { data } = await apiClient.get<VideoJob[]>("/video/jobs", { params });
    return data;
  },
  async getJob(jobId: number, workspace_id: number): Promise<VideoJob> {
    const { data } = await apiClient.get<VideoJob>(`/video/jobs/${jobId}`, {
      params: { workspace_id },
    });
    return data;
  },
  async deleteJob(jobId: number, workspace_id: number): Promise<void> {
    await apiClient.delete(`/video/jobs/${jobId}`, {
      params: { workspace_id },
    });
  },
};

// ── Хелпер: URL готового видео (mount /files → uploads/) ──────────────
export function videoFileUrl(outputPath: string): string {
  // NEXT_PUBLIC_API_URL = https://trendgen.pro/api → файл через /api/files/ (nginx срезает /api → :8001/files)
  const base = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8001").replace(/\/+$/, "");
  const clean = outputPath.replace(/^\/+/, "").replace(/^files\//, "");
  return `${base}/files/${clean}`;
}
