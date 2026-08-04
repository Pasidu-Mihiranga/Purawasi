"""Pydantic request/response models for the API surface (plan §14)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Language = Literal["si", "ta", "en", "auto"]


class ChatRequest(BaseModel):
    message: str
    # Accepted for backwards compatibility but never trusted: identity comes from
    # the Bearer token alone, so a body user_id cannot claim another user.
    user_id: str | None = None
    session_id: str | None = None
    language: Language = "auto"
    low_bandwidth: bool = False
    district: str | None = None


class ChatResponse(BaseModel):
    session_id: str
    user_id: str
    answer: str
    language: str
    stages: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    verdict: str = "proceed"


class SessionInfo(BaseModel):
    session_id: str
    user_id: str
    title: str
    kind: Literal["text", "voice"] = "text"
    created_at: float


class GuestSessionResponse(BaseModel):
    user_id: str
    session_id: str | None = None
    role: str = "guest"
    token: str = ""  # signed session token — send back as `Authorization: Bearer`


class ChecklistItem(BaseModel):
    label: str
    description: str = ""
    source: Literal["official", "community"] = "official"
    required: bool = True


class ChecklistResponse(BaseModel):
    service: str
    district: str | None = None
    items: list[ChecklistItem]


class EnrichmentReport(BaseModel):
    service: str
    district: str
    office: str | None = None
    type: Literal["document", "fee", "step", "office", "other"] = "other"
    description: str
    reporter_user_id: str | None = None


class DocumentUploadResponse(BaseModel):
    document_id: str
    extracted_fields: dict[str, Any]
    quality: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)


class VoiceTokenRequest(BaseModel):
    user_id: str | None = None
    room: str | None = None
    language: Language = "auto"
    session_id: str | None = None


class VoiceAskRequest(VoiceTokenRequest):
    text: str


class VoiceTokenResponse(BaseModel):
    token: str
    url: str
    room: str
    identity: str


class HealthResponse(BaseModel):
    status: str
    version: str
    services: dict[str, bool]
    tools: dict[str, bool]
