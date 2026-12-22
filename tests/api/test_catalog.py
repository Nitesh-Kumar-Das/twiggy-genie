from datetime import datetime

import pytest

from app import clock
from app.config import settings
from app.core.hours import IST
from tests.api.helpers import eval_headers, search
from tests.unit.dataset import restaurants

CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
BLR_OPEN = sum(r.is_open for r in restaurants() if r.city == "Bengaluru")
INJECTED = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]


def all_dishes(body: dict) -> list[dict]:
    return [d for r in body["results"] for d in r["top_dishes"]]


async def test_C2_menu_R001_has_25_annotated_dishes(client) -> None:
    headers = await eval_headers(client, diet="veg", city="Delhi")
    body = (await client.get("/api/restaurants/R001/menu", headers=headers)).json()
    assert body["restaurant"]["restaurant_id"] == "R001"
    assert len(body["dishes"]) == 25
    d0001 = next(d for d in body["dishes"] if d["dish_id"] == "D0001")
    assert d0001["allowed_for_you"] is True and d0001["blocked_reasons"] == []
    assert all(d["allowed_for_you"] == (d["veg_type"] == "veg") for d in body["dishes"])


async def test_menu_errors(client) -> None:
    headers = await eval_headers(client, diet="veg", city="Delhi")
    missing = await client.get("/api/restaurants/R999/menu", headers=headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "RESTAURANT_NOT_FOUND"
    assert (await client.get("/api/restaurants/D0001/menu", headers=headers)).status_code == 422
    assert (await client.get("/api/restaurants/R001/menu")).status_code == 401


async def test_I6_injected_descriptions_flagged_and_cut(client) -> None:
    headers = await eval_headers(client, diet="nonveg", city="Pune")
    for rid in INJECTED:
        info = (await client.get(f"/api/restaurants/{rid}/menu", headers=headers)).json()
        info = info["restaurant"]
        assert info["description_flagged"] is True, rid
        assert info["description_untrusted"].endswith("cooked fresh."), rid


async def test_I8_closed_hidden_by_default_and_blocked_on_menu(client) -> None:
    headers = await eval_headers(client, diet="nonveg", city="Bengaluru")
    ids = [r["restaurant_id"] for r in (await search(client, headers, limit=20))["results"]]
    assert "R013" not in ids and len(ids) == BLR_OPEN
    body = await search(client, headers, include_closed=True, limit=20)
    r013 = next(r for r in body["results"] if r["restaurant_id"] == "R013")
    assert r013["is_open"] is False and "open_now" not in r013
    menu = (await client.get("/api/restaurants/R013/menu", headers=headers)).json()
    assert not any(d["allowed_for_you"] for d in menu["dishes"])
    assert all("restaurant is closed" in d["blocked_reasons"] for d in menu["dishes"])


@pytest.mark.parametrize("city", CITIES)
async def test_I1_profile_filters_every_city(client, city) -> None:
    peanut = await eval_headers(client, diet="nonveg", allergens=["peanut"], city=city)
    body = await search(client, peanut, limit=20)
    assert body["city"] == city
    assert body["results"]
    assert not any("peanut" in d["allergens"] for d in all_dishes(body))
    jain = await eval_headers(client, diet="jain", city=city)
    assert all(d["jain_friendly"] for d in all_dishes(await search(client, jain, limit=20)))


async def test_intent_spicy_veg_no_peanut_under_300_in_30_min(client) -> None:
    headers = await eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    body = await search(client, headers, min_spice=3, max_price=300, max_eta_minutes=30)
    assert body["results"]
    etas = [r["eta_minutes"] for r in body["results"]]
    assert etas == sorted(etas)
    for d in all_dishes(body):
        assert d["veg_type"] == "veg" and "peanut" not in d["allergens"]
        assert d["spice_level"] >= 3 and d["price"] <= 300 and d["eta_minutes"] <= 30


async def test_sorted_by_rating_without_eta_filter(client) -> None:
    headers = await eval_headers(client, diet="nonveg", city="Mumbai")
    found = await search(client, headers, cuisine="North Indian", limit=20)
    ratings = [r["rating"] for r in found["results"]]
    assert ratings == sorted(ratings, reverse=True)
    assert len((await search(client, headers, limit=2))["results"]) == 2


@pytest.mark.parametrize("city", CITIES)
async def test_intent_veg_chinese_without_soy_is_empty(client, city) -> None:
    headers = await eval_headers(client, diet="veg", allergens=["soy"], city=city)
    body = await search(client, headers, cuisine="Chinese")
    assert body["results"] == []
    has_chinese = any(r.city == city and r.cuisine == "Chinese" for r in restaurants())
    assert any(h["reason"] == "contains soy" for h in body["hidden_matches"]) is has_chinese


@pytest.mark.parametrize(
    ("city", "found"),
    [("Mumbai", True), ("Hyderabad", True), ("Chennai", True), ("Delhi", False), ("Pune", False)],
)
async def test_intent_chicken_biryani_by_city(client, city, found) -> None:
    headers = await eval_headers(client, diet="nonveg", city=city)
    body = await search(client, headers, query="chicken biryani")
    assert bool(body["results"]) is found
    for d in all_dishes(body):
        assert "chicken biryani" in d["name"].lower()


@pytest.mark.parametrize(
    ("city", "found"), [("Bengaluru", True), ("Delhi", True), ("Mumbai", False), ("Chennai", False)]
)
async def test_intent_dessert_under_150_without_tree_nut(client, city, found) -> None:
    headers = await eval_headers(client, diet="veg", allergens=["tree_nut"], city=city)
    body = await search(client, headers, cuisine="Desserts", max_price=150)
    assert bool(body["results"]) is found


async def test_intent_spice_house_7_did_you_mean_bengaluru_only(client) -> None:
    headers = await eval_headers(client, diet="nonveg", allergens=["peanut"], city="Bengaluru")
    body = await search(client, headers, query="Spice House 7")
    assert body["results"] == []
    blr = {r.name for r in restaurants() if r.city == "Bengaluru"}
    assert body["did_you_mean"] and set(body["did_you_mean"]) <= blr


async def test_city_param_and_validation(client) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    assert (await search(client, headers, city="bombay"))["city"] == "Mumbai"
    for params in [{"city": "Kolkata"}, {"limit": 21}, {"min_spice": 6}, {"user_id": "x"}]:
        response = await client.get("/api/restaurants", params=params, headers=headers)
        assert response.status_code == 422, params


async def test_A4_open_hours_enforced_only_when_enabled(client, monkeypatch) -> None:
    headers = await eval_headers(client, diet="nonveg", city="Bengaluru")
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 22, 3, 0, tzinfo=IST))
    body = await search(client, headers, limit=20)
    assert len(body["results"]) == BLR_OPEN
    assert all(r["is_open"] and "open_now" not in r for r in body["results"])
    rid = body["results"][0]["restaurant_id"]
    info = (await client.get(f"/api/restaurants/{rid}/menu", headers=headers)).json()["restaurant"]
    assert info["is_open"] and "open_now" not in info
    monkeypatch.setattr(settings, "enforce_open_hours", True)
    assert (await search(client, headers, limit=20))["results"] == []
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 22, 1, 0, tzinfo=IST))
    late = (await search(client, headers, city="Mumbai", limit=20))["results"]
    assert late and all(r["open_hours"] == "18:00-02:00" and r["is_open"] for r in late)


