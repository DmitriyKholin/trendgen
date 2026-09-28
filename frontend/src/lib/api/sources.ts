import { apiClient } from "@/lib/api";

// ── Типы (зеркало app/schemas/source.py) ──────────────────────────────
export const SOURCE_TYPES = [
  "instagram_profile",
  "instagram_hashtag",
  "youtube_channel",
  "youtube_search",
  "telegram_channel",
  "tiktok_profile",
  "manual_collection",
] as const;

export type SourceType = (typeof SOURCE_TYPES)[number];

export const SOURCE_TYPE_LABELS: Record<SourceType, string> = {
  instagram_profile: "Instagram · профиль",
  instagram_hashtag: "Instagram · хэштег",
  youtube_channel: "YouTube · канал",
  youtube_search: "YouTube · поиск",
  telegram_channel: "Telegram · канал",
  tiktok_profile: "TikTok · профиль",
  manual_collection: "Ручная подборка",
};

export type SourceStatus = "active" | "paused" | "error";

export interface SourceScheduleCreate {
  interval_minutes: number;
  cron?: string | null;
  is_enabled?: boolean;
  priority?: number;
  max_errors?: number;
  jitter_seconds?: number;
}

// Расписание, приходящее в детальном ответе (/sources/{id})
export interface SourceScheduleResponse {
  id: number;
  source_id: number;
  interval_minutes: number;
  cron?: string | null;
  is_enabled: boolean;
  priority: number;
  max_errors: number;
  jitter_seconds: number;
  error_count: number;
  next_run_at?: string | null;
  last_run_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface SourceListItem {
  id: number;
  workspace_id: number;
  source_type: string;
  title: string;
  query?: string | null;
  url?: string | null;
  is_active: boolean;
  status: string;
  last_checked_at?: string | null;
  created_at: string;
}

export interface SourceListResponse {
  items: SourceListItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface SourceCreatePayload {
  workspace_id: number;
  source_type: SourceType;
  title: string;
  query?: string | null;
  url?: string | null;
  config?: Record<string, unknown> | null;
  is_active?: boolean;
  schedule?: SourceScheduleCreate | null;
}

export interface SourceResponse extends SourceListItem {
  config?: Record<string, unknown> | null;
  last_error?: string | null;
  updated_at: string;
}

// ── Синхронизация ─────────────────────────────────────────────────────
export interface SourceSyncResult {
  source_id: number;
  status: string;
  // Синхронный режим (background=false)
  created?: number;
  updated?: number;
  total?: number;
  // Фоновый режим (background=true)
  task_id?: string;
  message?: string;
}

// ── Ролики источника (зеркало /sources/{id}/videos) ───────────────────
export interface SourceVideoItem {
  id: number;
  url: string;
  platform: string;
  author_username?: string | null;
  caption?: string | null;
  thumbnail_url?: string | null;
  views: number;
  likes: number;
  comments: number;
  shares: number;
  saves: number;
  trend_score: number;
  status: string;
  published_at?: string | null;
  created_at: string;
}

export interface SourceVideosResponse {
  items: SourceVideoItem[];
  total: number;
  limit: number;
  offset: number;
}

// ── API-модуль (через apiClient — с токеном) ──────────────────────────
export const sourcesApi = {
  async list(params: {
    workspace_id: number;
    limit?: number;
    offset?: number;
  }): Promise<SourceListResponse> {
    const { data } = await apiClient.get<SourceListResponse>("/sources", {
      params,
    });
    return data;
  },

  async create(payload: SourceCreatePayload): Promise<SourceResponse> {
    const { data } = await apiClient.post<SourceResponse>("/sources", payload);
    return data;
  },

  async setStatus(id: number, status: SourceStatus) {
    const { data } = await apiClient.patch(`/sources/${id}/status`, { status });
    return data;
  },

  async remove(id: number): Promise<void> {
    await apiClient.delete(`/sources/${id}`);
  },

  async sync(
    id: number,
    limit = 10,
    background = false
  ): Promise<SourceSyncResult> {
    const { data } = await apiClient.post<SourceSyncResult>(
      `/sources/${id}/sync`,
      null,
      { params: { limit, background } }
    );
    return data;
  },

  async videos(
    id: number,
    params: { limit?: number; offset?: number } = {}
  ): Promise<SourceVideosResponse> {
    const { data } = await apiClient.get<SourceVideosResponse>(
      `/sources/${id}/videos`,
      { params }
    );
    return data;
  },
};
