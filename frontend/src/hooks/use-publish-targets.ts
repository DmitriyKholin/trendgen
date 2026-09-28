"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  publishApi,
  type PublishPlatform,
  type PublishTarget,
} from "@/lib/api/publish";
import { getWorkspaceId } from "@/lib/workspace";

/**
 * Таргеты публикации воркспейса, опционально отфильтрованные по платформе.
 * enabled — чтобы не дёргать запрос, пока шит закрыт / платформа неизвестна.
 */
export function usePublishTargets(
  platform?: PublishPlatform,
  opts?: { enabled?: boolean; onlyActive?: boolean }
) {
  const workspaceId = getWorkspaceId();
  return useQuery({
    queryKey: [
      "publish-targets",
      workspaceId,
      platform ?? "all",
      opts?.onlyActive ?? true,
    ],
    queryFn: () =>
      publishApi.listTargets({
        workspace_id: workspaceId,
        platform,
        only_active: opts?.onlyActive ?? true,
      }),
    enabled: opts?.enabled ?? true,
  });
}

/** Сгруппированные по платформам цели (Ф6.2). */
export type GroupedTargets = Record<PublishPlatform, PublishTarget[]>;

const EMPTY_GROUPS: GroupedTargets = {
  telegram: [],
  youtube: [],
  instagram: [],
};

/**
 * Ф6.2: ВСЕ цели воркспейса (без фильтра по платформе) + группировка.
 * Возвращает и плоский список, и объект { telegram, youtube, instagram },
 * и множество платформ, у которых есть хотя бы один АКТИВНЫЙ аккаунт —
 * для гейтов селектора платформы в шите (6.3/6.5).
 */
export function usePublishTargetsGrouped(opts?: {
  enabled?: boolean;
  onlyActive?: boolean;
}) {
  const workspaceId = getWorkspaceId();
  const onlyActive = opts?.onlyActive ?? true;

  const query = useQuery({
    queryKey: ["publish-targets", workspaceId, "all", onlyActive],
    queryFn: () =>
      publishApi.listTargets({
        workspace_id: workspaceId,
        only_active: onlyActive,
      }),
    enabled: opts?.enabled ?? true,
  });

  const targets = useMemo<PublishTarget[]>(
    () => query.data ?? [],
    [query.data]
  );

  const grouped = useMemo<GroupedTargets>(() => {
    const g: GroupedTargets = {
      telegram: [],
      youtube: [],
      instagram: [],
    };
    for (const t of targets) {
      if (g[t.platform]) g[t.platform].push(t);
    }
    return g;
  }, [targets]);

  // платформы, где есть хотя бы один активный аккаунт (для гейтов UI)
  const availablePlatforms = useMemo<Set<PublishPlatform>>(() => {
    const s = new Set<PublishPlatform>();
    for (const t of targets) {
      if (t.is_active) s.add(t.platform);
    }
    return s;
  }, [targets]);

  return {
    ...query,
    targets,
    grouped: grouped ?? EMPTY_GROUPS,
    availablePlatforms,
  };
}
