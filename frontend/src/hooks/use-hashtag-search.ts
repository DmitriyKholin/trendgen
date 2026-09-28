"use client";

import { useQuery } from "@tanstack/react-query";
import {
  fetchHashtagLimit,
  fetchIgAccounts,
  type HashtagLimitResponse,
  type IgAccountLite,
} from "@/lib/api/instagram-hashtags";

export function useIgAccounts(workspaceId: number) {
  return useQuery<IgAccountLite[]>({
    queryKey: ["ig-accounts", workspaceId],
    queryFn: () => fetchIgAccounts(workspaceId),
    staleTime: 60_000,
  });
}

export function useHashtagLimit(accountId: number | null) {
  return useQuery<HashtagLimitResponse>({
    queryKey: ["ig-hashtag-limit", accountId],
    queryFn: () => fetchHashtagLimit(accountId as number),
    enabled: !!accountId,
    staleTime: 30_000,
  });
}
