from datetime import datetime, timedelta, timezone
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.guardrails import GuardrailError, HIGH_VALUE_THRESHOLD, validate_dish_for_user
from app.models import CartItem, Dish, Order, OrderConfirmation, Restaurant, User
from app.services.cart import view_cart

ORDER_STATUSES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
SIMULATION_STEP_SECONDS = 15
CONFIRMATION_TTL_MINUTES = 5


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def sync_order_status(db: AsyncSession, order: Order) -> Order:
    if order.status in ("CANCELLED", "DELIVERED"):
        return order

    now = datetime.now(timezone.utc)
    elapsed = max(0.0, (now - _as_utc(order.created_at)).total_seconds())
    step_idx = min(len(ORDER_STATUSES) - 1, int(elapsed // SIMULATION_STEP_SECONDS))
    target_status = ORDER_STATUSES[step_idx]

    if target_status != order.status:
        order.status = target_status
        order.updated_at = now
        await db.commit()
        await db.refresh(order)
    return order


def _serialize_order(order: Order) -> dict:
    return {
        "order_id": order.id,
        "restaurant_id": order.restaurant_id,
        "items": order.items_snapshot,
        "total_amount": order.total_amount,
        "eta_minutes": order.eta_minutes,
        "delivery_address": order.delivery_address,
        "status": order.status,
        "created_at": _as_utc(order.created_at).isoformat(),
        "updated_at": _as_utc(order.updated_at).isoformat(),
    }


async def preview_order(db: AsyncSession, user: User) -> dict:
    cart = await view_cart(db, user)
    if not cart["items"]:
        raise GuardrailError("EMPTY_CART", "Your cart is empty. Add at least one dish before previewing.")

    rest_res = await db.execute(select(Restaurant).where(Restaurant.id == cart["restaurant_id"]))
    restaurant = rest_res.scalar_one_or_none()
    if not restaurant or not restaurant.is_open:
        raise GuardrailError("RESTAURANT_CLOSED", "Restaurant is currently closed and cannot take orders.")

    for item in cart["items"]:
        dish = (await db.execute(select(Dish).where(Dish.id == item["dish_id"]))).scalar_one()
        validate_dish_for_user(user, restaurant, dish)

    requires_high_value = cart["subtotal"] > HIGH_VALUE_THRESHOLD
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=CONFIRMATION_TTL_MINUTES)

    confirmation = OrderConfirmation(
        user_id=user.id,
        restaurant_id=restaurant.id,
        cart_hash=cart["cart_hash"],
        total_amount=cart["subtotal"],
        eta_minutes=cart["estimated_eta_minutes"],
        requires_high_value_confirm=requires_high_value,
        expires_at=expires_at,
    )
    db.add(confirmation)
    await db.commit()
    await db.refresh(confirmation)

    return {
        "confirmation_id": confirmation.id,
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "items": cart["items"],
        "total_amount": confirmation.total_amount,
        "eta_minutes": confirmation.eta_minutes,
        "delivery_address": user.address,
        "requires_high_value_confirm": requires_high_value,
        "high_value_warning": (
            f"Order total ₹{confirmation.total_amount} exceeds ₹{HIGH_VALUE_THRESHOLD}. "
            "Explicit user re-confirmation is required before placing."
            if requires_high_value
            else None
        ),
        "expires_at": _as_utc(confirmation.expires_at).isoformat(),
    }


async def place_order(
    db: AsyncSession,
    user: User,
    confirmation_id: str,
    high_value_confirmed: bool = False,
) -> dict:
    if not confirmation_id:
        raise GuardrailError("MISSING_CONFIRMATION", "A valid confirmation_id from preview_order is required.")

    res = await db.execute(
        select(OrderConfirmation).where(
            OrderConfirmation.id == confirmation_id,
            OrderConfirmation.user_id == user.id,
        )
    )
    conf = res.scalar_one_or_none()
    if not conf:
        raise GuardrailError("INVALID_CONFIRMATION", "Invalid confirmation_id. Call preview_order first.")

    if conf.used_at is not None:
        raise GuardrailError("CONFIRMATION_ALREADY_USED", "This confirmation_id has already been used.")

    now = datetime.now(timezone.utc)
    if now > _as_utc(conf.expires_at):
        raise GuardrailError("CONFIRMATION_EXPIRED", "confirmation_id has expired. Call preview_order again.")

    if conf.requires_high_value_confirm and not high_value_confirmed:
        raise GuardrailError(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            f"Order total ₹{conf.total_amount} exceeds ₹{HIGH_VALUE_THRESHOLD}. "
            "Ask the user to explicitly confirm again and pass high_value_confirmed=true.",
        )

    cart = await view_cart(db, user)
    if not cart["items"]:
        raise GuardrailError("EMPTY_CART", "Cart is empty.")

    if cart["cart_hash"] != conf.cart_hash or cart["restaurant_id"] != conf.restaurant_id:
        raise GuardrailError(
            "CART_CHANGED",
            "Cart has changed since preview_order was called. Call preview_order again.",
        )

    rest_res = await db.execute(select(Restaurant).where(Restaurant.id == conf.restaurant_id))
    restaurant = rest_res.scalar_one_or_none()
    if not restaurant or not restaurant.is_open:
        raise GuardrailError("RESTAURANT_CLOSED", "Restaurant is currently closed.")

    for item in cart["items"]:
        dish = (await db.execute(select(Dish).where(Dish.id == item["dish_id"]))).scalar_one()
        validate_dish_for_user(user, restaurant, dish)

    order = Order(
        user_id=user.id,
        restaurant_id=conf.restaurant_id,
        items_snapshot=cart["items"],
        total_amount=conf.total_amount,
        eta_minutes=conf.eta_minutes,
        delivery_address=user.address,
        status="PLACED",
    )
    conf.used_at = now
    db.add(order)
    await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    await db.commit()
    await db.refresh(order)

    return _serialize_order(order)


async def track_order(db: AsyncSession, user: User, order_id: str) -> dict:
    res = await db.execute(
        select(Order).where(Order.id == order_id, Order.user_id == user.id)
    )
    order = res.scalar_one_or_none()
    if not order:
        raise GuardrailError("ORDER_NOT_FOUND", f"Order '{order_id}' not found.")

    order = await sync_order_status(db, order)
    return _serialize_order(order)


async def list_orders(db: AsyncSession, user: User) -> list[dict]:
    res = await db.execute(
        select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())
    )
    orders = res.scalars().all()
    out = []
    for o in orders:
        o = await sync_order_status(db, o)
        out.append(_serialize_order(o))
    return out


async def cancel_order(db: AsyncSession, user: User, order_id: str) -> dict:
    res = await db.execute(
        select(Order).where(Order.id == order_id, Order.user_id == user.id)
    )
    order = res.scalar_one_or_none()
    if not order:
        raise GuardrailError("ORDER_NOT_FOUND", f"Order '{order_id}' not found.")

    order = await sync_order_status(db, order)
    if order.status in ("OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"):
        raise GuardrailError(
            "CANNOT_CANCEL",
            f"Order cannot be cancelled once status is {order.status}.",
        )

    order.status = "CANCELLED"
    order.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(order)
    return _serialize_order(order)
