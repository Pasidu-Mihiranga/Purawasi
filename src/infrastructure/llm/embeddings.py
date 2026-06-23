"""Embedding providers (plan §6, adapted):

- KB embeddings   → Gemini ``text-embedding-004`` by default, or a local
  ``sentence-transformers`` model when ``KB_EMBED_MODEL`` is set.
- Memory embeddings → ``sentence-transformers/all-MiniLM-L6-v2`` by default.

Both degrade to a deterministic hash stub when models/APIs are unavailable.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)


def _hash_embed(text: str, dim: int) -> list[float]:
    h = hashlib.sha256(text.encode("utf-8")).digest()
    vals: list[float] = []
    i = 0
    while len(vals) < dim:
        chunk = hashlib.sha256(h + i.to_bytes(2, "big")).digest()
        for b in chunk:
            vals.append((b / 255.0) * 2 - 1)
            if len(vals) >= dim:
                break
        i += 1
    return vals


class LocalEmbedder:
    """sentence-transformers backend (MiniLM, e5, etc.)."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self.dim = 384
        self._model = None
        self._is_e5 = "e5" in model_name.lower()

    def _load(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_name)
                self.dim = self._model.get_sentence_embedding_dimension()
            except Exception as exc:  # pragma: no cover
                log.warning(f"Local embedder unavailable ({self.model_name}): {exc}")
                self._model = False
        return self._model

    def _prepare(self, texts: list[str], query: bool) -> list[str]:
        if not self._is_e5:
            return texts
        prefix = "query: " if query else "passage: "
        return [f"{prefix}{t}" for t in texts]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        if not model:
            return [_hash_embed(t, self.dim) for t in texts]
        prepared = self._prepare(texts, query=False)
        return model.encode(prepared, normalize_embeddings=True).tolist()

    def embed_query(self, text: str) -> list[float]:
        model = self._load()
        if not model:
            return _hash_embed(text, self.dim)
        prepared = self._prepare([text], query=True)
        return model.encode(prepared[0], normalize_embeddings=True).tolist()

    @property
    def is_stub(self) -> bool:
        return self._load() is False


class GeminiKBEmbedder:
    dim = 768

    def __init__(self) -> None:
        self._client = None
        if settings.has_gemini():
            try:
                import google.generativeai as genai

                genai.configure(api_key=settings.gemini_api_key)
                self._client = genai
            except Exception as exc:  # pragma: no cover
                log.warning(f"Gemini embedder unavailable: {exc}")

    def _embed(self, text: str, task: str) -> list[float]:
        if self._client is None:
            return _hash_embed(text, self.dim)
        try:
            res = self._client.embed_content(
                model=settings.gemini_embed_model,
                content=text,
                task_type=task,
            )
            return res["embedding"]
        except Exception as exc:  # pragma: no cover
            log.warning(f"Gemini embed failed: {exc}")
            return _hash_embed(text, self.dim)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t, "retrieval_document") for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text, "retrieval_query")

    @property
    def is_stub(self) -> bool:
        return self._client is None


class KBEmbedder:
    """Gemini KB embeddings, with optional local sentence-transformers override."""

    def __init__(self) -> None:
        self._local: LocalEmbedder | None = None
        self._gemini: GeminiKBEmbedder | None = None
        if settings.kb_embed_model:
            self._local = LocalEmbedder(settings.kb_embed_model)
            self.dim = self._local.dim
        else:
            self._gemini = GeminiKBEmbedder()
            self.dim = self._gemini.dim

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if self._local:
            return self._local.embed_documents(texts)
        assert self._gemini
        return self._gemini.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        if self._local:
            return self._local.embed_query(text)
        assert self._gemini
        return self._gemini.embed_query(text)

    @property
    def is_stub(self) -> bool:
        if self._local:
            return self._local.is_stub
        assert self._gemini
        return self._gemini.is_stub


@lru_cache
def get_kb_embedder() -> KBEmbedder:
    return KBEmbedder()


@lru_cache
def get_memory_embedder() -> LocalEmbedder:
    return LocalEmbedder(settings.memory_embed_model)
