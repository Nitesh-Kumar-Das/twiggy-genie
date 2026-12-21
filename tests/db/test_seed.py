import psycopg

from scripts.seed import seed


def test_seed_is_idempotent_and_keeps_ids(database: str) -> None:
    assert seed(database) == (120, 3000)
    assert seed(database) == (120, 3000)
    with psycopg.connect(database) as conn:
        row = conn.execute("SELECT restaurant_id FROM dishes WHERE id = 'D0001'").fetchone()
    assert row == ("R001",)
