from datetime import UTC, datetime

import psycopg
import pytest

from scripts.init_db import apply_schema

TABLES = {
    "users",
    "api_tokens",
    "restaurants",
    "dishes",
    "carts",
    "cart_items",
    "confirmations",
    "orders",
    "conversations",
    "messages",
}
NOW = datetime(2026, 12, 21, tzinfo=UTC)
INSERT_USER = (
    "INSERT INTO users (email, name, city, address_text, diet, allergens, created_at) "
    "VALUES (%s, 'A', 'Pune', 'somewhere', %s, %s, %s)"
)


def test_schema_applies_twice_and_creates_every_table(database: str) -> None:
    apply_schema(database)
    with psycopg.connect(database) as conn:
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
    assert TABLES <= {name for (name,) in rows}


@pytest.mark.parametrize(
    ("diet", "allergens"),
    [("vegan", []), ("veg", ["nuts"])],
)
def test_users_reject_unknown_diet_and_allergens(
    database: str, diet: str, allergens: list[str]
) -> None:
    with psycopg.connect(database) as conn, pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(INSERT_USER, ("a@example.com", diet, allergens, NOW))


def test_email_is_case_insensitive_unique(database: str) -> None:
    with psycopg.connect(database) as conn:
        conn.execute(INSERT_USER, ("Asha@Example.com", "veg", [], NOW))
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute(INSERT_USER, ("asha@example.com", "veg", [], NOW))
