"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  videoApi,
  TERMINAL_STATUSES,
  type RenderPayload,
  type UpdateScenesPayload,
  type BatchItem,
  type VideoJob,
} from "@/lib/api/video";
import { getWorkspaceId } from "@/lib/workspace";

// ── queryKeys ─────────────────────────────────────────────────────────
const jobsKey = (workspaceId: number, status?: string) =>
  ["video-jobs", workspaceId, status ?? "all"] as const;
const metaKey = ["video-meta"] as const;

// ══════════════════════════════════════════════════════════════════════
//  Мета-справочники (formats/styles/voices/music) — для селектов формы.
//  Кешируем надолго (staleTime большой) — они статичны.
// ══════════════════════════════════════════════════════════════════════
export function useVideoMeta() {
  return useQuery({
    queryKey: metaKey,
    queryFn: async () => {
      const [formats, styles, voices, music] = await Promise.all([
        videoApi.formats(),
        videoApi.styles(),
        videoApi.voices(),
        videoApi.music(),
      ]);
      return { formats, styles, voices, music };
    },
    staleTime: 1000 * 60 * 30, // 30 мин — справочники редко меняются
  });
}

// ══════════════════════════════════════════════════════════════════════
//  Список джоб + АВТОПОЛЛИНГ пока есть незавершённые.
//  refetchInterval: 3с если есть queued/processing/... , иначе off.
// ══════════════════════════════════════════════════════════════════════
export function useVideoJobs(status?: string) {
  const workspaceId = getWorkspaceId();
  return useQuery({
    queryKey: jobsKey(workspaceId, status),
    queryFn: () =>
      videoApi.listJobs({ workspace_id: workspaceId, status, limit: 100 }),
    refetchInterval: (query) => {
      const jobs = query.state.data as VideoJob[] | undefined;
      const hasActive = jobs?.some(
        (j) => !TERMINAL_STATUSES.includes(j.status as never)
      );
      return hasActive ? 3000 : false;
    },
  });
}

// ── Одна джоба (детальный поллинг, напр. на странице просмотра) ────────
export function useVideoJob(jobId: number | null) {
  const workspaceId = getWorkspaceId();
  return useQuery({
    queryKey: ["video-job", workspaceId, jobId],
    queryFn: () => videoApi.getJob(jobId as number, workspaceId),
    enabled: jobId != null,
    refetchInterval: (query) => {
      const job = query.state.data as VideoJob | undefined;
      if (!job) return 2000;
      return TERMINAL_STATUSES.includes(job.status as never) ? false : 2000;
    },
  });
}

// ══════════════════════════════════════════════════════════════════════
//  Мутации
// ══════════════════════════════════════════════════════════════════════

// POST /script — создать джобу + сгенерить сцены (превью)
export function useCreateScript() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: RenderPayload) =>
      videoApi.createScript(payload, workspaceId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["video-jobs", workspaceId] });
    },
  });
}

// PATCH /jobs/{id}/scenes — правка сцен до рендера
export function useUpdateScenes() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      jobId,
      payload,
    }: {
      jobId: number;
      payload: UpdateScenesPayload;
    }) => videoApi.updateScenes(jobId, payload, workspaceId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["video-jobs", workspaceId] });
    },
  });
}

// POST /render — запустить рендер (job_id ИЛИ topic+format)
export function useRender() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: RenderPayload) =>
      videoApi.render(payload, workspaceId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["video-jobs", workspaceId] });
    },
  });
}

// POST /render/batch — пакет N роликов (1..20)
export function useRenderBatch() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (items: BatchItem[]) =>
      videoApi.renderBatch(items, workspaceId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["video-jobs", workspaceId] });
    },
  });
}

// DELETE /jobs/{id}
export function useDeleteJob() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (jobId: number) => videoApi.deleteJob(jobId, workspaceId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["video-jobs", workspaceId] });
    },
  });
}
