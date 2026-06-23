"""Shared graph state passed between agent nodes (plan §5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Route:
    service: str | None = None
    node: str = "knowledge_agent"
    reason: str = ""


@dataclass
class GraphState:
    # ---- input ----
    message: str
    user_id: str
    session_id: str
    requested_language: str = "auto"
    low_bandwidth: bool = False

    # ---- decision graph ----
    language: str = "en"
    retrieval_query: str = ""
    in_scope: bool = True
    verdict: str = "proceed"  # out_of_scope | cache_hit | proceed
    routes: list[Route] = field(default_factory=list)
    cag_answer: str | None = None

    # ---- main graph ----
    recalled_memory: list[dict] = field(default_factory=list)
    context: str = ""
    sources: list[dict] = field(default_factory=list)
    agent_outputs: dict[str, str] = field(default_factory=dict)
    answer: str = ""

    # ---- routing / observability ----
    route_kind: str = "rag"        # cag | direct | rag | web | community | service | document | guardrail_out | smalltalk
    route_label: str = "RAG · gov KB"

    # ---- bookkeeping ----
    stages: list[dict] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)  # per-stage milliseconds
    meta: dict[str, Any] = field(default_factory=dict)

    def add_stage(self, stage: str, status: str = "done", detail: str = "") -> dict:
        evt = {"type": "stage", "stage": stage, "status": status, "detail": detail}
        self.stages.append(evt)
        return evt
