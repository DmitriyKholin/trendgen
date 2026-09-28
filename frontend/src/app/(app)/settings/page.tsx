"use client";

import { useEffect, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, Bot, Save, CheckCircle2, Send, Trash2, PlugZap } from "lucide-react";

import { getWorkspaceId } from "@/lib/workspace";
import {
  getWorkspaceSettings,
  updateWorkspaceSettings,
  getAiUsage,
  type WorkspaceSettings,
} from "@/lib/api/workspace-settings";
import {
  getBrandProfiles,
  type BrandProfileOption,
} from "@/lib/api/brand-profiles";
import {
  useTelegramTargets,
  useValidateTelegramTarget,
  useCreateTelegramTarget,
  useDeleteTelegramTarget,
} from "@/hooks/use-telegram-targets";


// ==== Секция: Telegram-каналы (Ф10.1 автопостинг) ====
function TelegramTargetsSection() {
  const { data: targets = [], isLoading } = useTelegramTargets();
  const validateM = useValidateTelegramTarget();
  const createM = useCreateTelegramTarget();
  const deleteM = useDeleteTelegramTarget();

  const [title, setTitle] = useState("");
  const [botToken, setBotToken] = useState("");
  const [channelRef, setChannelRef] = useState("");
  const [checkResult, setCheckResult] = useState<{
    ok: boolean;
    text: string;
  } | null>(null);

  const resetForm = () => {
    setTitle("");
    setBotToken("");
    setChannelRef("");
    setCheckResult(null);
  };

  const handleValidate = async () => {
    setCheckResult(null);
    try {
      const res = await validateM.mutateAsync({
        title: title || "check",
        bot_token: botToken,
        channel_ref: channelRef,
      });
      if (res.ok) {
        setCheckResult({
          ok: true,
          text: `OK: @${res.bot_username ?? "bot"} → ${
            res.channel_title ?? channelRef
          }`,
        });
      } else {
        setCheckResult({ ok: false, text: res.error ?? "Проверка не прошла" });
      }
    } catch (e: any) {
      setCheckResult({
        ok: false,
        text:
          e?.response?.data?.detail ?? "Ошибка запроса проверки кредов",
      });
    }
  };

  const handleCreate = async () => {
    try {
      await createM.mutateAsync({
        title,
        bot_token: botToken,
        channel_ref: channelRef,
      });
      resetForm();
    } catch (e: any) {
      setCheckResult({
        ok: false,
        text: e?.response?.data?.detail ?? "Не удалось подключить канал",
      });
    }
  };

  const canSubmit =
    title.trim().length > 0 &&
    botToken.trim().length >= 20 &&
    channelRef.trim().length >= 2;

  return (
    <div className="rounded-xl border bg-card shadow-sm">
      <div className="flex items-center gap-3 border-b px-6 py-4">
        <Send className="h-6 w-6 text-primary" />
        <div>
          <h2 className="text-lg font-semibold">📣 Telegram-каналы</h2>
          <p className="text-sm text-muted-foreground">
            Подключите бота и канал для автопостинга готовых видео.
          </p>
        </div>
      </div>

      <div className="p-6 space-y-6">
        {/* Список подключённых */}
        <div className="space-y-3">
          {isLoading ? (
            <div className="flex items-center gap-2 text-muted-foreground text-sm">
              <Loader2 className="h-4 w-4 animate-spin" /> Загрузка каналов...
            </div>
          ) : targets.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Пока нет подключённых каналов.
            </p>
          ) : (
            targets.map((t) => (
              <div
                key={t.id}
                className="flex items-center justify-between rounded-lg border bg-background px-4 py-3"
              >
                <div className="min-w-0">
                  <div className="font-medium truncate">
                    {t.title}{" "}
                    {!t.is_active && (
                      <span className="text-xs text-muted-foreground">
                        (выключен)
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-muted-foreground truncate">
                    {t.channel_title ?? t.channel_ref}
                    {t.bot_username ? ` · @${t.bot_username}` : ""}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    if (confirm(`Удалить канал «${t.title}»?`)) {
                      deleteM.mutate(t.id);
                    }
                  }}
                  disabled={deleteM.isPending}
                  className="inline-flex items-center gap-1 rounded-md border px-3 py-1.5 text-sm text-red-600 hover:bg-red-50 dark:hover:bg-red-950 disabled:opacity-60"
                >
                  <Trash2 className="h-4 w-4" /> Удалить
                </button>
              </div>
            ))
          )}
        </div>

        {/* Форма подключения */}
        <div className="rounded-lg border border-dashed p-4 space-y-4">
          <div className="font-medium flex items-center gap-2">
            <PlugZap className="h-4 w-4 text-primary" /> Подключить новый канал
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium block">Название</label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Мой новостной канал"
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium block">
              Токен бота (@BotFather)
            </label>
            <input
              value={botToken}
              onChange={(e) => setBotToken(e.target.value)}
              placeholder="123456:ABC-DEF..."
              className="w-full rounded-md border bg-background px-3 py-2 text-sm font-mono"
            />
            <p className="text-xs text-muted-foreground">
              Токен шифруется на сервере и никогда не отображается обратно.
            </p>
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium block">Канал</label>
            <input
              value={channelRef}
              onChange={(e) => setChannelRef(e.target.value)}
              placeholder="@my_channel  или  -1001234567890"
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
            <p className="text-xs text-muted-foreground">
              Бот должен быть администратором канала.
            </p>
          </div>

          {checkResult && (
            <div
              className={`text-sm rounded-md px-3 py-2 ${
                checkResult.ok
                  ? "bg-green-50 text-green-700 dark:bg-green-950"
                  : "bg-red-50 text-red-700 dark:bg-red-950"
              }`}
            >
              {checkResult.text}
            </div>
          )}

          <div className="flex items-center gap-3 pt-1">
            <button
              type="button"
              onClick={handleValidate}
              disabled={!canSubmit || validateM.isPending}
              className="inline-flex items-center gap-2 rounded-md border px-4 py-2 text-sm font-medium hover:bg-muted disabled:opacity-60"
            >
              {validateM.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <CheckCircle2 className="h-4 w-4" />
              )}
              Проверить
            </button>
            <button
              type="button"
              onClick={handleCreate}
              disabled={!canSubmit || createM.isPending}
              className="inline-flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-60"
            >
              {createM.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
              Подключить
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  const workspaceId = getWorkspaceId();
  const qc = useQueryClient();

  // --- Загрузка настроек ---
  const { data: settings, isLoading } = useQuery({
    queryKey: ["workspace-settings", workspaceId],
    queryFn: () => getWorkspaceSettings(workspaceId),
    enabled: !!workspaceId,
  });

  // --- Загрузка брендов для селектора ---
  const { data: brands = [] } = useQuery<BrandProfileOption[]>({
    queryKey: ["brand-profiles", workspaceId],
    queryFn: () => getBrandProfiles(workspaceId),
    enabled: !!workspaceId,
  });

  // --- AI usage (дневной расход квот проекта) ---
  const { data: aiUsage } = useQuery({
    queryKey: ["ai-usage", workspaceId],
    queryFn: () => getAiUsage(workspaceId),
    enabled: !!workspaceId,
    refetchInterval: 60_000,
  });

  // --- Локальная форма ---
  const [form, setForm] = useState<WorkspaceSettings | null>(null);
  const [savedFlash, setSavedFlash] = useState(false);

  useEffect(() => {
    if (settings) setForm(settings);
  }, [settings]);

  const mutation = useMutation({
    mutationFn: (patch: Partial<WorkspaceSettings>) =>
      updateWorkspaceSettings(workspaceId, patch),
    onSuccess: (data) => {
      setForm(data);
      qc.setQueryData(["workspace-settings", workspaceId], data);
      setSavedFlash(true);
      setTimeout(() => setSavedFlash(false), 2000);
    },
  });

  if (isLoading || !form) {
    return (
      <div className="p-8 flex items-center gap-2 text-muted-foreground">
        <Loader2 className="h-5 w-5 animate-spin" />
        Загружаем настройки...
      </div>
    );
  }

  const handleSave = () => {
    mutation.mutate({
      auto_pipeline_enabled: form.auto_pipeline_enabled,
      auto_pipeline_threshold: form.auto_pipeline_threshold,
      auto_pipeline_brand_profile_id: form.auto_pipeline_brand_profile_id,
      auto_pipeline_max_videos: form.auto_pipeline_max_videos,
      auto_pipeline_ideas_per_video: form.auto_pipeline_ideas_per_video,
    });
  };

  return (
    <div className="p-8 max-w-3xl mx-auto space-y-8">
      <div>
        <h1 className="text-3xl font-bold text-gray-900 dark:text-white">
          Настройки
        </h1>
        <p className="mt-2 text-gray-500">
          Управление воркспейсом и авто-генерацией контента.
        </p>
      </div>

      {/* ==== Секция: Авто-pipeline ==== */}
      <div className="rounded-xl border bg-card shadow-sm">
        <div className="flex items-center gap-3 border-b px-6 py-4">
          <Bot className="h-6 w-6 text-primary" />
          <div>
            <h2 className="text-lg font-semibold">🤖 Авто-pipeline</h2>
            <p className="text-sm text-muted-foreground">
              Система сама берёт сильные ролики и генерирует под них сценарии.
            </p>
          </div>
        </div>

        <div className="p-6 space-y-6">
          {/* Вкл/выкл */}
          <label className="flex items-center justify-between cursor-pointer">
            <div>
              <div className="font-medium">Включить авто-обработку</div>
              <div className="text-sm text-muted-foreground">
                Ролики выше порога автоматически идут в генерацию.
              </div>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={form.auto_pipeline_enabled}
              onClick={() =>
                setForm({
                  ...form,
                  auto_pipeline_enabled: !form.auto_pipeline_enabled,
                })
              }
              className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
                form.auto_pipeline_enabled ? "bg-primary" : "bg-gray-300 dark:bg-gray-600"
              }`}
            >
              <span
                className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
                  form.auto_pipeline_enabled ? "translate-x-6" : "translate-x-1"
                }`}
              />
            </button>
          </label>

          {/* Порог trend_score */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="font-medium">Порог trend_score</label>
              <span className="text-sm font-semibold text-primary">
                {form.auto_pipeline_threshold.toFixed(0)}
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={100}
              step={1}
              value={form.auto_pipeline_threshold}
              onChange={(e) =>
                setForm({
                  ...form,
                  auto_pipeline_threshold: Number(e.target.value),
                })
              }
              className="w-full accent-primary"
            />
            <p className="text-xs text-muted-foreground">
              Ролики с trend_score выше этого значения считаются сильными и берутся
              в авто-обработку.
            </p>
          </div>

          {/* Бренд */}
          <div className="space-y-2">
            <label className="font-medium block">Бренд-профиль</label>
            <select
              value={form.auto_pipeline_brand_profile_id ?? ""}
              onChange={(e) =>
                setForm({
                  ...form,
                  auto_pipeline_brand_profile_id: e.target.value
                    ? Number(e.target.value)
                    : null,
                })
              }
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            >
              <option value="">— Первый доступный —</option>
              {brands.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
            <p className="text-xs text-muted-foreground">
              Под этот бренд генерируются авто-идеи. Если не выбран — берётся первый.
            </p>
          </div>

          {/* Кол-во роликов в день */}
          <div className="space-y-2">
            <label className="font-medium block">
              Роликов в день: {form.auto_pipeline_max_videos}
            </label>
            <input
              type="range"
              min={1}
              max={3}
              step={1}
              value={form.auto_pipeline_max_videos}
              onChange={(e) =>
                setForm({
                  ...form,
                  auto_pipeline_max_videos: Number(e.target.value),
                })
              }
              className="w-full accent-primary"
            />
            <p className="text-xs text-muted-foreground">
              Сколько разных роликов в день брать в авто-обработку (1–3).
            </p>
          </div>

          {/* Идей на ролик */}
          <div className="space-y-2">
            <label className="font-medium block">
              Идей на ролик: {form.auto_pipeline_ideas_per_video}
            </label>
            <input
              type="range"
              min={1}
              max={10}
              step={1}
              value={form.auto_pipeline_ideas_per_video}
              onChange={(e) =>
                setForm({
                  ...form,
                  auto_pipeline_ideas_per_video: Number(e.target.value),
                })
              }
              className="w-full accent-primary"
            />
            <p className="text-xs text-muted-foreground">
              Сколько сценариев генерировать на каждый ролик (1–10).
            </p>
          </div>

          {/* AI usage (если есть) */}
          {aiUsage && (
            <div className="rounded-lg bg-muted/50 p-4 text-sm">
              <div className="font-medium mb-2">Дневной расход AI (проект)</div>
              <div className="grid grid-cols-3 gap-3 text-center">
                {Object.entries(aiUsage).map(([key, val]) => {
                  const obj =
                    typeof val === "object" && val !== null ? val : null;
                  const used = obj?.used ?? (typeof val === "number" ? val : 0);
                  const limit = obj?.limit;
                  return (
                    <div key={key} className="rounded-md bg-background p-2">
                      <div className="text-xs uppercase text-muted-foreground">
                        {key}
                      </div>
                      <div className="font-semibold">
                        {used}
                        {limit != null ? ` / ${limit}` : ""}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Сохранить */}
          <div className="flex items-center gap-3 pt-2">
            <button
              onClick={handleSave}
              disabled={mutation.isPending}
              className="inline-flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-60"
            >
              {mutation.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Save className="h-4 w-4" />
              )}
              Сохранить
            </button>
            {savedFlash && (
              <span className="inline-flex items-center gap-1 text-sm text-green-600">
                <CheckCircle2 className="h-4 w-4" /> Сохранено
              </span>
            )}
            {mutation.isError && (
              <span className="text-sm text-red-600">
                Ошибка сохранения. Проверьте бренд/значения.
              </span>
            )}
          </div>
        </div>
      </div>

      <TelegramTargetsSection />
    </div>
  );
}
