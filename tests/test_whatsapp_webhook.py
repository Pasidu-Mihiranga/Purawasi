"""Contract tests for the WhatsApp Cloud API prototype slice."""

from __future__ import annotations

import hashlib
import hmac
import json

from src.channels.whatsapp import WhatsAppClient, chunk_text, normalize_events
from src.infrastructure.config import settings


def _payload() -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "waba-1",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "metadata": {"phone_number_id": "phone-1"},
                            "messages": [
                                {
                                    "from": "94770000000",
                                    "id": "wamid.inbound-1",
                                    "timestamp": "1720000000",
                                    "type": "text",
                                    "text": {"body": "  passport help  "},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


def test_whatsapp_payload_normalizes_inbound_text():
    events = normalize_events(_payload())

    assert len(events) == 1
    assert events[0].kind == "message"
    assert events[0].event_id == "wamid.inbound-1"
    assert events[0].text == "passport help"
    assert events[0].phone_number_id == "phone-1"


def test_whatsapp_chunking_respects_provider_limit():
    chunks = chunk_text("a" * 8193, limit=4096)

    assert [len(chunk) for chunk in chunks] == [4096, 4096, 1]
    assert "".join(chunks) == "a" * 8193


def test_whatsapp_webhook_challenge_and_signature(client, monkeypatch):
    monkeypatch.setattr(settings, "whatsapp_app_secret", "test-app-secret")
    monkeypatch.setattr(settings, "whatsapp_verify_token", "test-verify-token")
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "phone-1")

    verify = client.get(
        "/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "test-verify-token",
            "hub.challenge": "challenge-123",
        },
    )
    assert verify.status_code == 200
    assert verify.text == "challenge-123"

    raw = json.dumps(_payload()).encode("utf-8")
    digest = hmac.new(b"test-app-secret", raw, hashlib.sha256).hexdigest()
    spawned: list[str] = []

    def fake_spawn(coro, *, name=None):
        spawned.append(name or "")
        coro.close()
        return None

    async def claim_once(_):
        return True

    monkeypatch.setattr("src.api.routers.channel_webhooks.claim_event", claim_once)
    monkeypatch.setattr("src.api.routers.channel_webhooks.spawn", fake_spawn)
    response = client.post(
        "/webhooks/whatsapp",
        content=raw,
        headers={"X-Hub-Signature-256": f"sha256={digest}"},
    )

    assert response.status_code == 200
    assert response.json() == {"ok": True, "received": 1, "accepted": 1}
    assert spawned == ["whatsapp-event"]


def test_whatsapp_webhook_rejects_forged_signature(client, monkeypatch):
    monkeypatch.setattr(settings, "whatsapp_app_secret", "test-app-secret")
    monkeypatch.setattr(settings, "whatsapp_verify_token", "test-verify-token")

    response = client.post(
        "/webhooks/whatsapp",
        content=json.dumps(_payload()).encode("utf-8"),
        headers={"X-Hub-Signature-256": "sha256=forged"},
    )

    assert response.status_code == 401


async def test_whatsapp_client_builds_cloud_api_request(monkeypatch):
    monkeypatch.setattr(settings, "whatsapp_access_token", "test-access-token")
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "phone-1")
    monkeypatch.setattr(settings, "whatsapp_api_version", "v99.0")

    class FakeResponse:
        is_error = False
        status_code = 200

        def json(self):
            return {"messages": [{"id": "wamid.outbound-1"}]}

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.request = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def post(self, url, *, headers, json):
            self.request = (url, headers, json)
            FakeAsyncClient.last_request = self.request
            return FakeResponse()

    monkeypatch.setattr("src.channels.whatsapp.httpx.AsyncClient", FakeAsyncClient)
    result = await WhatsAppClient().send_text("94770000000", "hello")

    assert result["messages"][0]["id"] == "wamid.outbound-1"
    url, headers, body = FakeAsyncClient.last_request
    assert url == "https://graph.facebook.com/v99.0/phone-1/messages"
    assert headers["Authorization"] == "Bearer test-access-token"
    assert body["messaging_product"] == "whatsapp"
    assert body["to"] == "94770000000"
    assert body["text"]["body"] == "hello"
