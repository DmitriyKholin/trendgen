import { apiClient } from "@/lib/api";

// Лёгкий тип для селекторов (полный тип брендов живёт в brands.ts).
export interface BrandProfileOption {
  id: number;
  name: string;
  workspace_id: number;
}

// Получить бренды воркспейса через авторизованный apiClient.
// Бэкенд может отдавать либо массив, либо { items: [...] } — обрабатываем оба.
export async function getBrandProfiles(
  workspaceId: number
): Promise<BrandProfileOption[]> {
  const res = await apiClient.get(`/brands`, {
    params: { workspace_id: workspaceId },
  });
  const data = res.data;
  const list = Array.isArray(data) ? data : data?.items ?? [];
  return list as BrandProfileOption[];
}
