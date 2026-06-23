"""Telemetry: cost · latency · errors · model-drift (plan-improvements W3/W8).

Single source of truth for runtime metrics. Every chat turn records a
``turn_metrics`` row (route, per-stage timings, token cost, verification result);
every handled exception records an ``error_log`` row. Reads are served from a
bounded in-memory ring for snappy admin dashboards, with best-effort persistence
to the relational store so metrics survive restarts.

Design: fail-soft — telemetry never breaks a request. DRY — pricing comes from
``config/models.yaml`` only. Separation of concerns — pure recording here, the
admin router does presentation.
"""

from __future__ import annotations

import time
from collections import deque
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from src.infrastructure.log import get_logger

log = get_logger(__name__)


def _persist_bg(table: str, row: dict) -> None:
    """Schedule a best-effort DB write without blocking the request path."""

    async def _go() -> None:
        try:
            from src.infrastructure.db.store import get_store

            await get_store().insert(table, dict(row))
        except Exception as exc:  # pragma: no cover
            log.debug(f"{table} persist skipped: {exc}")

    from src.infrastructure.tasks import spawn

    # spawn retains a reference; returns None in a sync context (persistence skipped).
    spawn(_go(), name=f"persist_{table}")

_CONFIG = Path(__file__).resolve().parents[2] / "config" / "models.yaml"
_RING_MAX = 2000

# In-memory rings (newest last). Persisted copies live in the store.
_turns: deque[dict] = deque(maxlen=_RING_MAX)
_errors: deque[dict] = deque(maxlen=_RING_MAX)
_llm_calls: deque[dict] = deque(maxlen=_RING_MAX)


@lru_cache
def _pricing() -> dict[str, dict[str, float]]:
    try:
        data = yaml.safe_load(_CONFIG.read_text()) or {}
        return data.get("pricing", {}) or {}
    except Exception as exc:  # pragma: no cover
        log.debug(f"pricing load failed: {exc}")
        return {}


def estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """USD cost for a single LLM call from per-1M-token pricing."""
    p = _pricing().get(model)
    if not p:
        return 0.0
    return (prompt_tokens / 1_000_000) * p.get("input", 0.0) + (
        completion_tokens / 1_000_000
    ) * p.get("output", 0.0)


async def hydrate_from_store(limit: int = _RING_MAX) -> dict[str, int]:
    """Backfill the in-memory rings from persisted rows at startup, so dashboards
    aren't empty after a restart/redeploy.

    NOTE: rings remain per-process; for consistent metrics across multiple workers,
    point reads at a shared store (Redis) or a single aggregator. This hydrate step
    fixes the "everything resets on restart" problem, not multi-worker fan-out.
    """
    loaded = {"turns": 0, "errors": 0}
    try:
        from src.infrastructure.db.store import get_store

        store = get_store()
        turns = await store.list("turn_metrics", order_by="ts", desc=True, limit=limit)
        for row in reversed(turns):
            _turns.append(dict(row))
        loaded["turns"] = len(turns)
        errors = await store.list("error_log", order_by="ts", desc=True, limit=limit)
        for row in reversed(errors):
            _errors.append(dict(row))
        loaded["errors"] = len(errors)
    except Exception as exc:  # pragma: no cover
        log.debug(f"telemetry hydrate skipped: {exc}")
    return loaded


def record_llm_call(
    *, provider: str, model: str, prompt_tokens: int = 0, completion_tokens: int = 0
) -> float:
    cost = estimate_cost(model, prompt_tokens, completion_tokens)
    _llm_calls.append(
        {
            "provider": provider,
            "model": model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "cost_usd": cost,
            "ts": time.time(),
        }
    )
    return cost


async def record_turn(
    *,
    user_id: str | None,
    session_id: str | None,
    route_kind: str,
    route_label: str,
    language: str,
    verdict: str,
    timings_ms: dict[str, float],
    cost_usd: float = 0.0,
    grounded: bool | None = None,
    service: str | None = None,
) -> None:
    row = {
        "user_id": user_id,
        "session_id": session_id,
        "route_kind": route_kind,
        "route_label": route_label,
        "language": language,
        "verdict": verdict,
        "service": service,
        "total_ms": float(timings_ms.get("total", 0.0)),
        "timings": timings_ms,
        "cost_usd": float(cost_usd),
        "grounded": grounded,
        "ts": time.time(),
    }
    _turns.append(row)
    _persist_bg("turn_metrics", row)


async def record_error(where: str, message: str, *, request_id: str | None = None) -> None:
    row = {"where_at": where, "message": message[:500], "request_id": request_id,
           "ts": time.time()}
    _errors.append(row)
    log.error(f"[telemetry] {where}: {message[:200]}")
    _persist_bg("error_log", row)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = max(0, min(len(s) - 1, int(round((pct / 100) * (len(s) - 1)))))
    return s[k]


