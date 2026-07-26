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

    async def _visit_plan():
        """Timing guidance is optional enrichment — never fail the answer for it."""
        try:
            from src.services.timing_service.advisor import plan_visit

            return await plan_visit(service, district, language=state.language)
        except Exception:  # pragma: no cover - defensive
            return None

    checklist, offices, visit_plan = await asyncio.gather(
        generate_checklist(service, district),
        find_offices(service, district),
        _visit_plan(),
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

    if visit_plan is not None and visit_plan.available:
        best = visit_plan.recommended_days[0] if visit_plan.recommended_days else None
        # Explicitly labelled inside the context so synthesis cannot mistake a
        # planning estimate for an official requirement.
        payload["visit_timing_estimate_not_official"] = {
            "quieter_days": visit_plan.quietest_weekdays,
            "busiest_days": visit_plan.busiest_weekdays,
            "suggested_next_day": f"{best.weekday} {best.day}" if best else None,
            "arrive_by": visit_plan.arrive_by,
            "token_cutoff": visit_plan.token_cutoff,
            "expected_minutes_at_office": list(visit_plan.expected_on_site_minutes)
            if visit_plan.expected_on_site_minutes else None,
            "typical_trips": visit_plan.typical_trips,
            "warnings": visit_plan.warnings,
        }
        state.meta["visit_plan"] = visit_plan.to_dict()
        # Rendered once here so text-only channels (Telegram/WhatsApp) can append
        # it without rebuilding the plan.
        from src.services.timing_service.advisor import render_text

        state.meta["visit_plan_text"] = render_text(visit_plan, language=state.language)

    state.context = encode_context("service_data", payload)
    # Timing guidance is deliberately NOT added to `sources`: it is planning
    # guidance, not evidence, and must never be cited as a government source.
    state.sources = [{"source": "official", "section_title": f"{service} checklist"}]
    state.meta["checklist"] = checklist
    state.meta["offices"] = offices
    state.meta["eligibility"] = eligibility
    state.meta["service"] = service
