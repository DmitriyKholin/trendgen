"""Улучшенный trend_score (шаг 3.3).

Оцениваем не абсолютную популярность, а ПРИГОДНОСТЬ ролика для нас:

    score = velocity*0.3 + engagement*0.25 + creator_outlier*0.25 + brand_relevance*0.2

Каждый компонент нормирован в 0..100, итог — тоже 0..100.

Компоненты:
  • velocity        — скорость набора реакций с учётом свежести
                      (engagements за день жизни ролика, лог-шкала).
  • engagement      — вовлечённость: ER по views там, где им доверяем (tiktok),
                      иначе лог-шкала по (likes + 2*comments).
  • creator_outlier — аномальность ОТНОСИТЕЛЬНО автора (viral multiplier
                      по медиане просмотров из CreatorStats).
  • brand_relevance — близость темы ролика к профилю бренда.
                      Сейчас: дешёвая текстовая эвристика (keyword overlap).
                      Позже (3.3b): заменяется на pgvector-близость БЕЗ смены
                      формулы — достаточно переопределить brand_relevance_score().

Точка входа:
    compute_trend_score(item, *, creator_stats=None, brand=None) -> ScoreResult

ScoreResult.total       — итоговый балл 0..100 (кладём в TrendItem.trend_score)
ScoreResult.breakdown   — разбивка по компонентам (уходит на фронт в тултип)
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

# Веса формулы (сумма = 1.0)
W_VELOCITY = 0.30
W_ENGAGEMENT = 0.25
W_CREATOR_OUTLIER = 0.25
W_BRAND_RELEVANCE = 0.20

# Платформы, где полю views можно доверять для ER.
VIEWS_TRUSTED = {"tiktok"}

# Нейтральный релевантности-балл, когда бренд не задан / нет текста.
BRAND_NEUTRAL = 50.0


@dataclass
class ScoreResult:
    total: float
    breakdown: dict[str, Any] = field(default_factory=dict)


def _get(obj: Any, name: str, default=0):
    val = getattr(obj, name, default)
    return val if val is not None else default


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def _days_alive(published_at: Optional[datetime]) -> float:
    """Возраст ролика в днях (минимум 1, чтобы не делить на 0)."""
    if not published_at:
        return 3.0  # неизвестно — считаем "средне-свежим"
    now = datetime.now(timezone.utc)
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    days = (now - published_at).total_seconds() / 86400.0
    return max(days, 1.0)


# ---------------------------------------------------------------------------
# Компоненты (каждый возвращает 0..100)
# ---------------------------------------------------------------------------

def velocity_score(item: Any) -> float:
    """Скорость набора реакций с учётом свежести.

    engagements_per_day = (likes + comments + shares + saves) / days_alive
    Лог-шкала: ~10/день -> 25, ~100/день -> 50, ~10k/день -> 100.
    """
    eng = _get(item, "likes") + _get(item, "comments") + _get(item, "shares") + _get(item, "saves")
    if eng <= 0:
        return 0.0
    per_day = eng / _days_alive(_get(item, "published_at", None))
    return _clamp(math.log10(per_day + 1) * 25.0)


def engagement_score(item: Any, platform: str) -> float:
    """Вовлечённость (0..100).

    trust_views -> ER = (likes+comments)/views*100, где 10% ER = 100 баллов.
    иначе -> лог-шкала по (likes + 2*comments).
    """
    likes = _get(item, "likes")
    comments = _get(item, "comments")
    views = _get(item, "views")

    if platform in VIEWS_TRUSTED and views > 0:
        er = (likes + comments) / views * 100.0
        return _clamp(er * 10.0)

    base = likes + comments * 2
    if base <= 0:
        return 0.0
    # ~30 -> 25, ~1000 -> 50, ~1M -> 100
    return _clamp(math.log10(base + 1) * 16.0)


def creator_outlier_score(item: Any, creator_stats: Any) -> tuple[float, Optional[float]]:
    """Аномальность относительно автора (0..100) + сам множитель.

    multiplier = views / median_views(author).
    ×1 -> 40, ×3 -> ~66, ×10 -> ~90, ×30+ -> 100.
    Если baseline нет — нейтральные 40 (не штрафуем и не поощряем).
    """
    if not creator_stats:
        return 40.0, None
    median = _get(creator_stats, "median_views", 0.0)
    if not median or median <= 0:
        return 40.0, None
    views = _get(item, "views")
    if views <= 0:
        return 40.0, None
    mult = views / median
    if mult <= 0:
        return 40.0, round(mult, 2)
    score = _clamp(40.0 + math.log10(mult + 0.1) * 55.0 + 22.0)
    return score, round(mult, 2)


_WORD_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9]{3,}")

_STOP = {
    "and", "the", "for", "you", "your", "this", "that", "with", "are", "was",
    "как", "что", "это", "для", "или", "так", "все", "уже", "нас", "вам",
    "они", "оно", "его", "нет", "там", "тут", "нам", "под", "над", "при",
}


def _tokens(text: Optional[str]) -> set[str]:
    if not text:
        return set()
    return {w.lower() for w in _WORD_RE.findall(text) if w.lower() not in _STOP}


def _brand_keywords(brand: Any) -> set[str]:
    """Собирает ключевые слова из профиля бренда."""
    parts: list[str] = []
    for attr in ("name", "niche", "target_audience", "tone_of_voice"):
        v = getattr(brand, attr, None)
        if isinstance(v, str):
            parts.append(v)
    for attr in ("products", "content_goals", "preferred_formats"):
        v = getattr(brand, attr, None)
        if isinstance(v, (list, tuple)):
            parts.extend(str(x) for x in v)
        elif isinstance(v, str):
            parts.append(v)
    return _tokens(" ".join(parts))


def brand_relevance_score(item: Any, brand: Any) -> float:
    """Близость темы ролика к бренду (0..100).

    ⚠️ 3.3a: дешёвая текстовая эвристика (keyword overlap caption↔brand).
    ⚠️ 3.3b: здесь будет pgvector-близость эмбеддингов. Формула не изменится.

    Нет бренда / нет текста -> нейтральные 50.
    """
    if not brand:
        return BRAND_NEUTRAL

    brand_kw = _brand_keywords(brand)
    if not brand_kw:
        return BRAND_NEUTRAL

    text_parts = [
        _get(item, "caption", "") or "",
        _get(item, "visual_description", "") or "",
    ]
    item_kw = _tokens(" ".join(text_parts))
    if not item_kw:
        return BRAND_NEUTRAL

    overlap = brand_kw & item_kw
    if not overlap:
        return 20.0  # текст есть, но с брендом не пересёкся — низкая релевантность

    # доля бренд-слов, встреченных в ролике
    ratio = len(overlap) / max(len(brand_kw), 1)
    # 1 совпадение уже даёт заметный буст, дальше растёт к 100
    return _clamp(45.0 + ratio * 120.0 + min(len(overlap), 5) * 3.0)


# ---------------------------------------------------------------------------
# Главная функция
# ---------------------------------------------------------------------------

def compute_trend_score(
    item: Any,
    *,
    creator_stats: Any = None,
    brand: Any = None,
) -> ScoreResult:
    """Считает итоговый trend_score и разбивку по компонентам.

    item — TrendItem (или совместимый объект с полями метрик/дат/текста).
    creator_stats — CreatorStats автора (или None).
    brand — BrandProfile воркспейса (или None).
    """
    platform = (_get(item, "platform", "") or "").lower()

    v = velocity_score(item)
    e = engagement_score(item, platform)
    c, mult = creator_outlier_score(item, creator_stats)
    b = brand_relevance_score(item, brand)

    total = (
        v * W_VELOCITY
        + e * W_ENGAGEMENT
        + c * W_CREATOR_OUTLIER
        + b * W_BRAND_RELEVANCE
    )
    total = round(_clamp(total), 1)

    breakdown = {
        "velocity": round(v, 1),
        "engagement": round(e, 1),
        "creator_outlier": round(c, 1),
        "brand_relevance": round(b, 1),
        "weights": {
            "velocity": W_VELOCITY,
            "engagement": W_ENGAGEMENT,
            "creator_outlier": W_CREATOR_OUTLIER,
            "brand_relevance": W_BRAND_RELEVANCE,
        },
        "creator_multiplier": mult,
    }

    return ScoreResult(total=total, breakdown=breakdown)
