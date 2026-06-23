"""MiroFish swarm-simulation client (plan-improvements W7).

MiroFish is a multi-agent "predict anything" engine. We wire it as an OPTIONAL,
manually-selected agent: given a service + context question, it queries a
pre-built simulation's ReportAgent (``POST /api/report/chat``) and returns a
predictive answer. Never runs by default — the citizen explicitly picks it.
"""

from __future__ import annotations

import json
from functools import lru_cache

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)


@lru_cache
def _sim_map() -> dict[str, str]:
    try:
        return {k.lower(): v for k, v in json.loads(settings.mirofish_simulations or "{}").items()}
    except Exception as exc:  # pragma: no cover
        log.debug(f"MIROFISH_SIMULATIONS parse failed: {exc}")
        return {}


def resolve_simulation(hint: str | None) -> str | None:
    """Pick a simulation_id: match a known name in the hint, else the default."""
    sims = _sim_map()
    if not sims:
        return None
    if hint:
        h = hint.lower()
        for name, sid in sims.items():
            if name and name in h:
                return sid
    return next(iter(sims.values()))


def available() -> bool:
    return bool(settings.mirofish_base_url and _sim_map())


async def predict(
    message: str, *, simulation_hint: str | None = None, chat_history: list[dict] | None = None
) -> dict:
    """Return {'response', 'sources', 'simulation_id'} or {'error'}."""
    if not settings.mirofish_base_url:
        return {"error": "MiroFish is not configured."}
    sim_id = resolve_simulation(simulation_hint or message)
    if not sim_id:
        return {"error": "No MiroFish simulation is available."}
    try:
        import httpx

        url = settings.mirofish_base_url.rstrip("/") + "/api/report/chat"
        payload = {
            "simulation_id": sim_id,
            "message": message,
            "chat_history": chat_history or [],
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            body = resp.json()
        if not body.get("success"):
            return {"error": body.get("error", "MiroFish request failed."),
                    "simulation_id": sim_id}
        data = body.get("data", {})
        return {
            "response": data.get("response", ""),
            "sources": data.get("sources", []),
            "tool_calls": data.get("tool_calls", []),
            "simulation_id": sim_id,
        }
    except Exception as exc:
        log.warning(f"MiroFish predict failed: {exc}")
        return {"error": f"MiroFish unavailable: {exc}", "simulation_id": sim_id}
