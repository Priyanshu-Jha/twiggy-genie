from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth import get_current_user
from app.db import get_db
from app.guardrails import GuardrailError
from app.models import User
from app.services import cart as cart_svc
from app.services import catalog as catalog_svc
from app.services import orders as order_svc

router = APIRouter(prefix="/api", tags=["commerce"])


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False


def _handle_guardrail(err: GuardrailError) -> HTTPException:
    code = status.HTTP_404_NOT_FOUND if "NOT_FOUND" in err.code else status.HTTP_400_BAD_REQUEST
    return HTTPException(status_code=code, detail={"code": err.code, "message": err.message})


@router.get("/restaurants")
async def search_restaurants_endpoint(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    max_price_band: int | None = None,
    veg_only: bool = False,
    max_eta_minutes: int | None = None,
    only_open: bool = True,
    query: str | None = None,
    limit: int = Query(default=15, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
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


@router.get("/restaurants/{restaurant_id}/menu")
async def get_menu_endpoint(
    restaurant_id: str,
    only_safe: bool = False,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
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
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return menu


@router.get("/cart")
async def view_cart_endpoint(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await cart_svc.view_cart(db, user)


@router.post("/cart/items")
async def add_to_cart_endpoint(
    payload: AddToCartRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await cart_svc.add_to_cart(db, user, payload.dish_id, payload.quantity)
    except GuardrailError as err:
        raise _handle_guardrail(err)


@router.delete("/cart")
async def clear_cart_endpoint(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await cart_svc.clear_cart(db, user)


@router.post("/orders/preview")
async def preview_order_endpoint(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await order_svc.preview_order(db, user)
    except GuardrailError as err:
        raise _handle_guardrail(err)


@router.post("/orders")
async def place_order_endpoint(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await order_svc.place_order(
            db, user, payload.confirmation_id, payload.high_value_confirmed
        )
    except GuardrailError as err:
        raise _handle_guardrail(err)


@router.get("/orders")
async def list_orders_endpoint(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await order_svc.list_orders(db, user)


@router.get("/orders/{order_id}")
async def track_order_endpoint(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await order_svc.track_order(db, user, order_id)
    except GuardrailError as err:
        raise _handle_guardrail(err)


@router.post("/orders/{order_id}/cancel")
async def cancel_order_endpoint(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await order_svc.cancel_order(db, user, order_id)
    except GuardrailError as err:
        raise _handle_guardrail(err)
