"""Follow-up questions — one targeted question when it changes the answer.

Deliberately a deterministic registry rather than free LLM generation. A model
asked to "think of a good follow-up" invents questions the product cannot act
on, adds a round trip to every turn, and drifts across languages. Each entry
here fills a specific slot, and filling that slot demonstrably changes the
checklist, fee, office, or timing the citizen is shown.

Two rules protect the experience:

1. **At most one question per turn.** A chat that interrogates is worse than one
   that answers.
2. **Never blocking.** The answer is always complete on its own; the follow-up
   only offers to make the next one sharper.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from src.agents.slots import SLOTS
from src.agents.state import GraphState

# Services where "first time / renewal / lost" genuinely changes the process —
# a lost document usually means a police entry before anything else.
_CASE_TYPE_SERVICES = {
    "passport", "nic", "driving_licence", "vehicle_registration",
    "birth_certificate", "marriage_certificate", "name_change",
}

# Services with a meaningfully faster (and pricier) express route.
_URGENCY_SERVICES = {"passport", "nic", "police_clearance", "birth_certificate"}

# Services where someone commonly applies on another person's behalf.
_RELATION_SERVICES = {"birth_certificate", "death_certificate", "pensions",
                      "welfare", "senior_citizen", "nic"}

# Services with a real online path worth asking about.
_DIGITAL_SERVICES = {"vehicle_registration", "business_registration", "ird_tax",
                     "passport", "exams", "visa"}


@dataclass(frozen=True)
class QuickReply:
    value: str
    label: dict[str, str]

    def to_dict(self, language: str) -> dict:
        return {"value": self.value,
                "label": self.label.get(language) or self.label["en"]}


@dataclass(frozen=True)
class FollowUp:
    id: str
    slot: str
    priority: int          # lower wins
    question: dict[str, str]
    options: tuple[QuickReply, ...]
    applies: Callable[[GraphState], bool] = field(default=lambda _s: True)

    def to_dict(self, language: str) -> dict:
        return {
            "id": self.id,
            "slot": self.slot,
            "question": self.question.get(language) or self.question["en"],
            "options": [o.to_dict(language) for o in self.options],
        }


def _service_of(state: GraphState) -> str | None:
    return state.meta.get("service") or (
        state.routes[0].service if state.routes else None
    )


def _q(en: str, si: str, ta: str) -> dict[str, str]:
    # Romanized variants mirror the answer language so the chip text does not
    # jump to native script when the citizen is typing Singlish/Tanglish.
    return {"en": en, "si": si, "ta": ta, "singlish": en, "tanglish": en}


REGISTRY: tuple[FollowUp, ...] = (
    FollowUp(
        id="case_type",
        slot="case_type",
        priority=10,
        question=_q(
            "Quick check — is this your first one, a renewal, or a lost/damaged document?",
            "කෙටි ප්‍රශ්නයක් — මෙය ඔබේ පළමු එකද, අලුත් කිරීමක්ද, නැතහොත් නැති වූ/හානි වූ එකක්ද?",
            "ஒரு சிறு கேள்வி — இது உங்கள் முதல் முறையா, புதுப்பித்தலா, அல்லது தொலைந்த/சேதமான ஆவணமா?",
        ),
        options=(
            QuickReply("first_time", _q("First time", "පළමු වතාවට", "முதல் முறை")),
            QuickReply("renewal", _q("Renewal", "අලුත් කිරීම", "புதுப்பித்தல்")),
            QuickReply("lost", _q("Lost", "නැති වුණා", "தொலைந்தது")),
            QuickReply("damaged", _q("Damaged", "හානි වුණා", "சேதமடைந்தது")),
        ),
        applies=lambda s: _service_of(s) in _CASE_TYPE_SERVICES,
    ),
    FollowUp(
        id="district",
        slot="district",
        priority=20,
        question=_q(
            "Which district are you in? I can point you to the nearest office.",
            "ඔබ සිටින්නේ කුමන දිස්ත්‍රික්කයේද? ළඟම කාර්යාලය කියන්නම්.",
            "நீங்கள் எந்த மாவட்டத்தில் இருக்கிறீர்கள்? அருகிலுள்ள அலுவலகத்தைச் சொல்கிறேன்.",
        ),
        options=(),  # free text; the UI offers a district picker
        applies=lambda s: _service_of(s) is not None and not s.meta.get("district"),
    ),
    FollowUp(
        id="urgency",
        slot="urgency",
        priority=30,
        question=_q(
            "Do you need this urgently? There is usually a faster (costlier) option.",
            "ඔබට මෙය හදිසියේ අවශ්‍යද? සාමාන්‍යයෙන් වේගවත් (වැඩි ගාස්තු) විකල්පයක් තිබේ.",
            "இது உங்களுக்கு அவசரமாகத் தேவையா? பொதுவாக விரைவான (அதிக கட்டண) வழி உள்ளது.",
        ),
        options=(
            QuickReply("urgent", _q("Yes, urgent", "ඔව්, හදිසියි", "ஆம், அவசரம்")),
            QuickReply("normal", _q("No, normal is fine", "නැහැ, සාමාන්‍ය හොඳයි",
                                    "இல்லை, சாதாரணமே போதும்")),
        ),
        applies=lambda s: _service_of(s) in _URGENCY_SERVICES,
    ),
    FollowUp(
        id="applicant_relation",
        slot="applicant_relation",
        priority=40,
        question=_q(
            "Is this for you, or are you applying on someone else's behalf?",
            "මෙය ඔබ සඳහාද, නැතහොත් වෙනත් අයෙකු වෙනුවෙන්ද?",
            "இது உங்களுக்கா, அல்லது வேறு ஒருவருக்காக விண்ணப்பிக்கிறீர்களா?",
        ),
        options=(
            QuickReply("self", _q("For me", "මට", "எனக்கு")),
            QuickReply("child", _q("For my child", "මගේ දරුවාට", "என் குழந்தைக்கு")),
            QuickReply("parent", _q("For a parent", "දෙමාපියෙකුට", "பெற்றோருக்கு")),
            QuickReply("other", _q("Someone else", "වෙනත් අයෙකුට", "வேறு ஒருவருக்கு")),
        ),
        applies=lambda s: _service_of(s) in _RELATION_SERVICES,
    ),
    FollowUp(
        id="digital_access",
        slot="digital_access",
        priority=50,
        question=_q(
            "Can you use online services (internet and a card)? It may save a trip.",
            "ඔබට ඔන්ලයින් සේවා (අන්තර්ජාලය සහ කාඩ්පතක්) භාවිත කළ හැකිද? ගමනක් ඉතිරි විය හැක.",
            "நீங்கள் ஆன்லைன் சேவைகளை (இணையம் மற்றும் அட்டை) பயன்படுத்த முடியுமா? ஒரு பயணத்தைத் தவிர்க்கலாம்.",
        ),
        options=(
            QuickReply("online_ok", _q("Yes", "ඔව්", "ஆம்")),
            QuickReply("in_person_only", _q("No, in person", "නැහැ, පෞද්ගලිකව",
                                            "இல்லை, நேரில்")),
        ),
        applies=lambda s: _service_of(s) in _DIGITAL_SERVICES,
    ),
    FollowUp(
        id="mobility",
        slot="mobility",
        priority=60,
        question=_q(
            "Can you travel to a main city office, or do you need a local one only?",
            "ඔබට ප්‍රධාන නගර කාර්යාලයකට යා හැකිද, නැතහොත් ප්‍රාදේශීය එකක් පමණක් අවශ්‍යද?",
            "நீங்கள் பிரதான நகர அலுவலகத்திற்குச் செல்ல முடியுமா, அல்லது உள்ளூர் அலுவலகம் மட்டும் தேவையா?",
        ),
        options=(
            QuickReply("can_travel", _q("I can travel", "මට යා හැක", "என்னால் பயணிக்க முடியும்")),
            QuickReply("local_only", _q("Local only", "ප්‍රාදේශීය පමණයි", "உள்ளூர் மட்டும்")),
        ),
        applies=lambda s: _service_of(s) is not None,
    ),
)

_BY_ID = {f.id: f for f in REGISTRY}


def get(follow_up_id: str) -> FollowUp | None:
    return _BY_ID.get(follow_up_id)


def _eligible(state: GraphState) -> bool:
    """Only ask during a real service answer."""
    if state.verdict != "proceed":
        return False
    if state.meta.get("injection"):
        return False
    return _service_of(state) is not None


async def select(state: GraphState) -> FollowUp | None:
    """The single highest-value question to ask this turn, if any.

    Returns ``None`` whenever the turn is not a service answer, every relevant
    slot is already filled, or the citizen has already been asked or declined.
    """
    if not _eligible(state):
        return None
    from src.agents.slots import asked_followups, get_slots, skipped_followups

    try:
        filled = await get_slots(state.user_id, state.session_id)
        asked = await asked_followups(state.session_id)
        skipped = await skipped_followups(state.session_id)
    except Exception:  # pragma: no cover - never break the answer for a question
        return None

    if state.meta.get("district"):
        filled.setdefault("district", state.meta["district"])

    for candidate in sorted(REGISTRY, key=lambda f: f.priority):
        if candidate.slot in filled:
            continue
        if candidate.id in asked or candidate.id in skipped:
            continue
        if candidate.slot not in SLOTS:
            continue
        if not candidate.applies(state):
            continue
        return candidate
    return None


def describe_slots(slots: dict[str, str]) -> str:
    """Compact, human-readable slot summary for the synthesis context."""
    if not slots:
        return ""
    return ", ".join(f"{k}={v}" for k, v in sorted(slots.items()))
