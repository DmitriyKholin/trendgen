"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { contentPlanApi, ContentPlanItemSchedule } from "@/lib/api/content-plan";
import { getWorkspaceId } from "@/lib/workspace";

export function useScheduleItem() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();

  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: ContentPlanItemSchedule }) =>
      contentPlanApi.scheduleItem(id, workspaceId, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["contentPlan"] });
    },
  });
}

export function useCancelScheduleItem() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();

  return useMutation({
    mutationFn: (id: number) =>
      contentPlanApi.cancelScheduleItem(id, workspaceId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["contentPlan"] });
    },
  });
}
