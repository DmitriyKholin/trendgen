"use client";

import React, { useState, useEffect, useMemo, useRef } from "react";
import {
  Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription,
} from "@/components/ui/sheet";
import { ContentPlanItem, contentPlanApi } from "@/lib/api/content-plan";
import {
  type PublishPlatform,
  type PublishExtra,
} from "@/lib/api/publish";
import { getWorkspaceId } from "@/lib/workspace";
import { useCreatePublish } from "@/hooks/use-publish";
import { useScheduleItem, useCancelScheduleItem } from "@/hooks/use-content-plan";
import { usePublishTargetsGrouped } from "@/hooks/use-publish-targets";
import {
  Send, Calendar, Loader2, XCircle, AlertTriangle,
  MessageCircle, Play, Camera, X, ExternalLink, CheckCircle2,
} from "lucide-react";

/** Внешний источник публикации, когда нет пункта контент-плана (напр. из видеофабрики). */
export interface PublishSource {
  title: string;
  media_asset_id?: number | null;
  media_path?: string | null;
  platform?: string;   // предпочтительная платформа (напр. "telegram")
  caption?: string;
}

interface Props {
  item?: ContentPlanItem | null;
  /** Альтернатива item: публикация «сырого» ролика. «Запланировать» создаст пункт контент-плана. */
  source?: PublishSource | null;
  isOpen: boolean;
  onClose: () => void;
}

const ALL_PLATFORMS: PublishPlatform[] = ["telegram", "youtube", "instagram"];

const PLATFORM_META: Record<
  PublishPlatform,
  { label: string; Icon: React.ElementType; connectHref: string }
> = {
  telegram: { label: "Telegram", Icon: MessageCircle, connectHref: "/settings" },
  youtube: { label: "YouTube", Icon: Play, connectHref: "/youtube" },
  instagram: { label: "Instagram", Icon: Camera, connectHref: "/instagram" },
};

// платформы, которым обязателен медиафайл
const REQUIRES_MEDIA: Record<PublishPlatform, boolean> = {
  telegram: false,
  youtube: true,
  instagram: true,
};

// ── Лёгкий chips-input (теги/хэштеги) без внешних зависимостей ────────
function ChipsInput({
  value, onChange, placeholder, disabled,
}: {
  value: string[];
  onChange: (next: string[]) => void;
  placeholder?: string;
  disabled?: boolean;
}) {
  const [draft, setDraft] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const commit = (raw: string) => {
    const parts = raw.split(",").map((s) => s.trim()).filter(Boolean);
    if (!parts.length) return;
    const set = new Set(value);
    parts.forEach((p) => set.add(p.replace(/^#/, "")));
    onChange(Array.from(set));
    setDraft("");
  };

  return (
    <div
      className={`flex flex-wrap gap-1.5 rounded-md border border-gray-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-2 py-2 text-sm ${disabled ? "opacity-50" : ""}`}
      onClick={() => inputRef.current?.focus()}
    >
      {value.map((tag) => (
        <span
          key={tag}
          className="inline-flex items-center gap-1 rounded bg-indigo-100 dark:bg-indigo-500/20 px-2 py-0.5 text-xs text-indigo-700 dark:text-indigo-300"
        >
          #{tag}
          {!disabled && (
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); onChange(value.filter((t) => t !== tag)); }}
              className="hover:text-red-500"
            >
              <X className="w-3 h-3" />
            </button>
          )}
        </span>
      ))}
      <input
        ref={inputRef}
        value={draft}
        disabled={disabled}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === ",") { e.preventDefault(); commit(draft); }
          if (e.key === "Backspace" && !draft && value.length) {
            onChange(value.slice(0, -1));
          }
        }}
        onBlur={() => commit(draft)}
        placeholder={value.length ? "" : (placeholder || "Введите и Enter")}
        className="flex-1 min-w-[80px] bg-transparent outline-none disabled:cursor-not-allowed"
      />
    </div>
  );
}

