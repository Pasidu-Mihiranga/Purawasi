"""Central application configuration loaded from environment / `.env`.

All secrets and tunables live here so the rest of the codebase imports a single
typed `settings` object rather than reading `os.environ` ad hoc.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- App ----
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"
    # Seed realistic demo telemetry at startup so admin dashboards + the
    # prediction chart render without live traffic. OFF by default so real
    # deployments never show fabricated metrics; opt in with DEMO_MODE=true.
    demo_mode: bool = False

    # ---- Gemini ----
    gemini_api_key: str | None = None
    gemini_chat_model: str = "gemini-2.5-flash"
    gemini_embed_model: str = "models/text-embedding-004"

    # ---- AgentRouter (optional OpenAI-compatible model gateway) ----
    # Keep Gemini as the default primary provider. Set LLM_PRIMARY_PROVIDER=agentrouter
    # for a deliberate demo/benchmark comparison; the gateway remains a failover when
    # only its key is available. Never place the key in Git or frontend code.
    agentrouter_api_key: str | None = None
    agentrouter_base_url: str = "https://co.agentrouter.org/v1"
    agentrouter_chat_model: str = "gpt-5.5"
    agentrouter_router_model: str = "gpt-5.5"
    llm_primary_provider: str = "gemini"

    # ---- Groq ----
    groq_api_key: str | None = None
    groq_router_model: str = "llama-3.3-70b-versatile"
    groq_guardrail_model: str = "llama-3.1-8b-instant"
    # Whisper on Groq: "turbo" is ~2-4x faster than large-v3 with near-identical
    # accuracy — the right default for low-latency voice STT (si/ta/en).
    groq_whisper_model: str = "whisper-large-v3-turbo"

    # Bound optional provider calls so a provider outage cannot freeze an SSE
    # conversation or the pitch demo. Deterministic/local fallbacks remain
    # available after this window.
    model_call_timeout_seconds: float = 8.0

    # ---- OpenRouter (failover) ----
    openrouter_api_key: str | None = None
    openrouter_router_model: str = "meta-llama/llama-3.3-70b-instruct"

    # ---- Omnichannel messaging ----
    # Provider adapters are optional; empty values keep local/web chat working.
    telegram_bot_token: str | None = None
    telegram_webhook_secret: str | None = None
    telegram_webhook_url: str | None = None
    whatsapp_access_token: str | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_business_account_id: str | None = None
    whatsapp_app_secret: str | None = None
    whatsapp_verify_token: str | None = None
    whatsapp_api_version: str | None = None

    # ---- Qdrant ----
    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_kb_collection: str = "government_kb"
    qdrant_memory_collection: str = "user_memory"
    qdrant_cag_collection: str = "cag_cache"

    # ---- Embeddings (sentence-transformers) ----
    memory_embed_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    kb_embed_model: str | None = None  # set to use local ST model for KB instead of Gemini

    # ---- Supabase / Postgres ----
    supabase_url: str | None = None
    supabase_service_key: str | None = None
    supabase_anon_key: str | None = None
    database_url: str | None = None

    # ---- Keycloak / OIDC ----
    # Optional during the migration window. Once production Keycloak is live,
    # set ALLOW_LEGACY_AUTH=false so custom HMAC tokens cannot be accepted.
    keycloak_url: str | None = None
    keycloak_realm: str = "purawasi"
    keycloak_client_id: str = "purawasi-api"
    keycloak_audience: str = "purawasi-api"
    keycloak_jwks_url_override: str | None = Field(
        default=None,
        validation_alias=AliasChoices("KEYCLOAK_JWKS_URL", "keycloak_jwks_url_override"),
    )
    allow_legacy_auth: bool = True

    # ---- Langfuse ----
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str = Field(
        default="https://cloud.langfuse.com",
        validation_alias=AliasChoices("langfuse_host", "langfuse_base_url"),
    )

    # ---- Tavily ----
    tavily_api_key: str | None = None

    # ---- Voice ----
    livekit_url: str | None = None
    livekit_api_key: str | None = None
    livekit_api_secret: str | None = None
    deepgram_api_key: str | None = None  # optional; English STT accelerator
    whisper_model: str = "small"  # base | small | medium (small+ for si/ta)

    # ---- MiroFish (optional, manually-selectable predictive agent) ----
    mirofish_base_url: str | None = None
    mirofish_simulations: str = "{}"  # JSON: name → simulation_id

    # ---- Redis ----
    redis_url: str = "redis://localhost:6379/0"

    # ---- Security ----
    jwt_secret: str = "change-me-to-a-long-random-string"
    encryption_key: str | None = None
    pii_salt: str = "change-me"

    # ---- Admin auth ----
    admin_username: str = "admin"
    admin_password_hash: str | None = None

    # ---- Notifications ----
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "Purawasi <no-reply@purawasi.lk>"

    # ---- Enrichment ----
    enrichment_confirm_threshold: int = Field(default=3)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    def has_gemini(self) -> bool:
        return bool(self.gemini_api_key)

    def has_agentrouter(self) -> bool:
        return bool(self.agentrouter_api_key and self.agentrouter_base_url)

    def has_groq(self) -> bool:
        return bool(self.groq_api_key)

    def has_qdrant(self) -> bool:
        return bool(self.qdrant_url)

    def has_supabase(self) -> bool:
        return bool(self.database_url or self.supabase_url)

    def has_livekit(self) -> bool:
        return bool(self.livekit_url and self.livekit_api_key and self.livekit_api_secret)

    @property
    def keycloak_issuer(self) -> str | None:
        if not self.keycloak_url:
            return None
        return f"{self.keycloak_url.rstrip('/')}/realms/{self.keycloak_realm}"

    @property
    def keycloak_jwks_url(self) -> str | None:
        if self.keycloak_jwks_url_override:
            return self.keycloak_jwks_url_override.rstrip("/")
        issuer = self.keycloak_issuer
        return f"{issuer}/protocol/openid-connect/certs" if issuer else None

    def has_keycloak(self) -> bool:
        return bool(self.keycloak_issuer and self.keycloak_client_id)

    def has_mirofish(self) -> bool:
        return bool(self.mirofish_base_url)

    # Placeholder/insecure default values that must never be used in production.
    _INSECURE_DEFAULTS = {
        "jwt_secret": {"", "change-me-to-a-long-random-string"},
        "pii_salt": {"", "change-me"},
    }

    def insecure_secrets(self) -> list[str]:
        """Names of security secrets still set to an empty/placeholder value."""
        bad = []
        for name, placeholders in self._INSECURE_DEFAULTS.items():
            if (getattr(self, name) or "") in placeholders:
                bad.append(name)
        if not self.admin_password_hash:
            bad.append("admin_password_hash")
        if not self.encryption_key:
            bad.append("encryption_key")
        return bad

    def enforce_production_security(self) -> None:
        """Fail fast in production if any security secret is unset/placeholder."""
        if not self.is_production:
            return
        bad = self.insecure_secrets()
        if bad:
            raise RuntimeError(
                "Refusing to start in production with insecure/empty secrets: "
                f"{', '.join(bad)}. Set strong values in the environment."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