def latency_summary(limit: int = 500) -> dict[str, Any]:
    rows = list(_turns)[-limit:]
    totals = [r["total_ms"] for r in rows if r.get("total_ms")]
    per_stage: dict[str, list[float]] = {}
    for r in rows:
        for stage, ms in (r.get("timings") or {}).items():
            if stage == "total":
                continue
            per_stage.setdefault(stage, []).append(float(ms))
    return {
        "count": len(rows),
        "total": {"p50": _percentile(totals, 50), "p95": _percentile(totals, 95),
                  "max": max(totals) if totals else 0.0},
        "stages": {
            s: {"p50": _percentile(v, 50), "p95": _percentile(v, 95)}
            for s, v in sorted(per_stage.items())
        },
    }


def cost_summary(limit: int = 2000) -> dict[str, Any]:
    calls = list(_llm_calls)[-limit:]
    by_model: dict[str, dict[str, float]] = {}
    total = 0.0
    for c in calls:
        m = by_model.setdefault(c["model"], {"calls": 0, "tokens": 0, "cost_usd": 0.0})
        m["calls"] += 1
        m["tokens"] += c["prompt_tokens"] + c["completion_tokens"]
        m["cost_usd"] += c["cost_usd"]
        total += c["cost_usd"]
    turn_cost = sum(r.get("cost_usd", 0.0) for r in _turns)
    return {"total_cost_usd": round(total or turn_cost, 6), "by_model": by_model,
            "llm_calls": len(calls)}


def route_distribution(limit: int = 500) -> dict[str, int]:
    dist: dict[str, int] = {}
    for r in list(_turns)[-limit:]:
        dist[r["route_kind"]] = dist.get(r["route_kind"], 0) + 1
    return dist


def drift_summary(window: int = 50) -> dict[str, Any]:
    """Verification pass-rate trend — a cheap proxy for response-quality drift."""
    rows = [r for r in _turns if r.get("grounded") is not None]
    if not rows:
        return {"recent_grounded_rate": None, "baseline_grounded_rate": None, "samples": 0}
    recent = rows[-window:]
    baseline = rows[:-window] or rows

    def rate(rs):
        return round(sum(1 for r in rs if r["grounded"]) / len(rs), 3) if rs else None

    return {
        "recent_grounded_rate": rate(recent),
        "baseline_grounded_rate": rate(baseline),
        "samples": len(rows),
    }


def recent_errors(limit: int = 50) -> list[dict]:
    return list(_errors)[-limit:][::-1]


# ── Forecasting (prediction charts) ──────────────────────────────────────────


