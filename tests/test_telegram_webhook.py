"""Contract tests for the Telegram Bot API prototype slice."""

from __future__ import annotations

import json

from src.channels.telegram import TelegramClient, chunk_text, normalize_update
from src.infrastructure.config import settings


def _payload() -> dict:
    return {
        "update_id": 9001,
        "message": {
            "message_id": 17,
            "date": 1720000000,
            "from": {"id": 12345, "first_name": "Citizen"},
            "chat": {"id": 12345, "type": "private"},
            "text": "  passport help  ",
        },
    }


def test_telegram_payload_normalizes_inbound_text():
    event = normalize_update(_payload())

    assert event is not None
    assert event.event_id == "9001"
    assert event.chat_id == "12345"
    assert event.sender_id == "12345"
    assert event.message_type == "text"
    assert event.text == "passport help"


def test_telegram_chunking_respects_provider_limit():
    chunks = chunk_text("a" * 8193, limit=4096)

    assert [len(chunk) for chunk in chunks] == [4096, 4096, 1]
    assert "".join(chunks) == "a" * 8193


def test_telegram_webhook_secret_and_dedup(client, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "test-bot-token")
    monkeypatch.setattr(settings, "telegram_webhook_secret", "test-webhook-secret")

    spawned: list[str] = []

    def fake_spawn(coro, *, name=None):
        spawned.append(name or "")
        coro.close()
        return None

    async def claim_once(_):
        return True

    monkeypatch.setattr("src.api.routers.channel_webhooks.claim_telegram_event", claim_once)
    monkeypatch.setattr("src.api.routers.channel_webhooks.spawn", fake_spawn)
    response = client.post(
        "/webhooks/telegram",
        content=json.dumps(_payload()).encode("utf-8"),
        headers={"X-Telegram-Bot-Api-Secret-Token": "test-webhook-secret"},
    )

    assert response.status_code == 200
    assert response.json() == {"ok": True, "received": 1, "accepted": 1}
    assert spawned == ["telegram-event"]

    forged = client.post(
        "/webhooks/telegram",
        content=json.dumps(_payload()).encode("utf-8"),
        headers={"X-Telegram-Bot-Api-Secret-Token": "forged"},
    )
    assert forged.status_code == 401


async def test_telegram_client_builds_bot_api_request(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "test-bot-token")

    class FakeResponse:
        is_error = False
        status_code = 200

        def json(self):
            return {"ok": True, "result": {"message_id": 99}}

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def post(self, url, *, json):
            FakeAsyncClient.last_request = (url, json)
            return FakeResponse()

    monkeypatch.setattr("src.channels.telegram.httpx.AsyncClient", FakeAsyncClient)
    result = await TelegramClient().send_text("12345", "hello")

    assert result["result"]["message_id"] == 99
    url, body = FakeAsyncClient.last_request
    assert url == "https://api.telegram.org/bottest-bot-token/sendMessage"
    assert body == {"chat_id": "12345", "text": "hello"}
