"""Knowledge agent node (plan §5.2) — folds in Retrieval/Policy-Evidence, Web
Research, and Q&A. Retrieves from the gov KB (+ optional web), builds a context
block, and exposes a streaming synthesis generator."""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator

from src.agents.prompts import NO_CONTEXT_PROMPT, SYNTHESIS_PROMPT
from src.agents.state import GraphState
from src.infrastructure.config import settings
from src.infrastructure.log import get_logger
from src.services.chat_service import rag
from src.services.chat_service.community_reddit import format_reddit, search_reddit
from src.services.chat_service.web_research import format_web, search

log = get_logger(__name__)

# Cues that the citizen wants real-world experiences, not just the official rule.
_COMMUNITY_CUES = (
    "experience", "anyone", "is it just me", "is it normal", "how long", "delay",
    "took", "real", "actually", "tip", "tips", "advice", "story", "problem with",
    "anyone else", "worth it", "fast track", "agent",
)


def _wants_community(message: str) -> bool:
    text = (message or "").lower()
    return any(cue in text for cue in _COMMUNITY_CUES)


_TERM_RE = re.compile(r"[a-z඀-෿஀-௿]{3,}")
# Generic words that don't indicate topical relevance (so they don't inflate overlap).
_STOPWORDS = frozenset({
    "the", "and", "for", "you", "your", "how", "what", "where", "can", "need", "want",
    "apply", "get", "with", "from", "this", "that", "are", "any", "about", "please",
    "sri", "lanka", "lankan", "government", "service", "services", "document", "documents",
})


def _kb_relevance(query: str, chunks: list) -> float:
    """Fraction of meaningful query terms present in the top retrieved chunk.

    RRF fuses ranks and normalizes the top score to ~1.0, so the fused score can't
    tell an on-topic match from a nearest-but-wrong one. A cheap lexical-overlap
    check on the best chunk catches the off-topic case (e.g. 'driving licence'
    matching a passport doc) so we can fall back to web/community."""
    if not chunks:
        return 0.0
    q_terms = {t for t in _TERM_RE.findall((query or "").lower()) if t not in _STOPWORDS}
    if not q_terms:
        return 1.0  # nothing distinctive to judge — trust retrieval
    top = (chunks[0].text or "").lower()
    return sum(1 for t in q_terms if t in top) / len(q_terms)


def gather_context(state: GraphState) -> None:
    """Populate state.context and state.sources from RAG (+ web + community)."""
    service = state.routes[0].service if state.routes else None
    district = state.meta.get("district")
    query = state.retrieval_query or state.message
    chunks = rag.retrieve(query, service=service, district=district)
    context = rag.format_context(chunks)
    sources = [c.citation() for c in chunks]

    # KB is "weak" when it returned little, or when the best match shares almost no
    # terms with the query (a nearest-but-wrong hit for an uncovered service). In
    # both cases augment with the open web so the citizen isn't given a confidently
    # wrong official answer for something the KB doesn't actually cover.
    kb_weak = len(chunks) < 2 or _kb_relevance(query, chunks) < 0.18

    if kb_weak:
        web = search(query)
        if web:
            context = (context + "\n\n" + format_web(web)).strip()
            sources += [{"source": "web", "source_url": w.url} for w in web]

    # Add community (Reddit) advice when the citizen asks for real experiences or
    # when the KB is thin/off-topic — kept clearly separated from official guidance.
    if not state.low_bandwidth and (_wants_community(state.message) or kb_weak):
        community = search_reddit(state.retrieval_query or state.message)
        if community:
            context = (context + "\n\n" + format_reddit(community)).strip()
            sources += [
                {"source": "community", "source_url": c.url, "section_title": c.title}
                for c in community
            ]

    state.context = context
    state.sources = sources


def _memory_text(state: GraphState) -> str:
    lines = [f"- {m.get('text', m)}" for m in (state.recalled_memory or [])[:5]]
    # Answers the citizen gave to earlier follow-up questions ("this is a
    # renewal", "it was lost"). Without these the question was pointless.
    slots = state.meta.get("slots") or {}
    for name, value in sorted(slots.items()):
        lines.append(f"- {name.replace('_', ' ')}: {value.replace('_', ' ')}")
    return "\n".join(lines) if lines else "(none)"


