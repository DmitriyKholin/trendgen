"use client";

import { useState } from "react";
import { AddTrendForm } from "@/components/forms/add-trend-form";
import { TrendsRadar } from "@/components/trends/trends-radar";
import { ChevronDown, ChevronUp, Loader2 } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api";
import { getWorkspaceId } from "@/lib/workspace";
import { TrendCard, type TrendListItem } from "@/components/trends/trend-card";

function LatestTrend() {
  const { data, isLoading } = useQuery({
    queryKey: ["trends", { latest: true }],
    queryFn: async () => {
      const res = await apiClient.get<{ items: TrendListItem[] }>("/trends", {
        params: {
          workspace_id: getWorkspaceId(),
          limit: 1,
          offset: 0,
          sort_by: "created_at",
          sort_order: "desc",
        },
      });
      return res.data;
    },
  });

  if (isLoading) {
    return (
      <div className="h-full rounded-xl border bg-card p-6 shadow-sm flex flex-col items-center justify-center text-muted-foreground min-h-[300px]">
        <Loader2 className="h-6 w-6 animate-spin mb-2" />
        <p className="text-sm">Загружаем последний тренд...</p>
      </div>
    );
  }

  const latest = data?.items?.[0];

  if (!latest) {
    return (
      <div className="h-full rounded-xl border border-dashed bg-transparent p-6 flex flex-col items-center justify-center text-muted-foreground min-h-[300px]">
        <p className="font-medium">Нет добавленных роликов</p>
        <p className="text-sm mt-1 text-center">Добавьте свой первый тренд через форму слева.</p>
      </div>
    );
  }

  return (
    <div className="h-full flex flex-col">
      <h3 className="text-sm font-semibold mb-3 text-muted-foreground uppercase">Недавно добавленный</h3>
      <div className="flex-1">
        <TrendCard t={latest} />
      </div>
    </div>
  );
}

export default function Page() {
  const [showBank, setShowBank] = useState(false);

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-10">
      <div>
        <h1 className="text-3xl font-bold text-gray-900 dark:text-white">Тренд-радар</h1>
        <p className="mt-2 text-gray-500">
          Все найденные ролики в одном месте: метрики, статус пайплайна, hook и тема.
        </p>
      </div>

      {/* Верхний блок: Форма (слева) и Последний тренд (справа) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 items-stretch">
        <AddTrendForm />
        <LatestTrend />
      </div>

      <div className="border-t pt-8">
        <button
          onClick={() => setShowBank(!showBank)}
          className="flex items-center justify-center gap-2 w-full max-w-md mx-auto px-6 py-3 rounded-xl bg-secondary text-secondary-foreground hover:bg-secondary/80 transition-colors font-medium shadow-sm"
        >
          {showBank ? "Скрыть банк трендов" : "Открыть Банк Трендов"}
          {showBank ? <ChevronUp className="w-5 h-5" /> : <ChevronDown className="w-5 h-5" />}
        </button>

        {showBank && (
          <div className="mt-8 animate-in fade-in slide-in-from-top-4 duration-500">
            <TrendsRadar />
          </div>
        )}
      </div>
    </div>
  );
}