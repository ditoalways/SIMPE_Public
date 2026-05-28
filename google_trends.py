"""Consulta de interés de búsqueda en Google Trends (vía pytrends, sin API REST oficial)."""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta
from threading import Lock
from typing import Any, Optional

_cache_lock = Lock()
_cache: dict[str, tuple[float, dict[str, Any]]] = {}
CACHE_TTL_SEC = int(os.getenv("TRENDS_CACHE_TTL_SEC", "3600"))


def _cache_get(key: str) -> Optional[dict[str, Any]]:
    with _cache_lock:
        row = _cache.get(key)
    if not row:
        return None
    ts, data = row
    if time.time() - ts > CACHE_TTL_SEC:
        return None
    return data


def _cache_set(key: str, data: dict[str, Any]) -> None:
    with _cache_lock:
        _cache[key] = (time.time(), data)


def _week_labels_from_today(weeks: int) -> list[str]:
    today = datetime.now().date()
    labels: list[str] = []
    for i in range(weeks - 1, -1, -1):
        d = today - timedelta(days=i * 7)
        iso = d.isocalendar()
        labels.append(f"{iso.year}-W{iso.week:02d}")
    return labels


def _align_to_week_labels(
    raw_labels: list[str],
    raw_values: list[float],
    target_labels: list[str],
) -> list[Optional[float]]:
    by_week: dict[str, float] = {}
    for lbl, val in zip(raw_labels, raw_values):
        by_week[lbl] = val
    return [by_week.get(w) for w in target_labels]


def fetch_interest_weekly(
    keyword: str,
    *,
    weeks: int = 12,
    geo: Optional[str] = None,
) -> dict[str, Any]:
    """
    Devuelve labels semanales y valores 0–100 (índice relativo de Google Trends).
    """
    geo = geo if geo is not None else os.getenv("TRENDS_GEO", "CO")
    cache_key = f"{keyword}|{weeks}|{geo}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    target_labels = _week_labels_from_today(weeks)
    empty = {
        "labels": target_labels,
        "data": [None] * len(target_labels),
        "keyword": keyword,
        "available": False,
        "message": "Sin datos de Google Trends en este momento.",
    }

    try:
        from pytrends.request import TrendReq
    except ImportError:
        empty["message"] = "Instala pytrends: pip install pytrends"
        return empty

    try:
        pytrends = TrendReq(hl="es", tz=300)
        timeframe = f"today {max(weeks, 3)}-m"
        pytrends.build_payload([keyword], timeframe=timeframe, geo=geo)
        df = pytrends.interest_over_time()
    except Exception as exc:  # noqa: BLE001 — servicio externo
        empty["message"] = f"No se pudo consultar Trends: {exc}"
        _cache_set(cache_key, empty)
        return empty

    if df is None or df.empty or keyword not in df.columns:
        _cache_set(cache_key, empty)
        return empty

    weekly: dict[str, list[float]] = {}
    for idx, row in df.iterrows():
        if hasattr(idx, "isocalendar"):
            iso = idx.isocalendar()
            wk = f"{iso.year}-W{iso.week:02d}"
        else:
            wk = str(idx)[:10]
        weekly.setdefault(wk, []).append(float(row[keyword]))

    trend_labels = sorted(weekly.keys())[-weeks:]
    trend_values = [
        round(sum(weekly[w]) / len(weekly[w]), 1) if weekly.get(w) else 0.0 for w in trend_labels
    ]
    aligned = _align_to_week_labels(trend_labels, trend_values, target_labels)
    filled = [v if v is not None else 0.0 for v in aligned]

    result = {
        "labels": target_labels,
        "data": filled,
        "keyword": keyword,
        "available": True,
        "message": "",
    }
    _cache_set(cache_key, result)
    return result
