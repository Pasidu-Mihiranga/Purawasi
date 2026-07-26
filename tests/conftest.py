import os

# Hermetic tests: force the in-memory store and disable demo seeding BEFORE any
# `src` import caches `settings`. An empty env var overrides the developer `.env`,
# so the suite never connects to the real database. (Env vars take precedence over
# the .env file in pydantic-settings.)
os.environ["DATABASE_URL"] = ""
os.environ["LOCAL_STORE_PATH"] = ""  # pure in-memory store — never touch the dev file
os.environ["DEMO_MODE"] = "false"
os.environ["APP_ENV"] = "test"
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production-use-only")
os.environ.setdefault("PII_SALT", "test-salt")

# Run tests against the deterministic heuristic/stub paths — never live external
# services. This keeps the suite reproducible (CI has no keys), fast, and free of
# API-quota usage and network flakiness.
for _key in (
    "GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "QDRANT_URL",
    "QDRANT_API_KEY", "TAVILY_API_KEY", "DEEPGRAM_API_KEY", "LIVEKIT_URL",
    "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "SUPABASE_URL", "SUPABASE_SERVICE_KEY",
):
    os.environ[_key] = ""

import json  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src.api.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def admin_auth_headers():
    """A valid admin Bearer token for admin-gated endpoints."""
    from src.infrastructure.security.admin_auth import create_token

    return {"Authorization": f"Bearer {create_token('admin')}"}


def new_guest(client):
    """Bootstrap a guest and return (user_id, auth headers).

    Identity is proven with the signed token — a bare user_id in the body or an
    X-User-Id header names nobody, which is what keeps anonymous chats private.
    """
    data = client.post("/citizens/guest").json()
    return data["user_id"], {"Authorization": f"Bearer {data['token']}"}


def stream_chat(client, message, user_id=None, session_id=None, language="auto", headers=None):
    """Helper: run a chat turn and collect the streamed events."""
    body = {"message": message, "language": language}
    if user_id:
        body["user_id"] = user_id
    if session_id:
        body["session_id"] = session_id
    events = []
    answer = ""
    with client.stream("POST", "/chat", json=body, headers=headers) as r:
        for line in r.iter_lines():
            if line.startswith("data:"):
                d = json.loads(line[5:])
                events.append(d)
                if d.get("type") == "token":
                    answer += d["content"]
    return events, answer
