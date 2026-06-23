"""LangGraph topology introspection (plan §14) — Mermaid + structured JSON."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["introspection"])

_NODES = {
    "decision": ["guardrail", "router", "cag", "language"],
    "main": ["recall", "supervisor", "knowledge_agent", "service_agent",
             "document_agent", "profile_agent", "direct_agent", "merge", "save_memory"],
}

_MERMAID = """graph TD
  START([citizen turn]) --> DG{decision graph}
  DG -->|guardrail ∥ router ∥ CAG ∥ language| DECIDE{verdict}
  DECIDE -->|out_of_scope| REFUSE[polite refusal]
  DECIDE -->|cache_hit| CAG[CAG answer]
  DECIDE -->|proceed| RECALL[recall memory]
  RECALL --> SUP[supervisor]
  SUP --> KA[knowledge_agent]
  SUP --> SA[service_agent]
  SUP --> DA[document_agent]
  SUP --> PA[profile_agent]
  SUP --> DIR[direct_agent]
  KA --> MERGE[merge_responses]
  SA --> MERGE
  DA --> MERGE
  PA --> MERGE
  DIR --> MERGE
  MERGE --> SAVE[save_memory]
  SAVE --> END([response])
"""


@router.get("/graph")
async def graph():
    return {"mermaid": _MERMAID, "nodes": _NODES}
