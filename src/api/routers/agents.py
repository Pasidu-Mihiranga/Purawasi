"""Manually-selectable specialist agents (plan-improvements W7).

MiroFish is an optional, user-selected predictive agent — not part of the default
chat graph. The UI offers it explicitly; this endpoint runs it on demand.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.deps import Identity, get_identity
from src.infrastructure.integrations import mirofish

router = APIRouter(prefix="/agents", tags=["agents"])


class MiroFishIn(BaseModel):
    message: str
    simulation_hint: str | None = None
    chat_history: list[dict] | None = None


@router.get("/mirofish/status")
async def mirofish_status():
    return {"available": mirofish.available()}


@router.post("/mirofish")
async def run_mirofish(body: MiroFishIn, identity: Identity = Depends(get_identity)):
    result = await mirofish.predict(
        body.message, simulation_hint=body.simulation_hint, chat_history=body.chat_history
    )
    return result
