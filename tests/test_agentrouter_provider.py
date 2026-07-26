"""AgentRouter configuration contracts; no provider calls are made in tests."""


def test_agentrouter_is_optional_and_secret_free(monkeypatch):
    from src.infrastructure.config import settings

    monkeypatch.setattr(settings, "agentrouter_api_key", None)
    assert settings.has_agentrouter() is False

    monkeypatch.setattr(settings, "agentrouter_api_key", "test-only-not-a-real-key")
    assert settings.has_agentrouter() is True


def test_agentrouter_client_uses_configured_openai_compatible_endpoint(monkeypatch):
    import langchain_openai

    from src.infrastructure.llm import provider

    seen = {}

    class FakeChatOpenAI:
        def __init__(self, **kwargs):
            seen.update(kwargs)

    monkeypatch.setattr(langchain_openai, "ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(provider.settings, "agentrouter_api_key", "test-only-not-a-real-key")
    monkeypatch.setattr(provider.settings, "agentrouter_base_url", "https://co.agentrouter.org/v1")

    provider._agentrouter_llm("gpt-5.5", 0.2, streaming=True)

    assert seen["model"] == "gpt-5.5"
    assert seen["base_url"] == "https://co.agentrouter.org/v1"
    assert seen["streaming"] is True
