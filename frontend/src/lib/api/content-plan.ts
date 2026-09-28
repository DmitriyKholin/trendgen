import { apiClient } from "@/lib/api";

export type ContentPlanStatus =
  | "idea"
  | "selected"
  | "script_ready"
  | "recording"
  | "editing"
  | "ready_to_publish"
  | "published"
  | "analyzed"
  | "scheduled"
  | "publishing"
  | "publish_failed";

// Обёртка, которую реально возвращает бэкенд
interface ContentPlanListResponse {
  items: ContentPlanItem[];
  count: number;
  message: string;
}

// Реальная структура поста (по факту с сервера)
export interface ContentPlanItem {
  id: number;
  workspace_id: number;
  title: string;
  notes?: string | null;
  platform: string;
  status: ContentPlanStatus;
  planned_date?: string | null;
  responsible_user_id?: number | null;
  published_url?: string | null;
  published_at?: string | null;
  generated_script_id?: number | null;
  // --- Фаза 4: поля автопостинга ---
  scheduled_at?: string | null;
  publish_target_id?: number | null;
  media_asset_id?: number | null;
  publish_job_id?: number | null;
  publish_error?: string | null;
  publish_extra?: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface ContentPlanCreatePayload {
  workspace_id: number;
  title: string;
  platform: string;
  notes?: string;
  status?: string;
  planned_date?: string;
}

/** Фаза 4: payload планирования публикации (мультиплатформа). */
export interface ContentPlanItemSchedule {
  publish_target_id: number;
  scheduled_at: string; // ISO UTC
  platform?: string; // Ф6: мультиплатформенное планирование
  media_asset_id?: number | null;
  publish_extra?: Record<string, unknown> | null;
}

const formatToDateOnly = (dateStr?: string) => {
  if (!dateStr) return dateStr;
  return dateStr.includes("T") ? dateStr.split("T")[0] : dateStr;
};

export const contentPlanApi = {
  async getItems(params: {
    workspace_id: number;
    date_from?: string;
    date_to?: string;
  }): Promise<ContentPlanItem[]> {
    try {
      const { data } = await apiClient.get<ContentPlanListResponse>(
        "/content-plan",
        { params }
      );
      const items = data?.items;
      return Array.isArray(items) ? items : [];
    } catch (e) {
      console.error("Ошибка загрузки контент-плана:", e);
      return [];
    }
  },

  async getItem(id: number, workspace_id: number): Promise<ContentPlanItem> {
    const { data } = await apiClient.get<ContentPlanItem>(
      `/content-plan/${id}`,
      { params: { workspace_id } }
    );
    return data;
  },

  async createItem(payload: ContentPlanCreatePayload): Promise<ContentPlanItem> {
    const cleanPayload = { ...payload };
    if (cleanPayload.planned_date) {
      cleanPayload.planned_date = formatToDateOnly(cleanPayload.planned_date);
    }
    const { data } = await apiClient.post<ContentPlanItem>(
      "/content-plan",
      cleanPayload,
      { params: { workspace_id: payload.workspace_id } }
    );
    return data;
  },

  async updateItem(
    id: number,
    workspace_id: number,
    payload: Partial<ContentPlanCreatePayload>
  ): Promise<ContentPlanItem> {
    const cleanPayload = { ...payload };
    if (cleanPayload.planned_date) {
      cleanPayload.planned_date = formatToDateOnly(cleanPayload.planned_date);
    }
    const { data } = await apiClient.patch<ContentPlanItem>(
      `/content-plan/${id}`,
      cleanPayload,
      { params: { workspace_id } }
    );
    return data;
  },

  async updateStatus(
    id: number,
    workspace_id: number,
    status: string
  ): Promise<ContentPlanItem> {
    const { data } = await apiClient.post<ContentPlanItem>(
      `/content-plan/${id}/status`,
      { status },
      { params: { workspace_id } }
    );
    return data;
  },

  async deleteItem(id: number, workspace_id: number): Promise<void> {
    await apiClient.delete(`/content-plan/${id}`, {
      params: { workspace_id },
    });
  },

  /**
   * Фаза 4: запланировать публикацию (мультиплатформа).
   * Бэкенд сам валидирует таргет/медиа. Статус выставляется на стороне API.
   */
  async scheduleItem(
    id: number,
    workspace_id: number,
    payload: ContentPlanItemSchedule
  ): Promise<ContentPlanItem> {
    // Авто-фикс статуса перед планированием (пункт мог быть в idea/editing и т.п.)
    try {
      await apiClient.post(
        `/content-plan/${id}/status`,
        { status: "ready_to_publish" },
        { params: { workspace_id } }
      );
    } catch (e) {
      console.warn("Не удалось обновить статус перед планированием, продолжаем...");
    }

    const { data } = await apiClient.post<ContentPlanItem>(
      `/content-plan/${id}/schedule-publish`,
      payload,
      { params: { workspace_id } }
    );
    return data;
  },

  async cancelSchedule(
    id: number,
    workspace_id: number
  ): Promise<ContentPlanItem> {
    const { data } = await apiClient.post<ContentPlanItem>(
      `/content-plan/${id}/cancel-schedule`,
      {},
      { params: { workspace_id } }
    );
    return data;
  },

  // Алиас — под имя, которое использует useCancelScheduleItem
  async cancelScheduleItem(
    id: number,
    workspace_id: number
  ): Promise<ContentPlanItem> {
    return this.cancelSchedule(id, workspace_id);
  },

  async createFromScript(
    script_id: number,
    workspace_id: number
  ): Promise<ContentPlanItem> {
    const { data } = await apiClient.post<ContentPlanItem>(
      `/content-plan/from-script/${script_id}`,
      {},
      { params: { workspace_id } }
    );
    return data;
  },
};
