"""
Генератор faceless-скрипта и раскадровки (Фаза 2.4).

Пайплайн:
  тема + формат
    -> выбираем пресет формата (formats.py)
    -> строим промпт (llm/prompts/faceless/) с лимитом слов на сцену
    -> LLM.generate_json(schema)  (переиспользуем llm/factory.py)
    -> нормализуем сцены (SceneItem-совместимый dict)
    -> сохраняем GeneratedScript(script_type='faceless')  (не трогая Ветку 1)
    -> возвращаем (script, scenes) — scenes идут в VideoRenderJob.scenes

Ничего из Ветки 1 не используется деструктивно: только новый CRUD
create_faceless_script() и новый пакет промптов faceless/.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.crud_generated_script import create_faceless_script
from app.models.generated_script import GeneratedScript
from app.services.llm import get_llm_provider
from app.services.llm.prompts.faceless import (
    FACELESS_SYSTEM_PROMPT,
    build_faceless_schema,
    get_format_prompt_builder,
)
from app.services.video.formats import get_format


# Средний темп русского TTS ~2.5 слова/сек. Лимит слов на сцену считаем
# из длительности сцены, чтобы озвучка влезла в тайминг и субтитры
# не наезжали (критично для сборки на Фазе 6).
WORDS_PER_SECOND = 2.5


@dataclass
class FacelessScriptResult:
    """Результат генерации: запись в БД + сцены для рендер-джоба."""
    script: GeneratedScript
    scenes: list[dict[str, Any]]
    title: str
    caption: Optional[str]
    hashtags: Optional[list[str]]
    estimated_duration: float


def _max_words_per_scene(scene_duration: float) -> int:
    return max(6, int(scene_duration * WORDS_PER_SECOND))


def _clean_hashtags(raw: Any) -> Optional[list[str]]:
    if not isinstance(raw, list):
        return None
    out: list[str] = []
    for h in raw:
        if h is None:
            continue
        s = str(h).strip()
        if not s:
            continue
        if not s.startswith("#"):
            s = "#" + s.lstrip("#")
        out.append(s)
    return out or None


def _normalize_scenes(
    raw: Any,
    *,
    scene_duration: float,
    fallback_query: str,
) -> list[dict[str, Any]]:
    """
    Приводим сцены от LLM к структуре, совместимой со schemas.SceneItem:
      {index, text, duration, background_query, title}
    """
    if not isinstance(raw, list) or not raw:
        raise RuntimeError("LLM не вернул scenes[]")

    scenes: list[dict[str, Any]] = []
    for i, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            continue
        text = (item.get("text") or "").strip()
        if not text:
            continue
        bg_query = (item.get("background_query") or "").strip() or fallback_query
        scenes.append({
            "index": int(item.get("index") or i),
            "text": text,
            "duration": round(float(scene_duration), 1),
            "background_query": bg_query,
            "title": (item.get("on_screen_title") or "").strip() or None,
        })

    if not scenes:
        raise RuntimeError("После нормализации не осталось валидных сцен")

    # переиндексация по порядку
    for new_idx, sc in enumerate(scenes, start=1):
        sc["index"] = new_idx
    return scenes


def _scenes_to_script_text(scenes: list[dict[str, Any]]) -> str:
    """Собираем полный текст озвучки (для GeneratedScript.script_text)."""
    return "\n\n".join(sc["text"] for sc in scenes)


async def generate_faceless_script(
    db: AsyncSession,
    *,
    workspace_id: int,
    topic: str,
    format_key: str,
    language: str = "ru",
    extra_instructions: Optional[str] = None,
    voice_tone: Optional[str] = None,
    scene_count_override: Optional[int] = None,
) -> FacelessScriptResult:
    """
    Сгенерировать faceless-скрипт по теме и формату.

    topic может прийти из любого режима:
      A — ручной ввод пользователя,
      B — заголовок/новость из RSS/Sources,
      C — суть вирусного тренда.
    Генератору источник безразличен.
    """
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("topic пустой")

    preset = get_format(format_key)
    if not preset.available:
        raise ValueError(
            f"Формат '{format_key}' пока недоступен (available=False)."
        )

    scene_count = scene_count_override or preset.scene_count
    tone = voice_tone or preset.tone
    max_words = _max_words_per_scene(preset.scene_duration)

    # добавляем в extra жёсткий лимит слов на сцену (защита тайминга)
    length_rule = (
        f"ВАЖНО ПРО ДЛИНУ: поле text каждой сцены — не длиннее {max_words} слов "
        f"(сцена звучит ~{preset.scene_duration:.0f} сек). Пиши как для "
        f"произнесения вслух: короткие рубленые фразы, без причастных оборотов."
    )
    extra = length_rule + ("\n\n" + extra_instructions if extra_instructions else "")

    builder = get_format_prompt_builder(format_key)
    prompt = builder(
        topic=topic,
        scene_count=scene_count,
        tone=tone,
        language=language,
        extra=extra,
    )
    schema = build_faceless_schema(scene_count)

    llm = get_llm_provider()

    # P3: retry при пустом/кривом ответе LLM (флапает ~1/6 без ретрая).
    # Оборачиваем зов + проверку dict + нормализацию: любой сбой -> повтор.
    fallback_query = topic[:80]  # сток-запрос, если сцена без query
    scenes = None
    last_err: Optional[Exception] = None
    _MAX_ATTEMPTS = 3
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            data = await llm.generate_json(
                prompt,
                schema,
                system_prompt=FACELESS_SYSTEM_PROMPT,
                temperature=0.7,
                max_tokens=4000,
            )
            if not isinstance(data, dict):
                raise RuntimeError("LLM вернул не dict")
            scenes = _normalize_scenes(
                data.get("scenes"),
                scene_duration=preset.scene_duration,
                fallback_query=fallback_query,
            )
            break  # успех — выходим из retry-цикла
        except Exception as e:
            last_err = e
            print(f"⚠️ [script_gen] попытка {attempt}/{_MAX_ATTEMPTS} "
                  f"упала: {e}")
            if attempt == _MAX_ATTEMPTS:
                raise RuntimeError(
                    f"LLM не дал валидный скрипт за {_MAX_ATTEMPTS} "
                    f"попытки: {last_err}")

    # после цикла scenes валиден (иначе был бы raise выше)
    # data доступна из последней успешной попытки
    title = (data.get("title") or topic)[:500]
    hook = (data.get("hook") or "").strip() or (scenes[0]["text"] if scenes else None)
    caption = (data.get("caption") or "").strip() or None
    hashtags = _clean_hashtags(data.get("hashtags"))
    script_text = _scenes_to_script_text(scenes)
    estimated_duration = round(sum(sc["duration"] for sc in scenes), 1)

    # Сохраняем как faceless-скрипт. shot_list = scenes (JSON-колонка).
    script = await create_faceless_script(
        db,
        workspace_id=workspace_id,
        title=title,
        script_text=script_text,
        hook=hook,
        cta=None,
        caption=caption,
        hashtags=hashtags,
        shot_list=scenes,
        estimated_duration=estimated_duration,
        status="draft",
    )

    return FacelessScriptResult(
        script=script,
        scenes=scenes,
        title=title,
        caption=caption,
        hashtags=hashtags,
        estimated_duration=estimated_duration,
    )