async def synthesize(state: GraphState) -> AsyncIterator[str]:
    """Stream the final answer. Falls back to extractive/templated answers when
    no synthesis LLM is configured."""
    has_context = bool(state.context.strip())
    if has_context:
        prompt = SYNTHESIS_PROMPT.format(
            language=state.language,
            context=state.context,
            memory=_memory_text(state),
            district=state.meta.get("district") or "not specified",
            message=state.message,
        )
    else:
        prompt = NO_CONTEXT_PROMPT.format(language=state.language, message=state.message)

    from langchain_core.messages import HumanMessage

    # Fail over across providers before ever resorting to the canned template, so a
    # bad/rotated key on the primary (e.g. Gemini 401) doesn't silently degrade
    # every answer to "see the checklist below". Only the message body is yielded;
    # NOTE: never pass stream_usage=True — Gemini's client rejects it.
    produced = False
    for get_llm in _SYNTH_LLMS:
        try:
            llm = get_llm()
        except Exception:
            continue
        if llm is None:
            continue
        try:
            async with asyncio.timeout(settings.model_call_timeout_seconds):
                async for chunk in llm.astream([HumanMessage(content=prompt)]):
                    text = getattr(chunk, "content", "") or ""
                    if text:
                        produced = True
                        yield text
                    usage = getattr(chunk, "usage_metadata", None)
                    if usage:
                        state.meta["usage"] = {
                            "input_tokens": usage.get("input_tokens", 0),
                            "output_tokens": usage.get("output_tokens", 0),
                        }
            if produced:
                return
        except Exception as exc:
            if produced:
                # Already streamed part of an answer — don't restart on another LLM.
                return
            log.warning(f"Synthesis via {getattr(get_llm, '__name__', '?')} failed ({exc}); trying next")
            continue

    # Every provider failed — last-resort templated answer.
    async for tok in _fallback_stream(state, has_context):
        yield tok


def _primary_llm():
    from src.infrastructure.llm.provider import get_chat_llm

    return get_chat_llm()


def _fast_llm():
    from src.infrastructure.llm.provider import get_fast_chat_llm

    return get_fast_chat_llm()


# Ordered provider chain for synthesis: primary (Gemini) → fast (Groq/OpenRouter).
_SYNTH_LLMS = (_primary_llm, _fast_llm)


