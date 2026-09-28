import { apiClient } from "@/lib/api";

// ── Типы (зеркало app/schemas/telegram_target.py) ─────────────────────
export interface TelegramTargetOut {
  id: number;
  workspace_id: number;
  created_by_user_id?: number | null;
  title: string;
  channel_ref: string;
  bot_username?: string | null;
  channel_title?: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface TelegramTargetValidateResult {
  ok: boolean;
  bot_username?: string | null;
  channel_title?: string | null;
  error?: string | null;
}

export interface TelegramTargetCreatePayload {
  workspace_id: number;
  title: string;
  bot_token: string;
  channel_ref: string;
}

export interface TelegramTargetUpdatePayload {
  title?: string;
  channel_ref?: string;
  bot_token?: string;
  is_active?: boolean;
}

// ── API-модуль (через apiClient — с токеном) ──────────────────────────
export const telegramTargetsApi = {
  async list(params: {
    workspace_id: number;
    only_active?: boolean;
  }): Promise<TelegramTargetOut[]> {
    const { data } = await apiClient.get<TelegramTargetOut[]>(
      "/telegram/targets",
      { params }
    );
    return data;
  },

  async validate(
    payload: TelegramTargetCreatePayload
  ): Promise<TelegramTargetValidateResult> {
    const { data } = await apiClient.post<TelegramTargetValidateResult>(
      "/telegram/targets/validate",
      payload
    );
    return data;
  },

  async create(
    payload: TelegramTargetCreatePayload
  ): Promise<TelegramTargetOut> {
    const { data } = await apiClient.post<TelegramTargetOut>(
      "/telegram/targets",
      payload
    );
    return data;
  },

  async update(
    id: number,
    workspace_id: number,
    payload: TelegramTargetUpdatePayload
  ): Promise<TelegramTargetOut> {
    const { data } = await apiClient.patch<TelegramTargetOut>(
      `/telegram/targets/${id}`,
      payload,
      { params: { workspace_id } }
    );
    return data;
  },

  async remove(id: number, workspace_id: number): Promise<void> {
    await apiClient.delete(`/telegram/targets/${id}`, {
      params: { workspace_id },
    });
  },
};