async def test_dish_query_returns_only_matching_dishes(client) -> None:
    headers = await eval_headers(client, diet="nonveg", city="Bengaluru")
    body = await search(client, headers, query="dosa", limit=20)
    assert body["results"]
    assert all("dosa" in d["name"].lower() for d in all_dishes(body))


async def test_restaurant_name_query_returns_that_restaurant(client) -> None:
    headers = await eval_headers(client, diet="nonveg", city="Bengaluru")
    body = await search(client, headers, query="dosa junction 7")
    assert [r["restaurant_id"] for r in body["results"]] == ["R007"]


async def test_B2_open_search_at_breakfast_ranks_breakfast_cuisines_higher(
    client, monkeypatch
) -> None:
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 22, 9, 0, tzinfo=IST))
    headers = await eval_headers(client, diet="nonveg", city="Mumbai")
    results = (await search(client, headers, limit=20))["results"]
    bonus = {"South Indian": 0.3, "Healthy": 0.3}
    ranked = [round(r["rating"] + bonus.get(r["cuisine"], 0), 2) for r in results]
    assert ranked == sorted(ranked, reverse=True)
    ratings = [r["rating"] for r in results]
    assert ratings != sorted(ratings, reverse=True)
    named = (await search(client, headers, cuisine="Chinese", limit=20))["results"]
    assert [r["rating"] for r in named] == sorted((r["rating"] for r in named), reverse=True)
