"use client";

import { useCallback, useEffect, useState } from "react";
import { apiClient } from "@/lib/api";
import { Loader2, Camera, Lightbulb, PlaySquare, Settings2, Briefcase, Wand2, ArrowDown, Plus, Trash2, ChevronDown, ChevronUp } from "lucide-react";

export type AdaptationIdea = {
  id: number;
  folder: "live_video" | "ai_video" | "cartoon";
  title: string;
  description: string;
  risks?: string;
  niche?: string;
  target_audiences?: string[];
  tone_of_voice?: string;
};

type ShotItem = {
  shot: number;
  shot_size?: string | null;
  description?: string;
  duration?: number;
  on_screen_text?: string | null;
  camera_movement?: string | null;
  optics_equipment?: string | null;
  lighting?: string | null;
  sound_design?: string | null;
};

export type GeneratedScript = {
  id: number;
  adaptation_idea_id?: number | null;
  folder: string;
  title: string;
  script_type: string;
  hook: string;
  script_text: string;
  cta: string;
  caption: string;
  hashtags: string[];
  shot_list: ShotItem[];
  estimated_duration: number;
  status: string;
};

type Props = { trendId: number | string };

function Badge({ children, tone = "slate" }: { children: React.ReactNode; tone?: "green" | "yellow" | "red" | "blue" | "slate" | "purple" }) {
  const map = {
    green: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    yellow: "bg-amber-500/15 text-amber-200 border-amber-500/30",
    red: "bg-rose-500/15 text-rose-300 border-rose-500/30",
    blue: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    purple: "bg-purple-500/15 text-purple-300 border-purple-500/30",
    slate: "bg-muted text-muted-foreground border-border",
  };
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] uppercase font-semibold tracking-wider ${map[tone]}`}>
      {children}
    </span>
  );
}

function statusTone(status: string): "green" | "yellow" | "slate" | "blue" {
  if (status === "ready") return "green";
  if (status === "draft") return "slate";
  return "blue";
}

function errText(e: any): string {
  const d = e?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x: any) => x?.msg || JSON.stringify(x)).join("; ");
  if (d && typeof d === "object") return JSON.stringify(d);
  return e?.message || "Ошибка";
}

export default function ScriptsSection({ trendId }: Props) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  
  // Данные
  const [ideas, setIdeas] = useState<AdaptationIdea[]>([]);
  const [newIdeaIds, setNewIdeaIds] = useState<Set<number>>(new Set());
  const [scripts, setScripts] = useState<GeneratedScript[]>([]);
  const [brandProfiles, setBrandProfiles] = useState<any[]>([]); 
  const [analysisId, setAnalysisId] = useState<number | null>(null);

  // Состояния загрузки
  const [generatingIdeas, setGeneratingIdeas] = useState(false);
  const [generatingScriptId, setGeneratingScriptId] = useState<number | null>(null);
  const [deletingIdeaId, setDeletingIdeaId] = useState<number | null>(null);
  const [expandedScriptIds, setExpandedScriptIds] = useState<Set<number>>(new Set());

  // Модалка редактора
  const [openScriptId, setOpenScriptId] = useState<number | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [edit, setEdit] = useState<any>(null);
  const [saving, setSaving] = useState(false);

  // ШАГ 1: ФИЛЬТРЫ И ГАЛОЧКА
  const [useBrandProfile, setUseBrandProfile] = useState(false);
  const [selectedBrandProfileId, setSelectedBrandProfileId] = useState<number | "">(""); 
  const [ideaForm, setIdeaForm] = useState({
    niche: "", target_audiences: "", tone_of_voice: "", video_type: "", geo: "",
  });

  // ШАГ 3: ОКНО ГЕНЕРАЦИИ
  const [selectedIdea, setSelectedIdea] = useState<AdaptationIdea | null>(null);
  const [scriptTypeConfig, setScriptTypeConfig] = useState<string>("live");
  const [scriptDurationConfig, setScriptDurationConfig] = useState<number>(30);

  const loadAllData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const workspaceId = typeof window !== "undefined" ? Number(localStorage.getItem("workspace_id") || 1) : 1;

      const [analysisRes, ideasRes, scriptsRes, brandsRes] = await Promise.all([
        apiClient.get(`/trends/${trendId}/analysis`).catch(() => ({ data: null })),
        apiClient.get(`/trends/${trendId}/adaptations`).catch(() => ({ data: [] })),
        apiClient.get(`/trends/${trendId}/scripts`).catch(() => ({ data: [] })),
        apiClient.get(`/brands`, { params: { workspace_id: workspaceId } }).catch(() => ({ data: [] }))
      ]);

      setAnalysisId(analysisRes.data?.id ?? null);
      
      const loadedIdeas = ideasRes.data || [];
      setIdeas(loadedIdeas.sort((a: any, b: any) => b.id - a.id)); 
      
      const sc = scriptsRes.data;
      setScripts(Array.isArray(sc) ? sc : sc?.scripts ?? []);

      const bd = brandsRes.data;
      setBrandProfiles(Array.isArray(bd) ? bd : (bd?.items || []));
    } catch (e: any) {
      setError(errText(e));
    } finally {
      setLoading(false);
    }
  }, [trendId]);

  useEffect(() => { loadAllData(); }, [loadAllData]);

  // Если анализа ещё нет — периодически перезапрашиваем, пока не появится.
  // Это чинит баг "Сначала дождитесь завершения Разбора вирусности",
  // когда ScriptsSection смонтировался раньше, чем завершился анализ.
  useEffect(() => {
    if (analysisId) return; // уже есть — ничего не делаем
    const t = setInterval(() => {
      apiClient
        .get(`/trends/${trendId}/analysis`)
        .then((res) => {
          if (res.data?.id) {
            setAnalysisId(res.data.id);
          }
        })
        .catch(() => {});
    }, 3000);
    return () => clearInterval(t);
  }, [analysisId, trendId]);

  // НАЖАТИЕ НА "СГЕНЕРИРОВАТЬ ВАРИАНТЫ АДАПТАЦИИ"
    // НАЖАТИЕ НА "СГЕНЕРИРОВАТЬ ВАРИАНТЫ АДАПТАЦИИ"
  const generateIdeas = async (isAppend: boolean = false) => {
    // Fallback: если analysisId ещё не подтянулся из state — берём его напрямую
    let effectiveAnalysisId = analysisId;
    if (!effectiveAnalysisId) {
      try {
        const res = await apiClient.get(`/trends/${trendId}/analysis`);
        if (res.data?.id) {
          effectiveAnalysisId = res.data.id;
          setAnalysisId(res.data.id);
        }
      } catch {
        // ignore
      }
    }

    if (!effectiveAnalysisId) return setError("Сначала завершите Разбор вирусности выше!");
    if (useBrandProfile && !selectedBrandProfileId) return setError("Выберите бренд-профиль из списка!");

    setGeneratingIdeas(true);
    setError(null);
    if (!isAppend) setSelectedIdea(null);
    const prevIds = new Set(ideas.map(i => i.id));
    try {
      const caArray = ideaForm.target_audiences.split(",").map(s => s.trim()).filter(Boolean);
      await apiClient.post(`/trends/${trendId}/adaptations/generate`, {
        viral_analysis_id: effectiveAnalysisId,   // ← используем гарантированный id
        use_manual_filters: !useBrandProfile,
        brand_profile_id: useBrandProfile ? selectedBrandProfileId : null,
        folder: "live_video",
        niche: ideaForm.niche || undefined,
        target_audiences: caArray.length > 0 ? caArray : undefined,
        tone_of_voice: ideaForm.tone_of_voice || undefined,
        video_type: ideaForm.video_type || undefined,
        geo: ideaForm.geo || undefined
      });
      await loadAllData();
      setNewIdeaIds(prevIds);

      setTimeout(() => {
        document.getElementById("step-2-ideas")?.scrollIntoView({ behavior: "smooth", block: isAppend ? "start" : "center" });
      }, 500);
    } catch (e: any) {
      setError(errText(e));
    } finally {
      setGeneratingIdeas(false);
    }
  };
    
  // НАЖАТИЕ НА "НАПИСАТЬ СЦЕНАРИЙ"
  const generateScriptFromConfig = async () => {
    if (!selectedIdea) return;
    
    setGeneratingScriptId(selectedIdea.id);
    setError(null);
    try {
      await apiClient.post(`/trends/${trendId}/scripts/generate`, {
        adaptation_idea_id: selectedIdea.id, 
        viral_analysis_id: analysisId,
        script_type: scriptTypeConfig,
        target_duration: scriptDurationConfig,
        count: 1, 
      });
      await loadAllData();
      setSelectedIdea(null); // Прячем окно конфигурации после успеха
      
      setTimeout(() => {
        document.getElementById("step-4-scripts")?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 300);
    } catch (e: any) {
      setError(errText(e));
    } finally {
      setGeneratingScriptId(null);
    }
  };

  const toggleScriptExpand = (id: number) => {
    setExpandedScriptIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const deleteIdea = async (id: number) => {
    if (!confirm("Удалить этот вариант адаптации? Действие необратимо.")) return;
    setDeletingIdeaId(id);
    setError(null);
    try {
      await apiClient.delete(`/trends/${trendId}/adaptations/${id}`);
      if (selectedIdea?.id === id) setSelectedIdea(null);
      await loadAllData();
    } catch (e: any) {
      setError(errText(e));
    } finally {
      setDeletingIdeaId(null);
    }
  };

  const handleSelectIdea = (idea: AdaptationIdea) => {
    setSelectedIdea(idea);
    setScriptTypeConfig(idea.folder === "ai_video" ? "ai" : idea.folder === "cartoon" ? "cartoon" : "live");
  };

  const openScript = (script: GeneratedScript) => { setOpenScriptId(script.id); setEdit({ ...script }); };

  const saveScript = async () => {
    if (!openScriptId || !edit) return;
    setSaving(true);
    try {
      await apiClient.patch(`/trends/scripts/${openScriptId}`, {
        title: edit.title, hook: edit.hook, script_text: edit.script_text, cta: edit.cta, caption: edit.caption,
      });
      await loadAllData();
      const updatedScript = scripts.find(s => s.id === openScriptId);
      if (updatedScript) setEdit({ ...updatedScript, ...edit }); 
    } catch (e: any) { setError(errText(e)); } finally { setSaving(false); }
  };

  const selectScriptForProduction = async (id: number) => {
    setBusyId(id); setError(null);
    try {
      await apiClient.post(`/trends/scripts/${id}/select`);
      await loadAllData();
      if (openScriptId === id) setOpenScriptId(null); 
    } catch (e: any) { setError(errText(e)); } finally { setBusyId(null); }
  };

  const activeScript = scripts.find(s => s.id === openScriptId) || null;

  if (loading && ideas.length === 0) {
    return (
      <div className="flex items-center justify-center py-12 text-muted-foreground mt-10">
        <Loader2 className="h-8 w-8 animate-spin mr-3" /> Загрузка данных...
      </div>
    );
  }

  return (
    <div id="scripts-section-wrapper" className="space-y-10 mt-10 pb-20">
      
      {error && (
        <div className="rounded-lg border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* ШАГ 1: НАСТРОЙКИ АДАПТАЦИИ (Фильтр, который виден всегда и сразу) */}
      <div className="bg-card border-2 rounded-2xl shadow-sm p-6">
        <div className="mb-6">
          <h3 className="text-xl font-bold flex items-center gap-2">
            <Settings2 className="w-6 h-6 text-primary" />
            Настройка адаптации под бренд
          </h3>
          <p className="text-sm text-muted-foreground mt-1">
            Задайте параметры, чтобы ИИ придумал варианты, идеально подходящие вашему проекту
          </p>
        </div>

        {/* Галочка Бренд-профиля */}
        <label className="flex items-center gap-3 cursor-pointer mb-6 p-4 bg-muted/30 rounded-xl border hover:bg-muted/50 transition-colors w-fit">
          <input 
            type="checkbox" 
            checked={useBrandProfile} 
            onChange={(e) => setUseBrandProfile(e.target.checked)}
            className="w-5 h-5 text-primary rounded border-primary focus:ring-primary"
          />
          <span className="font-bold flex items-center gap-2 text-foreground">
            <Briefcase className="w-5 h-5 text-primary" />
            Использовать Бренд-профиль
          </span>
        </label>

        {/* Выбор либо профиля, либо ручных настроек */}
        {useBrandProfile ? (
          <div className="animate-in fade-in p-5 bg-primary/5 rounded-xl border border-primary/20 mb-6">
            <label className="text-xs font-bold text-primary uppercase tracking-wider mb-2 block">Выберите профиль из базы</label>
            <select 
              value={selectedBrandProfileId}
              onChange={(e) => setSelectedBrandProfileId(Number(e.target.value))}
              className="w-full md:w-1/2 text-sm rounded-lg border bg-background px-4 py-3 font-medium outline-none focus:border-primary"
            >
              <option value="" disabled>-- Выберите профиль --</option>
              {brandProfiles.map(p => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5 animate-in fade-in mb-6">
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-muted-foreground uppercase tracking-wider">Ниша</label>
              <input placeholder="Напр: Дизайн интерьеров" value={ideaForm.niche} onChange={e => setIdeaForm({...ideaForm, niche: e.target.value})} className="w-full text-sm rounded-lg border bg-background px-3 py-2.5 outline-none focus:ring-2 focus:ring-primary/50" />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-muted-foreground uppercase tracking-wider">Целевая аудитория</label>
              <input placeholder="Напр: Фрилансеры, Мамы" value={ideaForm.target_audiences} onChange={e => setIdeaForm({...ideaForm, target_audiences: e.target.value})} className="w-full text-sm rounded-lg border bg-background px-3 py-2.5 outline-none focus:ring-2 focus:ring-primary/50" />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-muted-foreground uppercase tracking-wider">Тон голоса</label>
              <input placeholder="Напр: Дерзкий, Экспертный" value={ideaForm.tone_of_voice} onChange={e => setIdeaForm({...ideaForm, tone_of_voice: e.target.value})} className="w-full text-sm rounded-lg border bg-background px-3 py-2.5 outline-none focus:ring-2 focus:ring-primary/50" />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-muted-foreground uppercase tracking-wider">Характер / цель контента</label>
              <select value={ideaForm.video_type} onChange={e => setIdeaForm({...ideaForm, video_type: e.target.value})} className="w-full text-sm rounded-lg border bg-background px-3 py-2.5 outline-none focus:ring-2 focus:ring-primary/50">
                <option value="">Сохранить характер оригинала</option>
                <option value="Вовлечение / Юмор">😂 Вовлечение / Юмор</option>
                <option value="Эстетика / Арт">🎨 Эстетика / Арт</option>
                <option value="Драма / История">🎬 Драма / История</option>
                <option value="Обучение / Экспертность">🎓 Обучение / Экспертность</option>
                <option value="Продажи / Лиды">💰 Продажи / Лиды</option>
              </select>
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-muted-foreground uppercase tracking-wider">Гео</label>
              <input placeholder="Россия" value={ideaForm.geo} onChange={e => setIdeaForm({...ideaForm, geo: e.target.value})} className="w-full text-sm rounded-lg border bg-background px-3 py-2.5 outline-none focus:ring-2 focus:ring-primary/50" />
            </div>
          </div>
        )}

        <div className="pt-4 border-t">
          <button 
            disabled={generatingIdeas} 
            onClick={() => generateIdeas()} 
            className="w-full md:w-auto inline-flex justify-center items-center gap-2 rounded-xl bg-primary px-8 py-3 text-sm font-bold text-primary-foreground hover:bg-primary/90 disabled:opacity-50 transition-all shadow-sm"
          >
            {generatingIdeas ? <Loader2 className="h-5 w-5 animate-spin" /> : <Lightbulb className="h-5 w-5" />}
            {generatingIdeas ? "Генерируем варианты..." : "Сгенерировать варианты адаптации"}
          </button>
        </div>
      </div>

      {/* ШАГ 2: ВАРИАНТЫ АДАПТАЦИИ (Отображаются только если они есть) */}
      {ideas.length > 0 && (
        <div id="step-2-ideas" className="bg-card border-2 rounded-2xl shadow-sm p-6 animate-in fade-in duration-500">
          <div className="mb-6">
            <h3 className="text-xl font-bold flex items-center gap-2">
              <Lightbulb className="w-6 h-6 text-amber-500" /> 
              Варианты адаптации ({ideas.length})
            </h3>
            <p className="text-sm text-muted-foreground mt-1">Изучите предложенные идеи и выберите ту, которую хотите превратить в готовый сценарий.</p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {ideas.map(idea => {
              const isNew = newIdeaIds.size > 0 && !newIdeaIds.has(idea.id);
              return (
              <div 
                key={idea.id} 
                className={`relative flex flex-col justify-between bg-background border-2 rounded-xl p-5 shadow-sm transition-all cursor-pointer ${
                  selectedIdea?.id === idea.id ? 'border-primary bg-primary/5 ring-2 ring-primary/20 scale-[1.02]' : 'border-border hover:border-primary/40'
                } ${isNew ? 'animate-in fade-in zoom-in-95 duration-500' : ''}`}
                onClick={() => handleSelectIdea(idea)}
              >
                {isNew && (
                  <span className="absolute -top-2 -right-2 z-10 inline-flex items-center rounded-full bg-emerald-500 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-white shadow-md ring-2 ring-background">
                    NEW
                  </span>
                )}
                <button
                  onClick={(e) => { e.stopPropagation(); deleteIdea(idea.id); }}
                  disabled={deletingIdeaId === idea.id}
                  title="Удалить вариант"
                  className={`absolute top-3 z-10 inline-flex ${isNew ? "right-10" : "right-3"} items-center justify-center h-7 w-7 rounded-lg text-muted-foreground hover:text-rose-500 hover:bg-rose-500/10 disabled:opacity-50 transition-colors`}
                >
                  {deletingIdeaId === idea.id ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
                </button>
                <div className="space-y-3 mb-6">
                  <h4 className="font-bold text-base leading-tight">{idea.title}</h4>
                  <p className="text-sm text-muted-foreground leading-relaxed">
                    {idea.description}
                  </p>
                  
                  {idea.risks && idea.risks !== "Минимальные" && (
                    <div className="text-[11px] text-red-600 bg-red-50 px-2.5 py-1 rounded-md inline-block font-semibold border border-red-100 mt-2">
                      ⚠️ Риск: {idea.risks}
                    </div>
                  )}
                </div>

                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    handleSelectIdea(idea);
                  }}
                  className={`w-full inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-bold transition-colors ${
                    selectedIdea?.id === idea.id 
                      ? "bg-primary text-primary-foreground shadow-md" 
                      : "bg-secondary hover:bg-secondary/80 text-foreground"
                  }`}
                >
                  {selectedIdea?.id === idea.id ? "Выбрано для сценария" : "Выбрать этот вариант"}
                  {selectedIdea?.id === idea.id ? <ArrowDown className="w-4 h-4" /> : null}
                </button>
              </div>
              );
            })}
          </div>

          {/* Кнопка догенерации: сохраняет старые идеи, добавляет новые */}
          <div className="mt-6 flex justify-center">
            <button
              disabled={generatingIdeas}
              onClick={() => generateIdeas(true)}
              className="inline-flex items-center gap-2 rounded-xl border-2 border-dashed border-primary/40 bg-primary/5 px-6 py-3 text-sm font-bold text-primary hover:bg-primary/10 hover:border-primary/60 disabled:opacity-50 transition-all"
            >
              {generatingIdeas ? <Loader2 className="h-5 w-5 animate-spin" /> : <Plus className="h-5 w-5" />}
              {generatingIdeas ? "Генерируем ещё..." : "Сгенерировать ещё 3 варианта"}
            </button>
          </div>
        </div>
      )}

      {/* ШАГ 3: ОКНО ГЕНЕРАЦИИ СЦЕНАРИЯ (Появляется ТОЛЬКО если выбрали идею в блоке выше) */}
      {selectedIdea && (
        <div id="step-3-generator" className="bg-card border-2 border-primary rounded-2xl p-6 md:p-8 shadow-md space-y-6 animate-in zoom-in-95 duration-300 relative">
          <div className="flex items-center justify-between">
            <h4 className="text-xl font-bold flex items-center gap-2">
              <Wand2 className="w-6 h-6 text-primary" /> 
              Создание сценария
            </h4>
            <button onClick={() => setSelectedIdea(null)} className="text-sm text-muted-foreground hover:text-foreground font-medium underline">
              Отменить выбор
            </button>
          </div>
          
          <div className="bg-background p-4 rounded-lg border text-sm">
            <span className="text-xs text-muted-foreground uppercase font-bold block mb-1">Выбранная идея:</span>
            <span className="font-bold text-base text-primary">{selectedIdea.title}</span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-3">
              <label className="text-sm font-bold text-foreground">Тип видео (Визуал)</label>
              <select 
                value={scriptTypeConfig}
                onChange={(e) => setScriptTypeConfig(e.target.value)}
                className="w-full text-base rounded-lg border-2 bg-background px-4 py-3 outline-none focus:border-primary cursor-pointer font-medium"
              >
                <option value="live">Живое видео (Блогер / Съемка)</option>
                <option value="ai">Нейровидео (AI-генерация)</option>
                <option value="cartoon">Анимация (2D/3D)</option>
              </select>
            </div>

            <div className="space-y-3">
              <label className="text-sm font-bold text-foreground">Хронометраж</label>
              <div className="flex flex-wrap gap-2">
                {[15, 30, 60, 90, 120].map((dur) => (
                  <button
                    key={dur}
                    onClick={() => setScriptDurationConfig(dur)}
                    className={`flex-1 min-w-[70px] px-3 py-3 rounded-lg text-sm font-bold border-2 transition-all ${
                      scriptDurationConfig === dur 
                        ? 'bg-primary text-primary-foreground border-primary' 
                        : 'bg-background hover:border-primary/40 text-foreground border-border'
                    }`}
                  >
                    {dur} сек
                  </button>
                ))}
              </div>
            </div>
          </div>

          <button
            disabled={generatingScriptId !== null}
            onClick={generateScriptFromConfig}
            className="w-full mt-4 inline-flex items-center justify-center gap-3 rounded-xl bg-primary px-6 py-4 text-base font-bold text-primary-foreground hover:bg-primary/90 transition-all disabled:opacity-50"
          >
            {generatingScriptId === selectedIdea.id ? <Loader2 className="h-5 w-5 animate-spin" /> : <Wand2 className="h-5 w-5" />}
            {generatingScriptId === selectedIdea.id ? "Пишем идеальный сценарий..." : "Написать сценарий"}
          </button>
        </div>
      )}

      {/* ШАГ 4: АРХИВ ГОТОВЫХ СЦЕНАРИЕВ */}
      {scripts.length > 0 && (
        <div id="step-4-scripts" className="pt-6 border-t">
          <div className="mb-6">
            <h3 className="text-xl font-bold flex items-center gap-2">
              <PlaySquare className="w-6 h-6 text-blue-500" /> 
              Готовые сценарии ({scripts.length})
            </h3>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {scripts.map((s) => (
              <div key={s.id} className={`flex flex-col justify-between rounded-xl border-2 p-5 transition-all ${s.status === "ready" ? "bg-emerald-500/5 border-emerald-500/30" : "bg-card hover:border-primary/30"}`}>
                <div className="space-y-3 mb-5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Badge tone={s.script_type === "ai" || s.script_type === "cartoon" ? "purple" : "blue"}>
                        {s.script_type === "ai" ? "Нейро" : s.script_type === "cartoon" ? "2D/3D" : "Живое"}
                      </Badge>
                      <span className="text-[10px] font-bold text-muted-foreground bg-muted border px-2 py-0.5 rounded-full">~{s.estimated_duration} сек</span>
                    </div>
                    <Badge tone={statusTone(s.status)}>{s.status === "ready" ? "Выбран" : "Черновик"}</Badge>
                  </div>
                  <div className="font-bold text-base leading-tight">{s.title}</div>
                  <div className={`text-sm text-muted-foreground bg-muted/30 p-2 rounded-lg italic ${expandedScriptIds.has(s.id) ? "" : "line-clamp-3"}`}>
                    "{s.hook}"
                  </div>

                  {expandedScriptIds.has(s.id) && (
                    <div className="space-y-3 pt-2 animate-in fade-in slide-in-from-top-1 duration-200">
                      {s.script_text && (
                        <div>
                          <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wide">Сценарий</span>
                          <p className="text-sm text-foreground whitespace-pre-wrap mt-1 leading-relaxed">{s.script_text}</p>
                        </div>
                      )}
                      {s.cta && (
                        <div>
                          <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wide">CTA</span>
                          <p className="text-sm text-foreground whitespace-pre-wrap mt-1">{s.cta}</p>
                        </div>
                      )}
                      {s.caption && (
                        <div>
                          <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wide">Описание</span>
                          <p className="text-sm text-foreground whitespace-pre-wrap mt-1">{s.caption}</p>
                        </div>
                      )}
                      {Array.isArray(s.hashtags) && s.hashtags.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {s.hashtags.map((tag, i) => (
                            <span key={i} className="text-[11px] font-medium text-primary bg-primary/10 px-2 py-0.5 rounded-full">
                              {tag.startsWith("#") ? tag : "#" + tag}
                            </span>
                          ))}
                        </div>
                      )}
                      {Array.isArray(s.shot_list) && s.shot_list.length > 0 && (
                        <div>
                          <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wide">Раскадровка ({s.shot_list.length})</span>
                          <ol className="mt-1 space-y-2">
                            {s.shot_list.map((shot, i) => (
                              <li key={i} className="text-xs bg-muted/30 rounded-lg p-2 border border-border/40">
                                <div className="flex items-center gap-2 mb-0.5">
                                  <span className="font-bold text-primary">Кадр {shot.shot ?? i + 1}</span>
                                  {shot.shot_size ? <span className="text-[10px] text-muted-foreground bg-muted px-1.5 py-0.5 rounded">{shot.shot_size}</span> : null}
                                  {typeof shot.duration === "number" ? <span className="text-[10px] text-muted-foreground bg-muted px-1.5 py-0.5 rounded">{shot.duration} сек</span> : null}
                                </div>
                                {shot.description ? <p className="text-foreground">{shot.description}</p> : null}
                                {shot.on_screen_text ? <p className="text-muted-foreground mt-0.5"><span className="font-semibold">Текст на экране:</span> {shot.on_screen_text}</p> : null}
                                {shot.camera_movement ? <p className="text-muted-foreground"><span className="font-semibold">Камера:</span> {shot.camera_movement}</p> : null}
                                {shot.optics_equipment ? <p className="text-muted-foreground"><span className="font-semibold">Оптика:</span> {shot.optics_equipment}</p> : null}
                                {shot.lighting ? <p className="text-muted-foreground"><span className="font-semibold">Свет:</span> {shot.lighting}</p> : null}
                                {shot.sound_design ? <p className="text-muted-foreground"><span className="font-semibold">Звук:</span> {shot.sound_design}</p> : null}
                              </li>
                            ))}
                          </ol>
                        </div>
                      )}
                    </div>
                  )}

                  <button
                    onClick={(e) => { e.stopPropagation(); toggleScriptExpand(s.id); }}
                    className="inline-flex items-center gap-1 text-xs font-bold text-primary hover:text-primary/80 transition-colors"
                  >
                    {expandedScriptIds.has(s.id) ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                    {expandedScriptIds.has(s.id) ? "Свернуть" : "Показать полностью"}
                  </button>
                </div>

                <div className="flex flex-wrap gap-2 pt-4 border-t border-border/50">
                  <button onClick={() => openScript(s)} className="flex-1 text-xs font-bold bg-secondary border border-transparent px-3 py-2.5 rounded-lg hover:bg-secondary/80 transition-all text-foreground">
                    Редактировать
                  </button>
                  <button disabled={busyId === s.id || s.status === "ready"} onClick={() => selectScriptForProduction(s.id)} className="flex-1 rounded-lg bg-primary/90 px-3 py-2.5 text-xs font-bold text-primary-foreground hover:opacity-100 disabled:opacity-50 transition-colors">
                    {busyId === s.id ? "..." : s.status === "ready" ? "В работе" : "Выбрать"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* МОДАЛКА РЕДАКТОРА СЦЕНАРИЯ (Без изменений) */}
      {openScriptId && edit && activeScript && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4 overflow-y-auto">
           <div className="bg-background w-full max-w-4xl rounded-2xl shadow-2xl border flex flex-col max-h-[90vh] my-auto">
            
            <div className="p-4 border-b flex justify-between items-center bg-muted/30 rounded-t-2xl shrink-0">
              <div className="flex items-center gap-3">
                <h3 className="font-bold text-lg">Редактор сценария #{openScriptId}</h3>
                <Badge tone={statusTone(activeScript.status)}>{activeScript.status}</Badge>
              </div>
              <button onClick={() => { setOpenScriptId(null); setEdit(null); }} className="text-muted-foreground hover:text-foreground text-sm underline font-medium">
                Закрыть
              </button>
            </div>

            <div className="p-6 overflow-y-auto space-y-6">
              <div className="grid md:grid-cols-2 gap-4">
                {(
                  [
                    ["title", "Название"],
                    ["hook", "Hook (Крючок)"],
                    ["cta", "CTA (Призыв к действию)"],
                    ["caption", "Текст для описания поста (Caption)"],
                  ] as const
                ).map(([key, label]) => (
                  <label key={key} className="block text-xs space-y-1">
                    <span className="font-semibold text-muted-foreground">{label}</span>
                    <input
                      value={edit[key] || ""}
                      onChange={(e) => setEdit({ ...edit, [key]: e.target.value })}
                      className="w-full border rounded-lg px-3 py-2 text-sm bg-background"
                    />
                  </label>
                ))}
              </div>

              <label className="block text-xs space-y-1">
                <span className="font-semibold text-muted-foreground">Текст (Озвучка / Текст на видео)</span>
                <textarea
                  value={edit.script_text}
                  onChange={(e) => setEdit({ ...edit, script_text: e.target.value })}
                  rows={6}
                  className="w-full border rounded-lg px-3 py-2 text-sm bg-background font-medium leading-relaxed"
                />
              </label>

              {activeScript?.shot_list?.length > 0 && (
                <div className="space-y-4 pt-4 border-t">
                  <h4 className="font-bold flex items-center gap-2">
                    <Camera className="w-5 h-5 text-muted-foreground" />
                    Раскадровка ({activeScript.shot_list.length} кадров)
                  </h4>
                  <div className="space-y-4">
                    {activeScript.shot_list.map((sh, i) => (
                      <div key={i} className="border rounded-xl p-4 bg-muted/10 text-sm space-y-3">
                        <div className="font-bold flex items-center justify-between">
                          <span className="text-base">Кадр {sh.shot ?? i + 1}</span>
                          <div className="flex gap-2">
                            {sh.shot_size && <span className="bg-primary/10 text-primary border border-primary/20 px-2 py-0.5 rounded-full text-[10px] uppercase">{sh.shot_size}</span>}
                            {sh.duration != null && <span className="bg-background border px-2 py-0.5 rounded-full text-[10px] font-normal">{sh.duration} сек</span>}
                          </div>
                        </div>
                        <p className="text-muted-foreground text-sm leading-relaxed">{sh.description}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="p-4 border-t bg-muted/30 rounded-b-2xl flex flex-wrap justify-end gap-3 shrink-0">
              <button
                disabled={saving}
                onClick={saveScript}
                className="bg-primary text-primary-foreground font-bold px-6 py-2 rounded-lg hover:bg-primary/90 transition-colors flex items-center gap-2"
              >
                {saving && <Loader2 className="w-4 h-4 animate-spin" />}
                Сохранить правки
              </button>
            </div>

          </div>
        </div>
      )}

    </div>
  );
}