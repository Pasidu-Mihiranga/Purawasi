"""Validate `.env` and probe live services (never prints secret values)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        if key:
            os.environ[key] = val


def _check(name: str, ok: bool, detail: str = "", required: bool = True) -> tuple[bool, str]:
    if not required and not ok:
        status = "SKIP"
    else:
        status = "OK" if ok else "ISSUE"
    msg = f"  [{status}] {name}"
    if detail:
        msg += f" — {detail}"
    return (ok or not required), msg


def _probe_gemini(api_key: str) -> tuple[bool, str]:
    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        m = genai.GenerativeModel("gemini-2.5-flash")
        r = m.generate_content("Reply with exactly: ok")
        text = (r.text or "").strip().lower()
        return bool(text), "chat reachable" if text else "empty response"
    except Exception as exc:
        return False, str(exc)[:120]


def _probe_postgres(url: str) -> tuple[bool, str]:
    try:
        import psycopg

        with psycopg.connect(url, connect_timeout=8) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
        return True, "connected"
    except Exception as exc:
        return False, str(exc)[:120]


def _probe_qdrant(url: str, api_key: str) -> tuple[bool, str]:
    try:
        from qdrant_client import QdrantClient

        client = QdrantClient(url=url, api_key=api_key, timeout=10)
        n = len(client.get_collections().collections)
        return True, f"{n} collections"
    except Exception as exc:
        return False, str(exc)[:120]


def _probe_smtp(host: str, port: int, user: str, password: str) -> tuple[bool, str]:
    try:
        import smtplib

        with smtplib.SMTP(host, port, timeout=10) as server:
            server.starttls()
            server.login(user, password)
        return True, "login ok"
    except Exception as exc:
        return False, str(exc)[:120]


def _probe_embedder(model: str) -> tuple[bool, str]:
    try:
        from src.infrastructure.llm.embeddings import LocalEmbedder

        e = LocalEmbedder(model)
        vec = e.embed_query("test")
        return len(vec) > 0 and not e.is_stub, f"dim={e.dim}"
    except Exception as exc:
        return False, str(exc)[:120]


def main(env_file: str, live: bool) -> int:
    env_path = ROOT / env_file
    if not env_path.exists():
        print(f"No {env_file} found. Copy .env.example → .env and fill in keys.")
        return 1

    _load_env(env_path)
    from src.infrastructure.config import get_settings

    get_settings.cache_clear()
    s = get_settings()

    lines: list[str] = []
    blockers = 0

    def add(ok: bool, name: str, detail: str = "", required: bool = True):
        nonlocal blockers
        passed, msg = _check(name, ok, detail, required)
        lines.append(msg)
        if required and not ok:
            blockers += 1

    add(bool(s.gemini_api_key), "GEMINI_API_KEY", required=True)
    add(bool(s.groq_api_key), "GROQ_API_KEY", "optional — router uses Gemini-only if empty", required=False)
    add(bool(s.qdrant_url and s.qdrant_api_key), "QDRANT", "optional — in-memory fallback", required=False)
    add(bool(s.database_url), "DATABASE_URL")
    db = s.database_url or ""
    add(db.startswith("postgresql://") or db.startswith("postgres://"), "DATABASE_URL format")
    add(bool(s.smtp_host and s.smtp_user and s.smtp_password), "SMTP config")
    add(s.memory_embed_model.endswith("MiniLM-L6-v2") or "MiniLM" in s.memory_embed_model,
        "MEMORY_EMBED_MODEL", s.memory_embed_model)
    add(bool(s.livekit_url), "LIVEKIT", "optional for browser voice path", required=False)

    if live:
        lines.append("\n  --- live probes ---")
        if s.gemini_api_key:
            ok, detail = _probe_gemini(s.gemini_api_key)
            add(ok, "Gemini chat", detail)
        if s.database_url:
            ok, detail = _probe_postgres(s.database_url)
            add(ok, "Postgres", detail)
        if s.qdrant_url and s.qdrant_api_key:
            ok, detail = _probe_qdrant(s.qdrant_url, s.qdrant_api_key)
            add(ok, "Qdrant", detail, required=False)
        if s.smtp_host and s.smtp_user and s.smtp_password:
            ok, detail = _probe_smtp(s.smtp_host, s.smtp_port, s.smtp_user, s.smtp_password)
            add(ok, "SMTP login", detail, required=False)
        ok, detail = _probe_embedder(s.memory_embed_model)
        add(ok, "MiniLM embedder", detail)

    print(f"Validating {env_file}{' (live)' if live else ''}\n")
    print("\n".join(lines))
    print()
    if blockers:
        print(f"{blockers} blocker(s) — fix before running the full stack.")
        return 1
    print("Ready to proceed.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--live", action="store_true")
    sys.exit(main(parser.parse_args().env_file, parser.parse_args().live))
