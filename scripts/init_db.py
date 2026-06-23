"""Apply sql/schema.sql to DATABASE_URL from settings."""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.config import get_settings


def main() -> None:
    s = get_settings()
    if not s.database_url:
        raise SystemExit("DATABASE_URL not set")
    sql = (Path(__file__).resolve().parents[1] / "sql" / "schema.sql").read_text()
    import psycopg

    with psycopg.connect(s.database_url) as conn:
        conn.execute(sql)
        conn.commit()
    print("Schema applied successfully.")


if __name__ == "__main__":
    main()
