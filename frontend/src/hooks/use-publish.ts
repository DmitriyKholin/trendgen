"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  publishApi,
  type PublishCreatePayload,
} from "@/lib/api/publish";
import { getWorkspaceId } from "@/lib/workspace";

const publishJobKey = (workspaceId: number, jobId: number) =>
  ["publish-job", workspaceId, jobId] as const;

const TERMINAL: string[] = ["published", "failed", "needs_review"];

export function useCreatePublish() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: PublishCreatePayload) =>
      publishApi.create(payload, workspaceId),
    onSuccess: (job) => {
      // сразу кладём в кэш, чтобы поллинг подхватил стартовый статус
      qc.setQueryData(publishJobKey(workspaceId, job.id), job);
    },
  });
}

// Поллинг статуса publish-job, пока не терминальный. enabled управляет запуском.
export function usePublishJob(jobId: number | null) {
  const workspaceId = getWorkspaceId();
  return useQuery({
    queryKey: publishJobKey(workspaceId, jobId ?? -1),
    queryFn: () => publishApi.getJob(jobId as number, workspaceId),
    enabled: jobId != null,
    refetchInterval: (query) => {
      const st = (query.state.data as { status?: string } | undefined)?.status;
      if (st && TERMINAL.includes(st)) return false;
      return 2500;
    },
  });
}
