"""Service agent node (plan §5.2) — folds in Eligibility, Checklist Generation,
Office Routing, Journey Simulation, and Missing-Doc Detection.

Builds a structured context (TOON-encoded) for the synthesis step so the answer
is grounded in concrete checklist / office / eligibility data.
"""

from __future__ import annotations

import asyncio

from src.agents.state import GraphState
from src.infrastructure.toon import encode_context
from src.services.checklist_service.eligibility import check_eligibility
from src.services.checklist_service.generator import generate_checklist
from src.services.citizen_service.office_routing import find_offices


async def gather_service_context(state: GraphState) -> None:
    route = state.routes[0] if state.routes else None
    service = route.service if route else None
    if not service:
        # Fall back to knowledge retrieval when no concrete service resolved.
        from src.agents.nodes.knowledge_agent import gather_context

        gather_context(state)
        return

    district = state.meta.get("district")
    checklist, offices = await asyncio.gather(
        generate_checklist(service, district),
        find_offices(service, district),
    )
    eligibility = check_eligibility(service, state.meta.get("profile"))

    def _office_line(o: dict) -> str:
        name = o.get("name") or ""
        d = (o.get("district") or "").strip()
        if not d or (district and d.lower() == district.lower()):
            return name
        return f"{name} — {d}"

    payload = {
        "service": service,
        "district": district or "any",
        "eligibility": eligibility["criteria"],
        "documents": [it["label"] for it in checklist["items"]],
        "community_additions": [
            it["label"] for it in checklist["items"] if it.get("source") == "community"
        ],
        "journey": checklist["journey"],
        "offices": [_office_line(o) for o in offices],
    }
    state.context = encode_context("service_data", payload)
    state.sources = [{"source": "official", "section_title": f"{service} checklist"}]
    state.meta["checklist"] = checklist
    state.meta["offices"] = offices
    state.meta["eligibility"] = eligibility
    state.meta["service"] = service
