from app.core.ranking import (
    Match,
    did_you_mean,
    hidden_matches,
    profile_reasons,
    sort_matches,
    top_dishes,
)
from tests.unit.dataset import dishes, restaurants


def test_profile_reasons() -> None:
    chikki = dishes()["D0156"]
    assert profile_reasons("veg", ["peanut"], chikki) == ["contains peanut"]
    assert profile_reasons("veg", [], chikki) == []
    biryani = dishes()["D0091"]
    assert profile_reasons("veg", [], biryani) == ["not veg"]


def test_hidden_matches_counts_each_reason() -> None:
    r007 = [d for d in dishes().values() if d.restaurant_id == "R007"]
    got = {h["reason"]: h["count"] for h in hidden_matches("nonveg", ["peanut", "dairy"], r007)}
    assert got["contains peanut"] == sum("peanut" in d.allergens for d in r007) > 0
    assert got.get("contains dairy", 0) == sum("dairy" in d.allergens for d in r007)
    assert set(got) <= {"contains peanut", "contains dairy"}


def test_hidden_matches_sorted_by_count() -> None:
    sample = list(dishes().values())[:200]
    counts = [h["count"] for h in hidden_matches("jain", ["gluten", "soy"], sample)]
    assert counts == sorted(counts, reverse=True)


def test_sort_by_rating_then_eta_or_eta_then_rating() -> None:
    a, b, c = restaurants()[:3]
    a = a.model_copy(update={"rating": 4.5})
    b = b.model_copy(update={"rating": 4.5})
    c = c.model_copy(update={"rating": 3.9})
    ms = [Match(a, 40, []), Match(b, 30, []), Match(c, 20, [])]
    assert [m.restaurant for m in sort_matches(ms, by_eta=False)] == [b, a, c]
    assert [m.restaurant for m in sort_matches(ms, by_eta=True)] == [c, b, a]


def test_top_dishes_three_by_rating() -> None:
    r001 = [d for d in dishes().values() if d.restaurant_id == "R001"]
    top = top_dishes(r001)
    assert len(top) == 3
    assert [d.rating for d in top] == sorted((d.rating for d in r001), reverse=True)[:3]


def test_did_you_mean_spice_house_7_bengaluru_only() -> None:
    blr = [r.name for r in restaurants() if r.city == "Bengaluru"]
    got = did_you_mean("Spice House 7", blr)
    assert got
    assert len(got) <= 3
    assert set(got) <= set(blr)
    assert "Spice House 64" not in got


def test_did_you_mean_ignores_case() -> None:
    assert (
        did_you_mean("dosa junction 7", ["Dosa Junction 7", "Grill Co 43"])[0] == "Dosa Junction 7"
    )
