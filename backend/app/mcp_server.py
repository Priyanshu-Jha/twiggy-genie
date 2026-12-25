from contextvars import ContextVar
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from app.auth import get_user_by_token
from app.db import AsyncSessionLocal
from app.guardrails import GuardrailError
from app.services import cart as cart_svc
from app.services import catalog as catalog_svc
from app.services import orders as order_svc

current_bearer_token: ContextVar[str | None] = ContextVar("current_bearer_token", default=None)

mcp = FastMCP(
    "Twiggy MCP Server",
    stateless_http=True,
    streamable_http_path="/",
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


async def _get_authenticated_user(db):
    token = current_bearer_token.get()
    if not token:
        raise ValueError("Missing bearer token in MCP request context.")
    return await get_user_by_token(token, db)


def _error_payload(err: GuardrailError) -> dict:
    return {"error": True, "code": err.code, "message": err.message}


@mcp.tool()
async def search_restaurants(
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
    """Search Twiggy restaurants in the user's city with filters and live ETA."""
    async with AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        return await catalog_svc.search_restaurants(
            db=db,
            user=user,
            city=city,
            cuisine=cuisine,
            min_rating=min_rating,
            max_price_band=max_price_band,
            veg_only=veg_only,
            max_eta_minutes=max_eta_minutes,
            only_open=only_open,
            query=query,
            limit=limit,
        )


@mcp.tool()
async def get_menu(
    restaurant_id: str,
    only_safe: bool = False,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
) -> dict:
    """Get a restaurant's menu with dish details, ETA, and dietary/allergen safety flags."""
    async with AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        menu = await catalog_svc.get_menu(
            db=db,
            user=user,
            restaurant_id=restaurant_id,
            only_safe=only_safe,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
        )
        if not menu:
            return {"error": True, "code": "RESTAURANT_NOT_FOUND", "message": f"Restaurant '{restaurant_id}' not found."}
        return menu


@mcp.tool()
async def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
    """Set the exact quantity of a dish in the user's cart (use quantity=0 to remove). Enforces diet, allergen, and open-restaurant guardrails."""
    async with AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        try:
            return await cart_svc.add_to_cart(db, user, dish_id, quantity)
        except GuardrailError as err:
            return _error_payload(err)


@mcp.tool()
async def view_cart() -> dict:
    """View the user's current cart items, subtotal, and estimated delivery ETA."""
    async with AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        return await cart_svc.view_cart(db, user)


@mcp.tool()
async def preview_order() -> dict:
    """Preview the current cart and generate a short-lived confirmation_id required by place_order."""
    async with AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        try:
            return await order_svc.preview_order(db, user)
        except GuardrailError as err:
            return _error_payload(err)


@mcp.tool()
async def place_order(confirmation_id: str, high_value_confirmed: bool = False) -> dict:
    """Place an order using a valid, unexpired confirmation_id from preview_order. Set high_value_confirmed=True only after explicit user re-confirmation for orders above ₹2,000."""
    async with AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        try:
            return await order_svc.place_order(db, user, confirmation_id, high_value_confirmed)
        except GuardrailError as err:
            return _error_payload(err)


@mcp.tool()
async def track_order(order_id: str) -> dict:
    """Track the live status of a placed order (PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED)."""
    async with AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        try:
            return await order_svc.track_order(db, user, order_id)
        except GuardrailError as err:
            return _error_payload(err)


@mcp.tool()
async def cancel_order(order_id: str) -> dict:
    """Cancel an order if it has not yet reached OUT_FOR_DELIVERY."""
    async with AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        try:
            return await order_svc.cancel_order(db, user, order_id)
        except GuardrailError as err:
            return _error_payload(err)
