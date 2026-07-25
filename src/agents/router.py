"""Router / Service Resolution agent (plan §5.1).

Maps a request → target service + route(s). Returns a ``MultiRouteDecision`` so
compound queries fan out. Llama 3.3 70B on Groq, with a keyword fallback.
"""

from __future__ import annotations

import json

from src.agents.prompts import ROUTER_PROMPT
from src.agents.state import Route
from src.infrastructure.log import get_logger

log = get_logger(__name__)

_SERVICE_KEYWORDS = {
    "passport": ["passport", "travel document", "ගමන් බලපත", "கடவுச்சீட்டு"],
    "nic": ["nic", "national identity", "id card", "හැඳුනුම්පත", "அடையாள அட்டை"],
    "birth_certificate": ["birth certificate", "birth cert", "උපත් සහතික", "பிறப்பு"],
    "marriage_certificate": ["marriage", "wedding", "විවාහ", "திருமண"],
    "land_deed": ["land", "deed", "inherit", "ඉඩම්", "நிலம்"],
    "vehicle_registration": ["vehicle", "revenue license", "car", "motor", "වාහන", "வாகன"],
    "business_registration": ["business", "company", "ව්‍යාපාර", "வணிக"],
    "divisional_secretariat": ["divisional secretariat", "grama niladhari", "ප්‍රාදේශීය"],
    "welfare": ["welfare", "samurdhi", "aswesuma", "සුභසාධන", "நலன்"],
    "pensions": ["pension", "retirement", "විශ්‍රාම", "ஓய்வூதிய"],
    "driving_licence": ["driving licence", "driving license", "driver", "learner permit",
                        "රියදුරු බලපත", "ஓட்டுநர் உரிமம்"],
    "police_clearance": ["police clearance", "police report", "character certificate",
                         "පොලිස් නිශ්කාශන", "காவல்துறை சான்றிதழ்"],
    "dual_citizenship": ["dual citizenship", "citizenship", "ද්විත්ව පුරවැසි", "இரட்டை குடியுரிமை"],
    "death_certificate": ["death certificate", "death cert", "මරණ සහතික", "இறப்பு சான்றிதழ்"],
    "visa": ["visa", "eta", "immigration visa", "visit visa", "වීසා", "விசா"],
    "ird_tax": ["income tax", "tin number", "inland revenue", "vat", "ආදායම් බදු", "வருமான வரி"],
    "epf_etf": ["epf", "etf", "provident fund", "භාරකාර අරමුදල", "சேமலாப நிதி"],
    "exams": ["exam result", "o/l result", "a/l result", "ol result", "al result",
              "විභාග ප්‍රතිඵල", "பரீட்சை முடிவு"],
    "foreign_employment": ["foreign employment", "slbfe", "work abroad", "විදේශ රැකියා",
                           "வெளிநாட்டு வேலை"],
    "gn_certificate": ["residence certificate", "income certificate",
                       "පදිංචි සහතික", "வசிப்பிட சான்றிதழ்"],
    "name_change": ["name change", "amend nic", "correct name", "නාම සංශෝධන", "பெயர் மாற்றம்"],
    "attestation": ["attestation", "legalization", "legalisation", "consular",
                    "සත්‍යාපනය", "சான்றொப்பம்"],
    "legal_aid": ["legal aid", "free lawyer", "legal assistance", "නීති ආධාර", "சட்ட உதவி"],
    "senior_citizen": ["senior citizen", "elders card", "elderly", "වැඩිහිටි", "மூத்த குடிமகன்"],
}

_NODE_BY_INTENT = {
    "checklist": "service_agent",
    "eligible": "service_agent",
    "office": "service_agent",
    "where": "service_agent",
    "journey": "service_agent",
    "step": "service_agent",
    "document": "document_agent",
    "upload": "document_agent",
    "form": "document_agent",
    "status": "profile_agent",
    "my application": "profile_agent",
}


_SERVICE_INTENT = (
    "how", "what", "need", "want", "change", "renew", "apply", "get", "documents",
    "requirements", "process", "procedure", "where", "steps", "cost", "fee", "office",
)


def _pick_node(text: str) -> str:
    for intent, n in _NODE_BY_INTENT.items():
        if intent in text:
            return n
    if any(w in text for w in _SERVICE_INTENT):
        return "service_agent"
    return "knowledge_agent"


def _heuristic_routes(message: str) -> list[Route]:
    text = message.lower()
    routes: list[Route] = []
    for service, kws in _SERVICE_KEYWORDS.items():
        if any(k in text for k in kws):
            routes.append(
                Route(service=service, node=_pick_node(text), reason="keyword match")
            )
    if not routes:
        node = "direct_agent" if len(text.split()) <= 3 else "knowledge_agent"
        routes.append(Route(service=None, node=node, reason="default"))
    return routes


def _heuristic_confident(routes: list[Route]) -> bool:
    """True when keyword routing found a concrete service — safe to skip router LLM."""
    return len(routes) == 1 and routes[0].service is not None


def resolve_routes(message: str) -> list[Route]:
    heuristic = _heuristic_routes(message)
    if _heuristic_confident(heuristic):
        return heuristic
    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_router_llm

        llm = get_router_llm()
        resp = llm.invoke([HumanMessage(content=ROUTER_PROMPT.format(message=message))])
        raw = (resp.content or "").strip()
        start, end = raw.find("{"), raw.rfind("}")
        data = json.loads(raw[start : end + 1])
        routes = [
            Route(
                service=r.get("service") if r.get("service") != "general" else None,
                node=r.get("node", "knowledge_agent"),
                reason=r.get("reason", ""),
            )
            for r in data.get("routes", [])
        ]
        return routes or _heuristic_routes(message)
    except Exception as exc:
        log.debug(f"Router LLM unavailable, using heuristic: {exc}")
        return _heuristic_routes(message)


def resolve_routes_heuristic(message: str) -> list[Route]:
    """Deterministic route fallback for a slow/unavailable router provider."""
    return _heuristic_routes(message)
