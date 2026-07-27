"use client";

import { useCallback, useEffect, useState } from "react";
import { apiClient } from "@/lib/api";
import { getWorkspaceId } from "@/lib/workspace";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Loader2 } from "lucide-react";

type Brand = {
  id: number;
  workspace_id: number;
  name: string;
  niche?: string | null;
  tone_of_voice?: string | null;
  target_audience?: string | null;
  products?: unknown;
  content_goals?: unknown;
  forbidden_topics?: unknown;
  preferred_formats?: unknown;
  language?: string | null;
};

function listToText(v: unknown): string {
  if (!v) return "";
  if (Array.isArray(v)) return v.map(String).join(", ");
  if (typeof v === "string") return v;
  try {
    return JSON.stringify(v);
  } catch {
    return String(v);
  }
}

function textToList(s: string): string[] | null {
  const parts = s
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
  return parts.length ? parts : null;
}

const emptyForm = {
  name: "",
  niche: "",
  tone_of_voice: "",
  target_audience: "",
  products: "",
  content_goals: "",
  forbidden_topics: "",
  preferred_formats: "",
  language: "ru",
};

export default function BrandPage() {
  const workspaceId = getWorkspaceId();
  const [items, setItems] = useState<Brand[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editId, setEditId] = useState<number | null>(null);
  const [form, setForm] = useState(emptyForm);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.get<Brand[]>("/brands", {
        params: { workspace_id: workspaceId },
      });
      setItems(res.data || []);
    } catch (e: any) {
      setError(e?.response?.data?.detail || e?.message || "Ошибка загрузки");
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    load();
  }, [load]);

  const startCreate = () => {
    setEditId(null);
    setForm(emptyForm);
  };

  const startEdit = (b: Brand) => {
    setEditId(b.id);
    setForm({
      name: b.name || "",
      niche: b.niche || "",
      tone_of_voice: b.tone_of_voice || "",
      target_audience: b.target_audience || "",
      products: listToText(b.products),
      content_goals: listToText(b.content_goals),
      forbidden_topics: listToText(b.forbidden_topics),
      preferred_formats: listToText(b.preferred_formats),
      language: b.language || "ru",
    });
  };

  const save = async () => {
    if (!form.name.trim()) {
      setError("Название обязательно");
      return;
    }
    setSaving(true);
    setError(null);
    const payload = {
      name: form.name.trim(),
      niche: form.niche || null,
      tone_of_voice: form.tone_of_voice || null,
      target_audience: form.target_audience || null,
      products: textToList(form.products),
      content_goals: textToList(form.content_goals),
      forbidden_topics: textToList(form.forbidden_topics),
      preferred_formats: textToList(form.preferred_formats),
      language: form.language || "ru",
    };
    try {
      if (editId) {
        await apiClient.patch(`/brands/${editId}`, payload);
      } else {
        await apiClient.post("/brands", {
          workspace_id: workspaceId,
          ...payload,
        });
      }
      setEditId(null);
      setForm(emptyForm);
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail || e?.message || "Ошибка сохранения");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id: number) => {
    if (!confirm("Удалить brand profile?")) return;
    try {
      await apiClient.delete(`/brands/${id}`);
      if (editId === id) startCreate();
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail || e?.message || "Ошибка удаления");
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-8">
      <div>
        <h1 className="text-3xl font-bold">Бренд-профиль</h1>
        <p className="mt-2 text-muted-foreground text-sm">
          Профили для генерации сценариев. Workspace #{workspaceId}
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-300 bg-red-50 dark:bg-red-950/30 px-3 py-2 text-sm text-red-700 dark:text-red-300 break-all">
          {typeof error === "string" ? error : JSON.stringify(error)}
        </div>
      )}

      {loading ? (
        <div className="flex items-center gap-2 text-muted-foreground">
          <Loader2 className="h-5 w-5 animate-spin" /> Загрузка…
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {items.map((b) => (
            <div
              key={b.id}
              className={`rounded-xl border p-4 space-y-2 ${
                editId === b.id ? "border-primary bg-primary/5" : "bg-card"
              }`}
            >
              <div className="font-semibold">{b.name}</div>
              <div className="text-xs text-muted-foreground">
                #{b.id} · {b.language || "ru"} · {b.niche || "без ниши"}
              </div>
              <p className="text-xs text-muted-foreground line-clamp-2">
                {b.tone_of_voice || "—"}
              </p>
              <div className="flex gap-2 pt-1">
                <Button type="button" size="sm" variant="outline" onClick={() => startEdit(b)}>
                  Редактировать
                </Button>
                <Button type="button" size="sm" variant="ghost" onClick={() => remove(b.id)}>
                  Удалить
                </Button>
              </div>
            </div>
          ))}
          {!items.length && (
            <div className="col-span-full border border-dashed rounded-xl p-8 text-center text-sm text-muted-foreground">
              Профилей нет — создай первый формой ниже.
            </div>
          )}
        </div>
      )}

      <div className="rounded-xl border bg-card p-6 space-y-4 shadow-sm">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">
            {editId ? `Редактирование #${editId}` : "Новый профиль"}
          </h2>
          {editId && (
            <Button type="button" size="sm" variant="outline" onClick={startCreate}>
              Сбросить / создать новый
            </Button>
          )}
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-xs space-y-1 sm:col-span-2">
            <span className="text-muted-foreground">Название *</span>
            <Input
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="TrendGen"
            />
          </label>
          <label className="text-xs space-y-1">
            <span className="text-muted-foreground">Ниша</span>
            <Input
              value={form.niche}
              onChange={(e) => setForm({ ...form, niche: e.target.value })}
            />
          </label>
          <label className="text-xs space-y-1">
            <span className="text-muted-foreground">Язык</span>
            <Input
              value={form.language}
              onChange={(e) => setForm({ ...form, language: e.target.value })}
            />
          </label>
          <label className="text-xs space-y-1 sm:col-span-2">
            <span className="text-muted-foreground">Tone of voice</span>
            <Textarea
              value={form.tone_of_voice}
              onChange={(e) => setForm({ ...form, tone_of_voice: e.target.value })}
              rows={2}
            />
          </label>
          <label className="text-xs space-y-1 sm:col-span-2">
            <span className="text-muted-foreground">Целевая аудитория</span>
            <Textarea
              value={form.target_audience}
              onChange={(e) => setForm({ ...form, target_audience: e.target.value })}
              rows={2}
            />
          </label>
          <label className="text-xs space-y-1">
            <span className="text-muted-foreground">Products (через запятую)</span>
            <Input
              value={form.products}
              onChange={(e) => setForm({ ...form, products: e.target.value })}
            />
          </label>
          <label className="text-xs space-y-1">
            <span className="text-muted-foreground">Content goals (через запятую)</span>
            <Input
              value={form.content_goals}
              onChange={(e) => setForm({ ...form, content_goals: e.target.value })}
            />
          </label>
          <label className="text-xs space-y-1">
            <span className="text-muted-foreground">Forbidden topics</span>
            <Input
              value={form.forbidden_topics}
              onChange={(e) => setForm({ ...form, forbidden_topics: e.target.value })}
            />
          </label>
          <label className="text-xs space-y-1">
            <span className="text-muted-foreground">Preferred formats</span>
            <Input
              value={form.preferred_formats}
              onChange={(e) => setForm({ ...form, preferred_formats: e.target.value })}
            />
          </label>
        </div>

        <Button type="button" onClick={save} disabled={saving}>
          {saving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
          {editId ? "Сохранить" : "Создать"}
        </Button>
      </div>
    </div>
  );
}
