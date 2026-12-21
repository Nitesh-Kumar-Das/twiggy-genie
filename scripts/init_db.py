from pathlib import Path

import psycopg

from app.config import settings

SCHEMA = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def apply_schema(url: str) -> None:
    with psycopg.connect(url, prepare_threshold=None) as conn:
        conn.execute(SCHEMA.read_text(encoding="utf-8"))


if __name__ == "__main__":
    apply_schema(settings.database_url)
    print("schema applied")