export function PublishActionSheet({ item, source, isOpen, onClose }: Props) {
  const workspaceId = getWorkspaceId();

  // все цели воркспейса, сгруппированные по платформам (только активные)
  const {
    grouped, availablePlatforms, isLoading: isLoadingTargets,
  } = usePublishTargetsGrouped({ enabled: isOpen, onlyActive: true });

  const hasMedia = !!(item?.media_asset_id ?? source?.media_asset_id);

  // ── состояние по каждой платформе: включена ли + выбранный канал ──
  const [enabled, setEnabled] = useState<Record<PublishPlatform, boolean>>({
    telegram: false, youtube: false, instagram: false,
  });
  const [targetByPlatform, setTargetByPlatform] = useState<
    Record<PublishPlatform, number | "">
  >({ telegram: "", youtube: "", instagram: "" });

  // ── общие/платформенные поля ──
  const [caption, setCaption] = useState("");
  const [ytTitle, setYtTitle] = useState("");
  const [ytTags, setYtTags] = useState<string[]>([]);
  const [ytPrivacy, setYtPrivacy] = useState<"private" | "unlisted" | "public">("private");
  const [igHashtags, setIgHashtags] = useState<string[]>([]);
  const [igShareToFeed, setIgShareToFeed] = useState(true);
  const [scheduleTime, setScheduleTime] = useState("");

  const [pubResults, setPubResults] = useState<
    { platform: PublishPlatform; ok: boolean; msg?: string; url?: string | null }[]
  >([]);

  const publishMutation = useCreatePublish();
  const scheduleMutation = useScheduleItem();
  const cancelScheduleMutation = useCancelScheduleItem();

  // ── инициализация при открытии ──
  useEffect(() => {
    if ((!item && !source) || !isOpen) return;

    setCaption(item?.notes ?? source?.caption ?? "");
    setYtTitle(item?.title ?? source?.title ?? "");

    // время
    if (item?.scheduled_at) {
      const d = new Date(item.scheduled_at);
      d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
      setScheduleTime(d.toISOString().slice(0, 16));
    } else {
      setScheduleTime("");
    }

    // publish_extra (если пункт уже планировался)
    const ex = (item?.publish_extra || {}) as Record<string, unknown>;
    setYtPrivacy(
      (typeof ex.privacy_status === "string" ? ex.privacy_status : "private") as
        | "private" | "unlisted" | "public"
    );
    setYtTags(Array.isArray(ex.tags) ? (ex.tags as string[]) : []);
    setIgHashtags(Array.isArray(ex.hashtags) ? (ex.hashtags as string[]) : []);
    setIgShareToFeed(
      ex.ig_share_to_feed !== undefined ? Boolean(ex.ig_share_to_feed)
        : ex.share_to_feed !== undefined ? Boolean(ex.share_to_feed) : true
    );

    setPubResults([]);
  }, [item, source, isOpen]);

  // ── по умолчанию включаем платформу пункта (если есть аккаунты) ──
  useEffect(() => {
    if ((!item && !source) || !isOpen || isLoadingTargets) return;
    const itemPlatform = ((item?.platform ?? source?.platform) || "").toLowerCase() as PublishPlatform;

    const initEnabled: Record<PublishPlatform, boolean> = {
      telegram: false, youtube: false, instagram: false,
    };
    const initTarget: Record<PublishPlatform, number | ""> = {
      telegram: "", youtube: "", instagram: "",
    };

    // предвыбор канала для каждой платформы (первый активный)
    for (const p of ALL_PLATFORMS) {
      const list = grouped[p] || [];
      initTarget[p] = list.length ? list[0].id : "";
    }
    // если пункт уже привязан к каналу — подставим его в свою платформу
    if (item?.publish_target_id && ALL_PLATFORMS.includes(itemPlatform)) {
      initTarget[itemPlatform] = item.publish_target_id;
    }

    // включаем платформу пункта, если у неё есть аккаунты; иначе первую доступную
    if (availablePlatforms.has(itemPlatform)) {
      initEnabled[itemPlatform] = true;
    } else {
      const firstAvail = ALL_PLATFORMS.find((p) => availablePlatforms.has(p));
      if (firstAvail) initEnabled[firstAvail] = true;
    }

    setEnabled(initEnabled);
    setTargetByPlatform(initTarget);
  }, [item, source, isOpen, isLoadingTargets, grouped, availablePlatforms]);

  const selectedPlatforms = useMemo(
    () => ALL_PLATFORMS.filter((p) => enabled[p]),
    [enabled]
  );

  // нормализованный источник (item ИЛИ внешний source)
  const nsrc = {
    title: item?.title ?? source?.title ?? "",
    media_asset_id: item?.media_asset_id ?? source?.media_asset_id ?? null,
    media_path: source?.media_path ?? null,
    platform: (item?.platform ?? source?.platform ?? "") as string,
    caption: item?.notes ?? source?.caption ?? "",
  };
  const isFromSource = !item && !!source;

  if (!item && !source) return null;

  const isScheduled = item?.status === "scheduled";

  // ── сборка extra под платформу ──
  const buildExtra = (p: PublishPlatform): PublishExtra | undefined => {
    if (p === "youtube") {
      return {
        privacy_status: ytPrivacy,
        ...(ytTags.length ? { tags: ytTags } : {}),
      };
    }
    if (p === "instagram") {
      return {
        ig_share_to_feed: igShareToFeed,
        ...(igHashtags.length ? { hashtags: igHashtags } : {}),
      };
    }
    return undefined; // telegram
  };

  const buildHashtags = (p: PublishPlatform): string[] => {
    if (p === "instagram") return igHashtags;
    if (p === "youtube") return ytTags;
    return [];
  };

  // ── валидация одной платформы перед постингом ──
  const validatePlatform = (p: PublishPlatform): string | null => {
    if (!availablePlatforms.has(p)) return `${PLATFORM_META[p].label}: нет подключённого аккаунта`;
    if (!targetByPlatform[p]) return `${PLATFORM_META[p].label}: выберите канал`;
    if (REQUIRES_MEDIA[p] && !hasMedia) return `${PLATFORM_META[p].label}: нужен готовый медиафайл`;
    if (p === "youtube" && !ytTitle.trim()) return "YouTube: заголовок обязателен";
    return null;
  };

  // ── ОПУБЛИКОВАТЬ СЕЙЧАС (мультиплатформа: во все отмеченные) ──
  const handlePublishNow = async () => {
    if (!selectedPlatforms.length) { alert("Выберите хотя бы одну платформу"); return; }

    // предвалидация всех выбранных
    for (const p of selectedPlatforms) {
      const err = validatePlatform(p);
      if (err) { alert(err); return; }
    }

    const results: typeof pubResults = [];
    for (const p of selectedPlatforms) {
      try {
        const job = await publishMutation.mutateAsync({
          platform: p,
          target_id: Number(targetByPlatform[p]),
          title: p === "youtube" ? ytTitle : (nsrc.title || undefined),
          caption: caption || nsrc.title,
          kind: nsrc.media_asset_id ? "video" : "text",
          media_asset_id: nsrc.media_asset_id ?? undefined,
          media_path: nsrc.media_asset_id ? undefined : (nsrc.media_path ?? undefined),
          hashtags: buildHashtags(p),
          extra: buildExtra(p) ?? undefined,
        });
        results.push({ platform: p, ok: true, url: job.external_url });
      } catch (e) {
        results.push({ platform: p, ok: false, msg: errMsg(e) });
      }
    }
    setPubResults(results);
    // закрываем только если всё успешно
    if (results.every((r) => r.ok)) onClose();
  };

  // ── ЗАПЛАНИРОВАТЬ (ровно одна платформа: модель пункта = одна платформа) ──
  const handleSchedule = () => {
    if (selectedPlatforms.length !== 1) {
      alert("Для планирования выберите ровно одну платформу.");
      return;
    }
    const p = selectedPlatforms[0];
    if (!scheduleTime) { alert("Выберите время публикации"); return; }
    const err = validatePlatform(p);
    if (err) { alert(err); return; }

    const isoString = new Date(scheduleTime).toISOString();
    const payload = {
      platform: p,
      publish_target_id: Number(targetByPlatform[p]),
      scheduled_at: isoString,
      media_asset_id: nsrc.media_asset_id ?? undefined,
      publish_extra: buildExtra(p),
    };

    if (item) {
      // обычный путь: планируем существующий пункт контент-плана
      scheduleMutation.mutate(
        { id: item.id, payload },
        { onSuccess: () => onClose() }
      );
      return;
    }

    // путь из видеофабрики: создаём пункт контент-плана, затем планируем
    (async () => {
      try {
        const created = await contentPlanApi.createItem({
          workspace_id: workspaceId,
          title: nsrc.title || "Публикация",
          platform: p,
          notes: caption || undefined,
          status: "ready_to_publish",
          planned_date: isoString,
        });
        // scheduleItem внутри сам поднимет статус до ready_to_publish при необходимости
        await scheduleMutation.mutateAsync({ id: created.id, payload });
        onClose();
      } catch (e) {
        alert("Ошибка планирования: " + errMsg(e));
      }
    })();
  };

  const handleCancelSchedule = () => {
    if (!item) return; // отмена возможна только для существующего пункта контент-плана
    cancelScheduleMutation.mutate(item.id, { onSuccess: () => onClose() });
  };

  const isPending = publishMutation.isPending || scheduleMutation.isPending;

  return (
    <Sheet open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="sm:max-w-md w-full overflow-y-auto flex flex-col gap-5">
        <SheetHeader>
          <SheetTitle>Публикация: {nsrc.title}</SheetTitle>
          <SheetDescription>
            {item ? (
              <>Статус: <span className="font-semibold">{item.status}</span></>
            ) : (
              <>Публикация ролика {hasMedia ? "(видео готово)" : ""}</>
            )}
            {isScheduled && item?.scheduled_at && (
              <> · запланировано на {new Date(item.scheduled_at).toLocaleString("ru-RU")}</>
            )}
          </SheetDescription>
        </SheetHeader>

        {/* ── СЕЛЕКТОР ПЛАТФОРМ (чекбоксы + гейты) ── */}
        <div className="space-y-2">
          <label className="text-sm font-medium text-gray-700 dark:text-gray-300">
            Платформы {isScheduled ? "" : "(для «сейчас» можно несколько)"}
          </label>
          <div className="grid grid-cols-3 gap-2">
            {ALL_PLATFORMS.map((p) => {
              const { label, Icon, connectHref } = PLATFORM_META[p];
              const available = availablePlatforms.has(p);
              const on = enabled[p];
              return (
                <div key={p} className="flex flex-col gap-1">
                  <button
                    type="button"
                    disabled={!available || isScheduled}
                    onClick={() => setEnabled((s) => ({ ...s, [p]: !s[p] }))}
                    className={`flex flex-col items-center gap-1 rounded-lg border px-2 py-3 text-xs font-medium transition
                      ${on
                        ? "border-indigo-500 bg-indigo-50 dark:bg-indigo-500/10 text-indigo-700 dark:text-indigo-300"
                        : "border-gray-200 dark:border-zinc-700 text-gray-600 dark:text-gray-400"}
                      ${(!available || isScheduled) ? "opacity-50 cursor-not-allowed" : "hover:border-indigo-300"}`}
                  >
                    <Icon className="w-5 h-5" />
                    {label}
                  </button>
                  {!available && (
                    <a
                      href={connectHref}
                      className="text-[10px] text-indigo-500 hover:underline text-center inline-flex items-center justify-center gap-0.5"
                    >
                      Подключить <ExternalLink className="w-2.5 h-2.5" />
                    </a>
                  )}
                </div>
              );
            })}
          </div>
          {isLoadingTargets && (
            <p className="text-xs text-gray-500 flex items-center gap-1">
              <Loader2 className="w-3 h-3 animate-spin" /> Загрузка аккаунтов…
            </p>
          )}
        </div>

        {/* ── ВЫБОР КАНАЛА + ПОЛЯ ДЛЯ КАЖДОЙ ВЫБРАННОЙ ПЛАТФОРМЫ ── */}
        {selectedPlatforms.map((p) => {
          const { label } = PLATFORM_META[p];
          const list = grouped[p] || [];
          const needMediaWarn = REQUIRES_MEDIA[p] && !hasMedia;
          return (
            <div key={p} className="space-y-3 rounded-md border border-gray-200 dark:border-zinc-800 p-3">
              <div className="text-sm font-semibold">{label}</div>

              {needMediaWarn && (
                <div className="flex items-start gap-2 rounded-md bg-red-50 text-red-700 p-2 text-xs">
                  <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
                  <span>Нужен готовый медиафайл (видео). Привяжите MediaAsset к пункту.</span>
                </div>
              )}

              {/* канал */}
              <div className="space-y-1">
                <label className="text-xs font-medium text-gray-600 dark:text-gray-400">Канал / аккаунт</label>
                <select
                  value={targetByPlatform[p]}
                  onChange={(e) =>
                    setTargetByPlatform((s) => ({ ...s, [p]: Number(e.target.value) || "" }))
                  }
                  disabled={isScheduled}
                  className="w-full rounded-md border border-gray-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-50"
                >
                  <option value="" disabled>Выберите…</option>
                  {list.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.title}{t.subtitle ? ` (${t.subtitle})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              {/* YouTube поля */}
              {p === "youtube" && (
                <>
                  <div className="space-y-1">
                    <label className="text-xs font-medium text-gray-600 dark:text-gray-400">Заголовок *</label>
                    <input
                      value={ytTitle}
                      onChange={(e) => setYtTitle(e.target.value)}
                      disabled={isScheduled}
                      className="w-full rounded-md border border-gray-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-3 py-2 text-sm outline-none disabled:opacity-50"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-medium text-gray-600 dark:text-gray-400">Теги</label>
                    <ChipsInput value={ytTags} onChange={setYtTags} disabled={isScheduled} placeholder="тег + Enter" />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-medium text-gray-600 dark:text-gray-400">Приватность</label>
                    <select
                      value={ytPrivacy}
                      onChange={(e) => setYtPrivacy(e.target.value as "private" | "unlisted" | "public")}
                      disabled={isScheduled}
                      className="w-full rounded-md border border-gray-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-3 py-2 text-sm outline-none disabled:opacity-50"
                    >
                      <option value="private">Приватно</option>
                      <option value="unlisted">По ссылке</option>
                      <option value="public">Публично</option>
                    </select>
                  </div>
                </>
              )}

              {/* Instagram поля */}
              {p === "instagram" && (
                <>
                  <div className="space-y-1">
                    <label className="text-xs font-medium text-gray-600 dark:text-gray-400">Хэштеги</label>
                    <ChipsInput value={igHashtags} onChange={setIgHashtags} disabled={isScheduled} placeholder="хэштег + Enter" />
                  </div>
                  <label className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={igShareToFeed} disabled={isScheduled}
                      onChange={(e) => setIgShareToFeed(e.target.checked)} />
                    Публиковать также в ленту (share to feed)
                  </label>
                </>
              )}
            </div>
          );
        })}

        {/* ── ОБЩИЙ ТЕКСT / ПОДПИСЬ (для TG/IG description) ── */}
        <div className="space-y-2">
          <label className="text-sm font-medium text-gray-700 dark:text-gray-300">
            Текст / подпись
          </label>
          <textarea
            value={caption}
            onChange={(e) => setCaption(e.target.value)}
            disabled={isScheduled}
            rows={4}
            placeholder="Введите текст поста…"
            className="w-full rounded-md border border-gray-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-50"
          />
        </div>

        {/* ── ВРЕМЯ (для планирования) ── */}
        <div className="space-y-2">
          <label className="text-sm font-medium text-gray-700 dark:text-gray-300">Время публикации</label>
          <input
            type="datetime-local"
            value={scheduleTime}
            onChange={(e) => setScheduleTime(e.target.value)}
            disabled={isScheduled}
            className="w-full rounded-md border border-gray-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-50"
          />
          {!isScheduled && selectedPlatforms.length > 1 && (
            <p className="text-[11px] text-amber-600">
              Планирование работает для одной платформы. Для нескольких — используйте «Опубликовать сейчас».
            </p>
          )}
        </div>

        {/* ── РЕЗУЛЬТАТЫ мгновенного постинга ── */}
        {pubResults.length > 0 && (
          <div className="space-y-1.5">
            {pubResults.map((r) => (
              <div key={r.platform} className="flex items-center gap-2 text-xs">
                {r.ok ? (
                  <CheckCircle2 className="w-4 h-4 text-green-600" />
                ) : (
                  <XCircle className="w-4 h-4 text-red-500" />
                )}
                <span className="font-medium">{PLATFORM_META[r.platform].label}:</span>
                {r.ok ? (
                  <span className="text-green-600">
                    поставлено в очередь
                    {r.url ? (
                      <> · <a href={r.url} target="_blank" rel="noreferrer" className="underline">открыть</a></>
                    ) : null}
                  </span>
                ) : (
                  <span className="text-red-500">{r.msg}</span>
                )}
              </div>
            ))}
          </div>
        )}

        {/* ── КНОПКИ ── */}
        <div className="pt-2 flex flex-col gap-3 mt-auto">
          {isScheduled ? (
            <button
              onClick={handleCancelSchedule}
              disabled={cancelScheduleMutation.isPending}
              className="w-full flex items-center justify-center gap-2 rounded-md bg-red-100 text-red-700 px-4 py-2.5 text-sm font-medium hover:bg-red-200 transition disabled:opacity-50"
            >
              {cancelScheduleMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <XCircle className="w-4 h-4" />}
              Отменить публикацию
            </button>
          ) : (
            <>
              <button
                onClick={handleSchedule}
                disabled={isPending || selectedPlatforms.length !== 1 || !scheduleTime}
                className="w-full flex items-center justify-center gap-2 rounded-md bg-indigo-100 text-indigo-700 px-4 py-2.5 text-sm font-medium hover:bg-indigo-200 transition disabled:opacity-50"
              >
                {scheduleMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Calendar className="w-4 h-4" />}
                Запланировать
              </button>

              <button
                onClick={handlePublishNow}
                disabled={isPending || selectedPlatforms.length === 0}
                className="w-full flex items-center justify-center gap-2 rounded-md bg-indigo-600 text-white px-4 py-2.5 text-sm font-medium hover:bg-indigo-700 transition disabled:opacity-50 shadow-sm"
              >
                {publishMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                Опубликовать сейчас{selectedPlatforms.length > 1 ? ` (${selectedPlatforms.length})` : ""}
              </button>
            </>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}

function errMsg(e: unknown): string {
  const ax = e as { response?: { data?: { detail?: unknown } }; message?: string };
  const detail = ax?.response?.data?.detail;
  if (Array.isArray(detail)) {
    return detail.map((d: { loc?: string[]; msg?: string }) => `${d.loc?.join("->")}: ${d.msg}`).join(" | ");
  }
  if (typeof detail === "string") return detail;
  return ax?.message || "Ошибка публикации";
}
