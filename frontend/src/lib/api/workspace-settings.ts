import { apiClient } from "@/lib/api";

// ---- Типы (контракт бэкенда: schemas/workspace_settings.py) ----

export interface WorkspaceSettings {
  workspace_id: number;
  auto_pipeline_enabled: boolean;
  auto_pipeline_threshold: number; // 0..100
  auto_pipeline_brand_profile_id: number | null;
  auto_pipeline_max_videos: number; // 1..3
  auto_pipeline_ideas_per_video: number; // 1..10
}

export interface WorkspaceSettingsUpdate {
  auto_pipeline_enabled?: boolean;
  auto_pipeline_threshold?: number;
  auto_pipeline_brand_profile_id?: number | null;
  auto_pipeline_max_videos?: number;
  auto_pipeline_ideas_per_video?: number;
}

// Глобальный дневной расход AI-квот проекта (services/ai_quota.py).
// Точная форма зависит от ai_usage(); держим гибкий тип.
export type AiUsage = Record<
  string,
  { used?: number; limit?: number; remaining?: number } | number | undefined
>;

// ---- API ----

export async function getWorkspaceSettings(
  workspaceId: number
): Promise<WorkspaceSettings> {
  const res = await apiClient.get<WorkspaceSettings>(
    `/workspaces/${workspaceId}/settings`
  );
  return res.data;
}

export async function updateWorkspaceSettings(
  workspaceId: number,
  body: WorkspaceSettingsUpdate
): Promise<WorkspaceSettings> {
  const res = await apiClient.patch<WorkspaceSettings>(
    `/workspaces/${workspaceId}/settings`,
    body
  );
  return res.data;
}

export async function getAiUsage(workspaceId: number): Promise<AiUsage> {
  const res = await apiClient.get<AiUsage>(
    `/workspaces/${workspaceId}/ai-usage`
  );
  return res.data;
}
