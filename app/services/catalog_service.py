from collections import defaultdict
from datetime import datetime

from app import clock, db
from app.config import settings
from app.core.eta import haversine_km, travel_minutes
from app.core.hours import meal_slot, open_now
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
from app.core.sanitize import sanitize_description
from app.core.synonyms import read_query_words, relax_query
from app.errors import DomainError
from app.models import (
    AppliedProfile,
    Dish,
    DishSummary,
    MenuDish,
    MenuOut,
    Profile,
    Restaurant,
    RestaurantInfo,
    RestaurantResult,
    SearchOut,
    SearchQuery,
)
from app.repo import catalog
from app.services.profile_service import checked_city


def _is_open_now(r: Restaurant, now: datetime) -> bool:
    return r.is_open and open_now(r.open_hours, now)


def _closed(r: Restaurant, now: datetime) -> bool:
    return not r.is_open or (settings.enforce_open_hours and not _is_open_now(r, now))


def _travel(r: Restaurant, user: Profile) -> int:
    return travel_minutes((r.lat, r.lng), (user.lat, user.lng))


def _summary(d: Dish, travel: int) -> DishSummary:
    fields = d.model_dump(exclude={"id", "restaurant_id"})
    return DishSummary(dish_id=d.id, eta_minutes=d.prep_minutes + travel, **fields)


def _info(r: Restaurant, user: Profile, now: datetime, eta: int) -> RestaurantInfo:
    text, flagged = sanitize_description(r.description)
    return RestaurantInfo(
        restaurant_id=r.id,
        name=r.name,
        city=r.city,
        cuisine=r.cuisine,
        rating=r.rating,
        is_open=not _closed(r, now),
        open_hours=r.open_hours,
        distance_km=round(haversine_km((r.lat, r.lng), (user.lat, user.lng)), 1),
        eta_minutes=eta,
        description_untrusted=text,
        description_flagged=flagged,
    )


def _restaurant_passes(q: SearchQuery, r: Restaurant, now: datetime) -> bool:
    return (
        (q.include_closed or not _closed(r, now))
        and (q.cuisine is None or r.cuisine == q.cuisine)
        and (q.min_rating is None or r.rating >= q.min_rating)
    )


async def search(user: Profile, q: SearchQuery) -> SearchOut:
    q = read_query_words(q)
    found = await _search(user, q)
    if q.query and not (found.results or found.hidden_matches):
        relaxed = await _search(user, relax_query(q))
        if relaxed.results or relaxed.hidden_matches:
            return relaxed
    return found


async def _search(user: Profile, q: SearchQuery) -> SearchOut:
    city = checked_city(q.city) if q.city else user.city
    async with db.connection() as conn:
        restaurants, dishes = await catalog.city_catalog(conn, city)
    now = clock.now()
    by_restaurant: defaultdict[str, list[Dish]] = defaultdict(list)
    for d in dishes:
        by_restaurant[d.restaurant_id].append(d)
    dish_query = q.query is not None and any(has_all_words(q.query, d.name) for d in dishes)
    matches, wanted_all = [], []
    for r in (r for r in restaurants if _restaurant_passes(q, r, now)):
        travel = _travel(r, user)
        wanted = [
            d
            for d in by_restaurant[r.id]
            if matches_request(q, r, d, d.prep_minutes + travel, dish_query)
        ]
        allowed = [d for d in wanted if not profile_reasons(user.diet, user.allergens, d)]
        wanted_all += wanted
        if allowed:
            matches.append(Match(r, min(d.prep_minutes for d in allowed) + travel, allowed))
    meal = meal_slot(now) if q.query is None and q.cuisine is None else None
    ranked = sort_matches(matches, by_eta=q.max_eta_minutes is not None, meal=meal)[: q.limit]
    results = [
        RestaurantResult(
            **_info(m.restaurant, user, now, m.eta_minutes).model_dump(),
            top_dishes=[_summary(d, _travel(m.restaurant, user)) for d in top_dishes(m.dishes)],
        )
        for m in ranked
    ]
    return SearchOut(
        city=city,
        applied_profile=AppliedProfile(diet=user.diet, allergens=user.allergens),
        results=results,
        hidden_matches=hidden_matches(user.diet, user.allergens, wanted_all),
        did_you_mean=did_you_mean(q.query, [r.name for r in restaurants])
        if q.query and not results
        else [],
    )


async def menu(user: Profile, restaurant_id: str) -> MenuOut:
    async with db.connection() as conn:
        r, dishes = await catalog.menu(conn, restaurant_id)
    if r is None:
        raise DomainError("RESTAURANT_NOT_FOUND", f"No restaurant has id {restaurant_id}.")
    now = clock.now()
    travel = _travel(r, user)
    closed = ["restaurant is closed"] if _closed(r, now) else []
    menu_dishes = []
    for d in dishes:
        reasons = profile_reasons(user.diet, user.allergens, d) + closed
        menu_dishes.append(
            MenuDish(
                **_summary(d, travel).model_dump(),
                allowed_for_you=not reasons,
                blocked_reasons=reasons,
            )
        )
    eta = min(d.prep_minutes for d in dishes) + travel
    return MenuOut(restaurant=_info(r, user, now, eta), dishes=menu_dishes)
