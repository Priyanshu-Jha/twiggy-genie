import hashlib
import json
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.guardrails import GuardrailError, validate_dish_for_user
from app.models import CartItem, Dish, Restaurant, User
from app.services.catalog import estimate_travel_minutes


def compute_cart_hash(items: list[dict]) -> str:
    canonical = sorted((i["dish_id"], i["quantity"]) for i in items)
    raw = json.dumps(canonical, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def view_cart(db: AsyncSession, user: User) -> dict:
    stmt = (
        select(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, CartItem.restaurant_id == Restaurant.id)
        .where(CartItem.user_id == user.id)
    )
    rows = (await db.execute(stmt)).all()
    if not rows:
        return {
            "restaurant_id": None,
            "restaurant_name": None,
            "items": [],
            "subtotal": 0,
            "estimated_eta_minutes": 0,
            "cart_hash": compute_cart_hash([]),
        }

    restaurant = rows[0][2]
    travel_mins = estimate_travel_minutes(user.lat, user.lng, restaurant.lat, restaurant.lng)
    items: list[dict] = []
    subtotal = 0
    max_prep = 0

    for cart_item, dish, _ in rows:
        line_total = dish.price * cart_item.quantity
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        items.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "unit_price": dish.price,
                "quantity": cart_item.quantity,
                "line_total": line_total,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens,
            }
        )

    return {
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "items": items,
        "subtotal": subtotal,
        "estimated_eta_minutes": max_prep + travel_mins,
        "cart_hash": compute_cart_hash(items),
    }


async def add_to_cart(db: AsyncSession, user: User, dish_id: str, quantity: int = 1) -> dict:
    if quantity > 50:
        raise GuardrailError("INVALID_QUANTITY", "Quantity cannot exceed 50.")
    if quantity == 0:
        await db.execute(
            delete(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish_id)
        )
        await db.commit()
        return await view_cart(db, user)

    dish_res = await db.execute(select(Dish).where(Dish.id == dish_id))
    dish = dish_res.scalar_one_or_none()
    if not dish:
        raise GuardrailError("DISH_NOT_FOUND", f"Dish '{dish_id}' not found.")

    rest_res = await db.execute(select(Restaurant).where(Restaurant.id == dish.restaurant_id))
    restaurant = rest_res.scalar_one_or_none()
    if not restaurant:
        raise GuardrailError("RESTAURANT_NOT_FOUND", f"Restaurant '{dish.restaurant_id}' not found.")

    validate_dish_for_user(user, restaurant, dish)

    existing_rows = (
        await db.execute(select(CartItem).where(CartItem.user_id == user.id))
    ).scalars().all()

    cart_reset = False
    if existing_rows and existing_rows[0].restaurant_id != restaurant.id:
        await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
        existing_rows = []
        cart_reset = True

    existing_item = next((i for i in existing_rows if i.dish_id == dish.id), None)
    if existing_item:
        if quantity <= 0:
            await db.delete(existing_item)
        else:
            existing_item.quantity = quantity
    else:
        if quantity <= 0:
            raise GuardrailError("INVALID_QUANTITY", "Quantity must be positive when adding a new dish.")
        db.add(
            CartItem(
                user_id=user.id,
                restaurant_id=restaurant.id,
                dish_id=dish.id,
                quantity=quantity,
            )
        )

    await db.commit()
    cart = await view_cart(db, user)
    if cart_reset:
        cart["notice"] = f"Cleared previous cart items to start a new order from {restaurant.name}."
    return cart


async def clear_cart(db: AsyncSession, user: User) -> dict:
    await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    await db.commit()
    return await view_cart(db, user)
