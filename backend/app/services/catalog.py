import math
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.guardrails import find_allergen_conflicts, is_diet_compatible, sanitize_description
from app.models import Dish, Restaurant, User


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def estimate_travel_minutes(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    dist_km = haversine_km(lat1, lng1, lat2, lng2)
    return max(5, round(dist_km / 0.35))


async def search_restaurants(
    db: AsyncSession,
    user: User,
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    max_price_band: int | None = None,
    veg_only: bool = False,
    max_eta_minutes: int | None = None,
    only_open: bool = True,
    query: str | None = None,
    limit: int = 15,
) -> list[dict]:
    target_city = (city or user.city).strip().lower()
    stmt = select(Restaurant).options(selectinload(Restaurant.dishes))
    result = await db.execute(stmt)
    restaurants = result.scalars().all()

    matches: list[dict] = []
    for r in restaurants:
        if r.city.strip().lower() != target_city:
            continue
        if only_open and not r.is_open:
            continue
        if cuisine and cuisine.strip().lower() not in r.cuisine.strip().lower():
            continue
        if min_rating is not None and r.rating < min_rating:
            continue
        if max_price_band is not None and r.price_band > max_price_band:
            continue
        if query:
            q = query.strip().lower()
            dish_hit = any(q in d.name.lower() for d in r.dishes)
            if q not in r.name.lower() and q not in r.cuisine.lower() and not dish_hit:
                continue

        safe_dishes = [
            d
            for d in r.dishes
            if is_diet_compatible(user.diet, d)
            and not find_allergen_conflicts(user.allergens, d.allergens)
            and (not veg_only or d.veg_type == "veg")
        ]
        if veg_only and not safe_dishes:
            continue

        travel_mins = estimate_travel_minutes(user.lat, user.lng, r.lat, r.lng)
        min_prep = min((d.prep_minutes for d in (safe_dishes or r.dishes)), default=15)
        eta_minutes = min_prep + travel_mins

        if max_eta_minutes is not None and eta_minutes > max_eta_minutes:
            continue

        matches.append(
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "description": sanitize_description(r.description),
                "rating": r.rating,
                "open_hours": r.open_hours,
                "is_open": r.is_open,
                "price_band": r.price_band,
                "estimated_eta_minutes": eta_minutes,
                "safe_dish_count": len(safe_dishes),
            }
        )

    matches.sort(key=lambda x: (-x["rating"], x["estimated_eta_minutes"]))
    return matches[:limit]


async def get_menu(
    db: AsyncSession,
    user: User,
    restaurant_id: str,
    only_safe: bool = False,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
) -> dict | None:
    result = await db.execute(
        select(Restaurant).options(selectinload(Restaurant.dishes)).where(Restaurant.id == restaurant_id)
    )
    restaurant = result.scalar_one_or_none()
    if not restaurant:
        return None

    travel_mins = estimate_travel_minutes(user.lat, user.lng, restaurant.lat, restaurant.lng)
    dishes_out: list[dict] = []

    for d in restaurant.dishes:
        if max_price is not None and d.price > max_price:
            continue
        if min_spice is not None and d.spice_level < min_spice:
            continue
        if max_spice is not None and d.spice_level > max_spice:
            continue

        conflicts = find_allergen_conflicts(user.allergens, d.allergens)
        diet_ok = is_diet_compatible(user.diet, d)
        safe_for_user = diet_ok and not conflicts and restaurant.is_open

        if only_safe and not safe_for_user:
            continue

        dishes_out.append(
            {
                "id": d.id,
                "restaurant_id": d.restaurant_id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens,
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "estimated_eta_minutes": d.prep_minutes + travel_mins,
                "rating": d.rating,
                "safe_for_user": safe_for_user,
            }
        )

    dishes_out.sort(key=lambda x: (-x["rating"], x["price"]))
    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "description": sanitize_description(restaurant.description),
            "rating": restaurant.rating,
            "open_hours": restaurant.open_hours,
            "is_open": restaurant.is_open,
            "price_band": restaurant.price_band,
        },
        "dishes": dishes_out,
    }