# Localized fallback copy so a non-English query never gets an English fallback
# when the synthesis LLM is unavailable (plan §6, language consistency).
_FALLBACK_NO_INFO = {
    "en": "I don't have specific information indexed for that yet. Please check with "
    "the relevant Sri Lankan government department, or try rephrasing your question "
    "about a specific service (passport, NIC, certificates, etc.).",
    "si": "ඒ සඳහා නිශ්චිත තොරතුරු තවම මා සතුව නැත. කරුණාකර අදාළ ශ්‍රී ලංකා රාජ්‍ය "
    "දෙපාර්තමේන්තුවෙන් විමසන්න, නැතහොත් නිශ්චිත සේවාවක් (ගමන් බලපත්‍ර, හැඳුනුම්පත්, සහතික "
    "ආදිය) ගැන ඔබේ ප්‍රශ්නය නැවත සඳහන් කරන්න.",
    "ta": "அதற்கான குறிப்பிட்ட தகவல் இன்னும் என்னிடம் இல்லை. தயவுசெய்து சம்பந்தப்பட்ட இலங்கை "
    "அரசு திணைக்களத்துடன் சரிபார்க்கவும், அல்லது ஒரு குறிப்பிட்ட சேவை (கடவுச்சீட்டு, அடையாள "
    "அட்டை, சான்றிதழ்கள் போன்றவை) பற்றி உங்கள் கேள்வியை மீண்டும் கேளுங்கள்.",
}
_FALLBACK_NO_INFO["singlish"] = (
    "Eka gana mata thama nishchitha thorathuru nae. Karunakara adala Sri Lanka rajaye "
    "departmente vimasanna, naththan nishchitha sewawak (passport, NIC, certificates) "
    "gana obe prashnaya aluth widihata ahanna."
)
_FALLBACK_NO_INFO["tanglish"] = (
    "Atharkaana kurippitta thagaval ippo ennidam illai. Thayavuseydhu sambandhappatta "
    "Sri Lanka arasu departmentudan paarungal, allathu oru kurippitta service (passport, "
    "NIC, certificates) patri ungal kelviyai meendum kelungal."
)
_FALLBACK_VERIFY = {
    "en": "Please confirm the latest details with the relevant department, as procedures and fees can change.",
    "si": "ක්‍රියා පටිපාටි සහ ගාස්තු වෙනස් විය හැකි බැවින්, නවතම තොරතුරු අදාළ දෙපාර්තමේන්තුවෙන් තහවුරු කරගන්න.",
    "ta": "நடைமுறைகளும் கட்டணங்களும் மாறக்கூடும் என்பதால், சமீபத்திய விவரங்களை சம்பந்தப்பட்ட திணைக்களத்துடன் உறுதிப்படுத்தவும்.",
    "singlish": "Krama padipati saha gasthu wenas wenna puluwan nisa, aluthma thorathuru adala depen thahawuru karaganna.",
    "tanglish": "Nataimuraikalum kattanangalum maaralaam, athanaal samீபathiya vivarangalai sambandhappatta thinaikkalaththudan uruthippaduthavum.",
}


# Shown when the only retrieved context is structured data (TOON) — the readable
# details are rendered in the checklist/journey/office blocks, so the text just
# points there instead of dumping raw markup.
_FALLBACK_SEE_BELOW = {
    "en": "Here's the official guidance for your request — see the checklist, steps and offices shown below.",
    "si": "ඔබගේ ඉල්ලීම සඳහා නිල තොරතුරු පහත ලැයිස්තුවේ සහ පියවරවල දැක්වේ.",
    "ta": "உங்கள் கோரிக்கைக்கான அதிகாரப்பூர்வ விவரங்கள் கீழே உள்ள பட்டியலிலும் படிகளிலும் உள்ளன.",
    "singlish": "Obe illeema sandaha nila thorathuru pahala listeke saha piyawarawala thiyenawa.",
    "tanglish": "Ungal koorikkaikkana official vivarangal keezhe ulla pattiyalilum padikalilum ullana.",
}

# Internal markup that must never reach the citizen: TOON tags (<service_data>),
# array headers (documents[4]:) and key=value scalars (service=nic).
_MARKUP_TAG = re.compile(r"^<[^>]+>$")
_TOON_ARRAY = re.compile(r"^[A-Za-z_]+\[\d+\]:")
_TOON_SCALAR = re.compile(r"^[A-Za-z_]+=")


def _clean_context_snippet(context: str) -> str:
    """Strip inter-agent markup so only readable prose survives for the fallback."""
    out: list[str] = []
    for ln in context.splitlines():
        s = ln.strip()
        if not s or _MARKUP_TAG.match(s) or _TOON_ARRAY.match(s) or _TOON_SCALAR.match(s):
            continue
        out.append(s)
    return " ".join(out).strip()[:600]


async def _fallback_stream(state: GraphState, has_context: bool) -> AsyncIterator[str]:
    lang = state.language if state.language in _FALLBACK_NO_INFO else "en"
    verify = _FALLBACK_VERIFY.get(lang, _FALLBACK_VERIFY["en"])
    if has_context:
        snippet = _clean_context_snippet(state.context)
        intro = snippet or _FALLBACK_SEE_BELOW.get(lang, _FALLBACK_SEE_BELOW["en"])
        msg = f"{intro}\n\n{verify}"
    else:
        msg = _FALLBACK_NO_INFO.get(lang, _FALLBACK_NO_INFO["en"])
    for word in msg.split(" "):
        yield word + " "
