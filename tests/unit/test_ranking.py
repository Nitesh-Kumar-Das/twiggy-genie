from app.core.ranking import (
    Match,
    did_you_mean,
    has_all_words,
    hidden_matches,
    matches_request,
    profile_reasons,
    sort_matches,
    top_dishes,
)
from app.models import SearchQuery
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


def test_query_matches_dish_name_or_restaurant_by_word_prefix() -> None:
    roll = dishes()["D2302"]
    biryani_express = next(r for r in restaurants() if r.id == roll.restaurant_id)
    assert not matches_request(SearchQuery(query="biryani"), biryani_express, roll, 30, True)
    assert matches_request(SearchQuery(query="kathi ROLL"), biryani_express, roll, 30, True)
    assert matches_request(SearchQuery(query="biryani express"), biryani_express, roll, 30, False)
    assert matches_request(SearchQuery(query="street"), biryani_express, roll, 30, False)


def test_has_all_words_uses_word_prefixes() -> None:
    assert has_all_words("chick biryani", "Hyderabadi Chicken Biryani (Combo)")
    assert has_all_words("combo", "Hyderabadi Chicken Biryani (Combo)")
    assert not has_all_words("7", "Dosa Junction 97")
    assert has_all_words("junction 7", "Dosa Junction 7")
    assert not has_all_words("ken", "Chicken")


def test_request_filters_are_inclusive_limits() -> None:
    d = dishes()["D0001"]
    r = restaurants()[0]
    assert matches_request(SearchQuery(max_price=d.price, max_eta_minutes=20), r, d, 20, True)
    assert not matches_request(SearchQuery(max_price=d.price - 1), r, d, 20, True)
    assert not matches_request(SearchQuery(max_eta_minutes=19), r, d, 20, True)
    assert matches_request(
        SearchQuery(min_spice=d.spice_level, max_spice=d.spice_level), r, d, 20, True
    )
    assert not matches_request(SearchQuery(veg_only=True), r, dishes()["D0091"], 20, True)


def test_B2_meal_time_cuisines_get_a_small_rating_bonus() -> None:
    a, b, c = restaurants()[:3]
    dosa = a.model_copy(update={"cuisine": "South Indian", "rating": 4.3})
    noodles = b.model_copy(update={"cuisine": "Chinese", "rating": 4.5})
    best = c.model_copy(update={"cuisine": "Chinese", "rating": 4.7})
    ms = [Match(noodles, 30, []), Match(dosa, 30, []), Match(best, 30, [])]
    at_breakfast = sort_matches(ms, by_eta=False, meal="breakfast")
    assert [m.restaurant for m in at_breakfast] == [best, dosa, noodles]
    assert [m.restaurant for m in sort_matches(ms, by_eta=False)] == [best, noodles, dosa]
    assert [m.restaurant for m in sort_matches(ms, by_eta=False, meal="snacks")] == [
        best,
        noodles,
        dosa,
    ]
