import json

import pytest
from fastapi.testclient import TestClient

from src.api.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def stream_chat(client, message, user_id=None, session_id=None, language="auto"):
    """Helper: run a chat turn and collect the streamed events."""
    body = {"message": message, "language": language}
    if user_id:
        body["user_id"] = user_id
    if session_id:
        body["session_id"] = session_id
    events = []
    answer = ""
    with client.stream("POST", "/chat", json=body) as r:
        for line in r.iter_lines():
            if line.startswith("data:"):
                d = json.loads(line[5:])
                events.append(d)
                if d.get("type") == "token":
                    answer += d["content"]
    return events, answer
