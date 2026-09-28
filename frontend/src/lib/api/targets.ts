/**
 * Ф6.1: модуль консолидирован в lib/api/publish.ts.
 * Здесь — тонкий ре-экспорт для обратной совместимости со старыми импортами
 * (targetsApi / PublishTargetDTO / TargetPlatform). Новый код импортирует из publish.ts.
 */
import { publishApi, type PublishTarget, type PublishPlatform } from "@/lib/api/publish";

export type TargetPlatform = PublishPlatform;

/** @deprecated используйте PublishTarget из lib/api/publish.ts */
export type PublishTargetDTO = PublishTarget;

/** @deprecated используйте publishApi.listTargets из lib/api/publish.ts */
export const targetsApi = {
  list(params: {
    workspace_id: number;
    platform?: TargetPlatform;
    only_active?: boolean;
  }): Promise<PublishTarget[]> {
    return publishApi.listTargets(params);
  },
};
