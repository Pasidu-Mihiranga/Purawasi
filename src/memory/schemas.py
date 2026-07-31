"""4-tier memory schemas (plan §8.2): short-term, long-term facts, episodic,
procedural."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.infrastructure.db.store import new_id, now_ts


@dataclass
class Fact:
    user_id: str
    text: str
    kind: str = "fact"  # fact | preference | profile
    source: str = "conversation"
    session_id: str | None = None
    confidence: float = 0.6
    id: str = field(default_factory=new_id)
    created_at: float = field(default_factory=now_ts)


@dataclass
class Episode:
    user_id: str
    session_id: str
    summary: str
    id: str = field(default_factory=new_id)
    created_at: float = field(default_factory=now_ts)


@dataclass
class Procedure:
    user_id: str
    service: str
    step: str
    status: str = "in_progress"  # in_progress | done
    id: str = field(default_factory=new_id)
    created_at: float = field(default_factory=now_ts)
