"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  telegramTargetsApi,
  type TelegramTargetCreatePayload,
  type TelegramTargetUpdatePayload,
} from "@/lib/api/telegram-targets";
import { getWorkspaceId } from "@/lib/workspace";

const targetsKey = (workspaceId: number) =>
  ["telegram-targets", workspaceId] as const;

export function useTelegramTargets(onlyActive = false) {
  const workspaceId = getWorkspaceId();
  return useQuery({
    queryKey: targetsKey(workspaceId),
    queryFn: () =>
      telegramTargetsApi.list({
        workspace_id: workspaceId,
        only_active: onlyActive,
      }),
  });
}

export function useValidateTelegramTarget() {
  const workspaceId = getWorkspaceId();
  return useMutation({
    mutationFn: (
      payload: Omit<TelegramTargetCreatePayload, "workspace_id">
    ) =>
      telegramTargetsApi.validate({ ...payload, workspace_id: workspaceId }),
  });
}

export function useCreateTelegramTarget() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (
      payload: Omit<TelegramTargetCreatePayload, "workspace_id">
    ) =>
      telegramTargetsApi.create({ ...payload, workspace_id: workspaceId }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: targetsKey(workspaceId) });
    },
  });
}

export function useUpdateTelegramTarget() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: number;
      payload: TelegramTargetUpdatePayload;
    }) => telegramTargetsApi.update(id, workspaceId, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: targetsKey(workspaceId) });
    },
  });
}

export function useDeleteTelegramTarget() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      telegramTargetsApi.remove(id, workspaceId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: targetsKey(workspaceId) });
    },
  });
}
