import { apiClient } from "@/lib/api";

export type HashtagEdge = "top_media" | "recent_media";

export type HashtagMediaItem = {
  ig_media_id: string;
  caption?: string | null;
  media_type?: string | null;
  permalink?: string | null;
  media_url?: string | null;
  like_count?: number | null;
  comments_count?: number | null;
  published_at?: string | null;
};

export type HashtagLimitInfo = {
  limit: number;
  used: number;
  remaining: number;
  window_days: number;
  reset_at?: number | null; // unix-ts
};

export type HashtagSearchResponse = {
  hashtag: string;
  hashtag_id?: string | null;
  edge: HashtagEdge;
  items: HashtagMediaItem[];
  paging_after?: string | null;
  was_cached_tag: boolean;
  limit_info?: HashtagLimitInfo | null;
  message: string;
};

export type HashtagLimitResponse = {
  account_id: number;
  ig_user_id: string;
  limit_info: HashtagLimitInfo;
};

export type IgAccountLite = {
  id: number;
  ig_user_id: string;
  username?: string | null;
  profile_picture_url?: string | null;
  is_active: boolean;
};

/** Список подключённых IG-аккаунтов воркспейса. */
export async function fetchIgAccounts(
  workspaceId: number
): Promise<IgAccountLite[]> {
  const res = await apiClient.get<IgAccountLite[]>("/instagram/accounts", {
    params: { workspace_id: workspaceId },
  });
  return Array.isArray(res.data) ? res.data : [];
}

/** Текущий статус лимита хэштегов (30/7дней). */
export async function fetchHashtagLimit(
  accountId: number
): Promise<HashtagLimitResponse> {
  const res = await apiClient.get<HashtagLimitResponse>(
    `/instagram/accounts/${accountId}/hashtag-limit`
  );
  return res.data;
}

/** Поиск медиа по хэштегу. */
export async function searchHashtag(params: {
  accountId: number;
  hashtag: string;
  edge?: HashtagEdge;
  limit?: number;
  after?: string | null;
}): Promise<HashtagSearchResponse> {
  const { accountId, hashtag, edge = "top_media", limit = 25, after } = params;
  const res = await apiClient.get<HashtagSearchResponse>(
    `/instagram/accounts/${accountId}/hashtag-search`,
    {
      params: {
        hashtag,
        edge,
        limit,
        ...(after ? { after } : {}),
      },
    }
  );
  return res.data;
}
