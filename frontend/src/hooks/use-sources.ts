"use client";

import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  sourcesApi,
  type SourceCreatePayload,
  type SourceStatus,
} from "@/lib/api/sources";
import { getWorkspaceId } from "@/lib/workspace";

const sourcesKey = (workspaceId: number) => ["sources", workspaceId] as const;
const sourceVideosKey = (sourceId: number) =>
  ["source-videos", sourceId] as const;

const VIDEOS_PAGE_SIZE = 12;

export function useSources() {
  const workspaceId = getWorkspaceId();
  return useQuery({
    queryKey: sourcesKey(workspaceId),
    queryFn: () => sourcesApi.list({ workspace_id: workspaceId }),
  });
}

export function useCreateSource() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: Omit<SourceCreatePayload, "workspace_id">) =>
      sourcesApi.create({ ...payload, workspace_id: workspaceId }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: sourcesKey(workspaceId) });
    },
  });
}

export function useToggleSource() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, status }: { id: number; status: SourceStatus }) =>
      sourcesApi.setStatus(id, status),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: sourcesKey(workspaceId) });
    },
  });
}

export function useDeleteSource() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => sourcesApi.remove(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: sourcesKey(workspaceId) });
    },
  });
}

// ── Ролики источника (с пагинацией «Показать ещё») ────────────────────
export function useSourceVideos(sourceId: number, enabled: boolean) {
  return useInfiniteQuery({
    queryKey: sourceVideosKey(sourceId),
    initialPageParam: 0,
    queryFn: ({ pageParam }) =>
      sourcesApi.videos(sourceId, {
        limit: VIDEOS_PAGE_SIZE,
        offset: pageParam as number,
      }),
    getNextPageParam: (lastPage) => {
      const nextOffset = lastPage.offset + lastPage.items.length;
      return nextOffset < lastPage.total ? nextOffset : undefined;
    },
    enabled,
  });
}

// ── Синхронизировать сейчас ───────────────────────────────────────────
export function useSyncSource() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      limit,
      background,
    }: {
      id: number;
      limit?: number;
      background?: boolean;
    }) => sourcesApi.sync(id, limit ?? 10, background ?? false),
    onSuccess: (_data, vars) => {
      qc.invalidateQueries({ queryKey: sourcesKey(workspaceId) });
      qc.invalidateQueries({ queryKey: sourceVideosKey(vars.id) });
    },
  });
}