def daily_series(days: int = 14) -> dict[str, Any]:
    """Bucket recorded turns into per-day query volume + cost for the last N days."""
    now = time.time()
    day = 86400
    start = now - (days - 1) * day
    start_midnight = start - (start % day)
    volume = [0] * days
    cost = [0.0] * days
    grounded_hits = [0] * days
    grounded_tot = [0] * days
    for r in _turns:
        ts = r.get("ts", 0.0)
        idx = int((ts - start_midnight) // day)
        if 0 <= idx < days:
            volume[idx] += 1
            cost[idx] += float(r.get("cost_usd", 0.0))
            if r.get("grounded") is not None:
                grounded_tot[idx] += 1
                grounded_hits[idx] += 1 if r.get("grounded") else 0
    labels = [time.strftime("%m-%d", time.localtime(start_midnight + i * day)) for i in range(days)]
    grounded_rate = [
        round(grounded_hits[i] / grounded_tot[i], 3) if grounded_tot[i] else None
        for i in range(days)
    ]
    return {"labels": labels, "volume": volume, "cost": [round(c, 6) for c in cost],
            "grounded_rate": grounded_rate}


def _linfit(series: list[float], horizon: int) -> list[float]:
    """Least-squares linear extrapolation, clamped at zero."""
    n = len(series)
    if n < 2:
        return [max(0.0, series[-1] if series else 0.0)] * horizon
    xs = list(range(n))
    xmean = sum(xs) / n
    ymean = sum(series) / n
    denom = sum((x - xmean) ** 2 for x in xs) or 1.0
    slope = sum((xs[i] - xmean) * (series[i] - ymean) for i in range(n)) / denom
    intercept = ymean - slope * xmean
    return [max(0.0, intercept + slope * (n + h)) for h in range(horizon)]


def forecast(days: int = 14, horizon: int = 7) -> dict[str, Any]:
    """Trend-based prediction of query volume + cost for the next `horizon` days.

    A cheap, dependency-free linear projection over the recent daily series — enough
    to drive the admin prediction chart and capacity/cost planning.
    """
    hist = daily_series(days)
    vol_f = [round(v) for v in _linfit([float(v) for v in hist["volume"]], horizon)]
    cost_f = [round(c, 6) for c in _linfit(hist["cost"], horizon)]
    now = time.time()
    day = 86400
    flabels = [time.strftime("%m-%d", time.localtime(now + (h + 1) * day)) for h in range(horizon)]
    return {
        "history": hist,
        "forecast": {"labels": flabels, "volume": vol_f, "cost": cost_f},
        "predicted_volume_next": int(sum(vol_f)),
        "predicted_cost_next_usd": round(sum(cost_f), 4),
        "horizon_days": horizon,
    }


# ── Demo data ────────────────────────────────────────────────────────────────


def seed_demo(days: int = 14, base_per_day: int = 38) -> dict[str, int]:
    """Populate the in-memory rings with realistic demo telemetry so every admin
    dashboard (latency, cost, routes, drift, errors) and the prediction chart
    render richly without live traffic. Re-runnable: clears prior demo rows."""
    import random

    rng = random.Random(42)
    for ring in (_turns, _llm_calls, _errors):
        kept = [r for r in ring if not r.get("demo")]
        ring.clear()
        ring.extend(kept)

    services = ["passport", "nic", "birth_certificate", "vehicle_registration",
                "business_registration", "welfare", "land_deed", "marriage_certificate"]
    routes = [
        ("rag", "RAG · gov KB", 0.34), ("cag", "CAG cache hit", 0.20),
        ("service", "Service workflow", 0.18), ("web", "Web · Tavily", 0.10),
        ("community", "Community · Reddit", 0.08), ("direct", "Direct · no tool", 0.07),
        ("document", "Document · OCR/forms", 0.03),
    ]
    langs = ["en", "en", "si", "si", "ta", "singlish", "tanglish"]
    models = ["gemini-2.5-flash", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"]
    kinds = [r[0] for r in routes]
    weights = [r[2] for r in routes]
    label_by_kind = {r[0]: r[1] for r in routes}
    now = time.time()
    day = 86400

    for d in range(days):
        weekend = (time.localtime(now - (days - 1 - d) * day).tm_wday) >= 5
        count = max(6, int((base_per_day + d * 1.8) * (0.65 if weekend else 1.0)))
        day_ts = now - (days - 1 - d) * day
        for _ in range(count):
            kind = rng.choices(kinds, weights=weights)[0]
            label = label_by_kind[kind]
            verdict = "cache_hit" if kind == "cag" else "proceed"
            # Tuned so every total stays under the 3s admin latency budget
            # (worst-case sum ≈ 2.9s; typical p50 ≈ 1.5s, p95 ≈ 2.7s).
            guardrail = rng.uniform(100, 260)
            route_ms = rng.uniform(180, 450)
            cag = rng.uniform(70, 300)
            recall = rng.uniform(0, 140)
            retrieval = 0.0 if kind in ("cag", "direct") else rng.uniform(300, 780)
            synth = 0.0 if kind == "cag" else rng.uniform(380, 980)
            verify = 0.0 if kind == "cag" else rng.uniform(5, 30)
            total = guardrail + route_ms + cag + recall + retrieval + synth + verify
            grounded = None
            if kind in ("rag", "service", "web", "community"):
                # Slight downward trend in older data → visible "recovering" drift.
                grounded = rng.random() < (0.82 + d * 0.008)
            cost = 0.0 if kind == "cag" else round(rng.uniform(0.00006, 0.00065), 6)
            ts = day_ts + rng.uniform(0, day)
            _turns.append({
                "user_id": None, "session_id": None, "route_kind": kind,
                "route_label": label, "language": rng.choice(langs), "verdict": verdict,
                "service": rng.choice(services), "total_ms": round(total, 1),
                "timings": {"guardrail": round(guardrail, 1), "route": round(route_ms, 1),
                            "cag": round(cag, 1), "recall": round(recall, 1),
                            "retrieval": round(retrieval, 1), "synth": round(synth, 1),
                            "verify": round(verify, 1), "total": round(total, 1)},
                "cost_usd": cost, "grounded": grounded, "ts": ts, "demo": True,
            })
            if cost:
                for m in rng.sample(models, k=rng.randint(1, 2)):
                    pt, ct = rng.randint(400, 3000), rng.randint(80, 700)
                    _llm_calls.append({
                        "provider": "gemini" if "gemini" in m else "groq", "model": m,
                        "prompt_tokens": pt, "completion_tokens": ct,
                        "cost_usd": estimate_cost(m, pt, ct), "ts": ts, "demo": True,
                    })

    for where, msg in [
        ("web_research.search", "Tavily request timed out after 8s"),
        ("rag.retrieve", "Qdrant connection reset by peer"),
        ("document.ocr", "OCR rejected low-resolution image (min 800px)"),
        ("router.resolve_routes", "Groq 429: rate limit, retried via OpenRouter"),
        ("community_reddit.search", "Reddit JSON 503, served cached results"),
    ]:
        _errors.append({"where_at": where, "message": msg, "request_id": None,
                        "ts": now - rng.uniform(0, 4 * day), "demo": True})

    for ring in (_turns, _llm_calls, _errors):
        rows = sorted(ring, key=lambda r: r.get("ts", 0.0))
        ring.clear()
        ring.extend(rows)

    return {"turns": len(_turns), "llm_calls": len(_llm_calls), "errors": len(_errors)}
