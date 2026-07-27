"use client";

import { useCallback, useEffect, useState } from "react";
import { apiClient } from "@/lib/api";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";

type StructurePart = {
  part?: string;
  seconds?: string;
  purpose?: string;
  quote?: string;
};

export type ViralAnalysis = {
  id: number;
  trend_item_id: number;
  status: string;
  error_message?: string | null;
  hook?: string | null;
  topic?: string | null;
  format_type?: string | null;
  structure?: StructurePart[] | null;
  emotional_triggers?: string[] | null;
  retention_mechanics?: string[] | null;
  viral_mechanism?: Record<string, unknown> | null;
  risks?: string[] | null;
  summary?: string | null;
};

type Props = { trendId: number | string };

function Badge({ children, tone = "slate" }: { children: React.ReactNode; tone?: "green" | "yellow" | "red" | "blue" | "slate" }) {
  const map = {
    green: "bg-emerald-500/15 text-emerald-600 border-emerald-500/30 dark:text-emerald-300",
    yellow: "bg-amber-500/15 text-amber-600 border-amber-500/30 dark:text-amber-200",
    red: "bg-rose-500/15 text-rose-600 border-rose-500/30 dark:text-rose-300",
    blue: "bg-sky-500/15 text-sky-600 border-sky-500/30 dark:text-sky-300",
    slate: "bg-muted text-muted-foreground border-border",
  } as const;
  return <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs ${map[tone]}`}>{children}</span>;
}

function RiskBadge({ text }: { text: string }) {
  const lower = text.toLowerCase();
  let tone: "green" | "yellow" | "red" | "slate" = "slate";
  if (lower.includes("высок") || lower.includes("сложн") || lower.includes("база")) tone = "red";
  else if (lower.includes("средн") || lower.includes("может")) tone = "yellow";
  else if (lower.includes("низк") || lower.includes("легк") || lower.includes("прост")) tone = "green";
  return <Badge tone={tone}>{text}</Badge>;
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <h4 className="text-sm font-semibold tracking-wide text-muted-foreground uppercase text-[11px]">{title}</h4>
      <div className="text-sm">{children}</div>
    </div>
  );
}

function ChipList({ items }: { items?: string[] | null }) {
  if (!items?.length) return <span className="text-muted-foreground">—</span>;
  return (
    <div className="flex flex-wrap gap-2">
      {items.map((x, i) => (
        <span key={i} className="rounded-lg border bg-muted/50 px-2 py-1 text-xs">
          {x}
        </span>
      ))}
    </div>
  );
}

export default function ViralAnalysisCard({ trendId }: Props) {
  const [data, setData] = useState<ViralAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.get(`/trends/${trendId}/analysis`);
      setData(res.data);
    } catch (e: any) {
      if (e?.response?.status === 404) {
        setData(null);
        setError(null);
      } else {
        const detail = e?.response?.data?.detail;
        setError(typeof detail === "string" ? detail : e?.message || "Ошибка загрузки");
        setData(null);
      }
    } finally {
      setLoading(false);
    }
  }, [trendId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!data) return;
    if (!["queued", "pending", "processing", "running"].includes(data.status)) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [data?.status, load]);

  const runAnalyze = async () => {
    setRunning(true);
    setError(null);
    try {
      await apiClient.post(`/trends/${trendId}/analyze`);
      await load();
    } catch (e: any) {
      const detail = e?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : e?.message || "Не удалось запустить");
    } finally {
      setRunning(false);
    }
  };

  const STATUS_RU: Record<string, string> = {
    completed: "Готово", pending: "Ожидает", failed: "Ошибка", processing: "В процессе"
  };

  const statusTone = data?.status === "completed" ? "green" : data?.status === "failed" ? "red" : data ? "yellow" : "slate";
  const vm = (data?.viral_mechanism || {}) as Record<string, any>;

  return (
    <div className="bg-card rounded-xl border shadow-sm p-6 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-lg font-semibold">Разбор вирусности</h3>
          <p className="text-xs text-muted-foreground mt-1">Хук, структура, удержание, механика</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {data && <Badge tone={statusTone}>{STATUS_RU[data.status] || data.status}</Badge>}
          <Button type="button" onClick={runAnalyze} disabled={running} variant="default" size="sm">
            {running ? "Запуск…" : data ? "Перезапустить анализ" : "Запустить анализ"}
          </Button>
        </div>
      </div>

      {loading && <div className="text-sm text-muted-foreground">Загрузка…</div>}

      {!loading && error && (
        <div className="rounded-lg border border-red-300 bg-red-50 dark:bg-red-950/30 px-3 py-2 text-sm text-red-700 dark:text-red-300">
          {error}
        </div>
      )}

      {!loading && !data && !error && (
        <div className="border border-dashed rounded-xl p-8 text-center text-sm text-muted-foreground">
          Анализ ещё не запускался. Требуется транскрипт видео. Нажмите «Запустить анализ».
        </div>
      )}

      {!loading && data?.status === "failed" && (
        <div className="rounded-lg border border-red-300 bg-red-50 dark:bg-red-950/30 px-3 py-2 text-sm text-red-700 dark:text-red-300">
          {data.error_message || "Анализ завершился с ошибкой"}
        </div>
      )}

      {!loading && data && !["completed", "failed"].includes(data.status) && (
        <div className="flex items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 dark:bg-amber-950/30 px-4 py-3 text-sm">
          <Loader2 className="w-4 h-4 animate-spin text-amber-600" />
          ИИ анализирует ролик, ждём результат...
        </div>
      )}

      {!loading && data?.status === "completed" && (
        <div className="grid gap-6 mt-4">

          <Section title="Суть ролика (Кратко)">
            <p className="leading-relaxed text-foreground bg-muted/30 p-3 rounded-lg border">{data.summary || "—"}</p>
          </Section>

          <div className="grid gap-4 md:grid-cols-2">
            <Section title="Формат и Тема">
              <div className="font-medium text-lg mb-2">{data.topic || "—"}</div>
              {data.format_type && <Badge tone="blue">{data.format_type}</Badge>}
            </Section>
            <Section title="Главный Хук">
              <div className="rounded-lg border border-primary/20 bg-primary/5 p-3 leading-relaxed font-medium">
                {data.hook || "—"}
              </div>
            </Section>
          </div>

          <Section title="Структура (Посекундно)">
            <div className="space-y-2">
              {(data.structure || []).map((s, i) => (
                <div key={i} className="rounded-lg border px-3 py-2 bg-card hover:bg-muted/50 transition-colors">
                  <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                    <Badge>{s.part || `Блок ${i + 1}`}</Badge>
                    {s.seconds && <span className="font-mono bg-muted px-1 rounded">{s.seconds}</span>}
                    {s.purpose && <span className="text-foreground/70">· {s.purpose}</span>}
                  </div>
                  {s.quote && <div className="mt-2 text-sm italic border-l-2 pl-2 border-primary/30">«{s.quote}»</div>}
                </div>
              ))}
              {!data.structure?.length && <span className="text-muted-foreground">—</span>}
            </div>
          </Section>

          <div className="grid gap-4 md:grid-cols-2">
            <Section title="Эмоциональные триггеры">
              <ChipList items={data.emotional_triggers} />
            </Section>
            <Section title="Механики удержания">
              <ChipList items={data.retention_mechanics} />
            </Section>
          </div>

          <Section title="Анализ вирусности (Почему это работает)">
            <div className="bg-muted/20 border rounded-xl p-4">
              <ul className="list-disc space-y-2 pl-5 text-sm text-foreground/90">
                {(vm.why_it_works || []).map((x: string, i: number) => (
                  <li key={i}>{x}</li>
                ))}
              </ul>
              <div className="mt-4 pt-3 border-t grid gap-3 text-sm md:grid-cols-2">
                {vm.target_audience && (
                  <div><span className="text-muted-foreground block text-xs mb-1">Целевая аудитория:</span><span className="font-medium">{String(vm.target_audience)}</span></div>
                )}
                {vm.pain_or_desire && (
                  <div><span className="text-muted-foreground block text-xs mb-1">Закрываемая боль/желание:</span><span className="font-medium">{String(vm.pain_or_desire)}</span></div>
                )}
              </div>
            </div>
          </Section>

          <Section title="Риски копирования">
            <div className="flex flex-wrap gap-2">
              {data.risks?.map((r, i) => <RiskBadge key={i} text={r} />)}
              {!data.risks?.length && <span className="text-muted-foreground">—</span>}
            </div>
          </Section>

        </div>
      )}
    </div>
  );
}
