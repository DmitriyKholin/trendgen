import { apiClient } from "@/lib/api";

// ─────────────────────────────────────────────────────────────────────
//  ЕДИНЫЙ API-слой публикации (Ф6.1): jobs + targets + типизированный extra
// ─────────────────────────────────────────────────────────────────────

export type PublishStatus =
  | "draft"
  | "queued"
  | "processing"
  | "published"
  | "failed"
  | "needs_review";

export type PublishPlatform = "telegram" | "youtube" | "instagram";

// ── Типизированный extra под каждую платформу ────────────────────────
/** YouTube: приватность + режим Shorts + теги. */
export interface YouTubePublishExtra {
  privacy_status?: "private" | "unlisted" | "public";
  is_short?: boolean;
  tags?: string[];
}
/** Instagram: делиться ли в ленту + хэштеги (дублируются в extra для воркера). */
export interface InstagramPublishExtra {
  ig_share_to_feed?: boolean;
  share_to_feed?: boolean; // legacy-имя (Фаза 4) — оставлено для совместимости
  hashtags?: string[];
}
/** Общий extra: хэштеги + платформенные поля. */
export type PublishExtra = {
  hashtags?: string[];
} & YouTubePublishExtra &
  InstagramPublishExtra &
  Record<string, unknown>;

// ── Цель публикации (зеркало backend targets.TargetDTO.as_dict) ──────
export interface PublishTarget {
  platform: PublishPlatform;
  id: number;
  title: string;
  subtitle: string | null;
  is_active: boolean;
  requires_media: boolean;
}

// ── PublishJob (ответ API) ───────────────────────────────────────────
export interface PublishJobResponse {
  id: number;
  workspace_id: number;
  created_by_user_id?: number | null;
  platform: string;
  target_ref?: string | null;
  generated_script_id?: number | null;
  media_asset_id?: number | null;
  kind: string;
  title?: string | null;
  caption?: string | null;
  media_path?: string | null;
  media_url?: string | null;
  status: PublishStatus | string;
  external_id?: string | null;
  external_url?: string | null;
  error_message?: string | null;
  scheduled_at?: string | null;
  published_at?: string | null;
  created_at: string;
  updated_at: string;
}

// ── Тело POST /publish (Ф5.1 — platform + target_id) ─────────────────
export interface PublishCreatePayload {
  platform: PublishPlatform;
  target_id: number;
  media_asset_id?: number | null;
  media_path?: string | null;
  caption?: string | null;
  title?: string | null;
  kind?: string; // default "video"
  hashtags?: string[];
  extra?: PublishExtra | null;
}

// ── API-модуль. ВНИМАНИЕ: workspace_id — в QUERY (не в body!) ─────────
export const publishApi = {
  async create(
    payload: PublishCreatePayload,
    workspace_id: number
  ): Promise<PublishJobResponse> {
    const { data } = await apiClient.post<PublishJobResponse>(
      "/publish",
      payload,
      { params: { workspace_id } }
    );
    return data;
  },

  async getJob(
    jobId: number,
    workspace_id: number
  ): Promise<PublishJobResponse> {
    const { data } = await apiClient.get<PublishJobResponse>(
      `/publish/jobs/${jobId}`,
      { params: { workspace_id } }
    );
    return data;
  },

  /**
   * Ф6.1: единый список целей воркспейса (Telegram + YouTube + Instagram).
   * @param workspace_id  воркспейс
   * @param platform      фильтр по платформе (опц.)
   * @param only_active   только активные (по умолчанию true — в UI из рабочих)
   */
  async listTargets(params: {
    workspace_id: number;
    platform?: PublishPlatform;
    only_active?: boolean;
  }): Promise<PublishTarget[]> {
    try {
      const { data } = await apiClient.get<PublishTarget[]>("/publish/targets", {
        params: {
          workspace_id: params.workspace_id,
          platform: params.platform,
          only_active: params.only_active ?? true,
        },
      });
      return Array.isArray(data) ? data : [];
    } catch (e) {
      console.error("Ошибка загрузки целей публикации:", e);
      return [];
    }
  },
};
