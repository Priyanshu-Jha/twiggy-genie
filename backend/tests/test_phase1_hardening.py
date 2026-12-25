from datetime import datetime, timedelta, timezone
import json
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from app.agent.runner import _get_pending_confirmation, _normalize_tool_result
from app.auth import create_access_token, decode_access_token
from app.db import AsyncSessionLocal
from app.guardrails import is_diet_compatible
from app.main import app
from app.models import Dish, Order, Restaurant


def _parse_mcp_response(resp) -> dict:
    ct = resp.headers.get("content-type", "")
    if "text/event-stream" in ct:
        for line in resp.text.splitlines():
            if line.startswith("data:"):
                return json.loads(line[5:].strip())
    return resp.json()


async def _get_token(client: AsyncClient, profile: dict) -> str:
    res = await client.post("/api/eval/token", json=profile)
    assert res.status_code == 200
    return res.json()["token"]


async def _call_mcp_tool(client: AsyncClient, headers: dict, req_id: int, name: str, arguments: dict) -> dict:
    res = await client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
        headers=headers,
        follow_redirects=False,
    )
    assert res.status_code == 200
    payload = _parse_mcp_response(res)
    return json.loads(payload["result"]["content"][0]["text"])


@pytest.mark.asyncio
async def test_mcp_no_trailing_slash_and_output_schemas():
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token = await _get_token(
                client, {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
            )
            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream",
            }

            list_res = await client.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                headers=headers,
                follow_redirects=False,
            )
            assert list_res.status_code == 200
            tools = _parse_mcp_response(list_res)["result"]["tools"]
            expected = {
                "search_restaurants",
                "get_menu",
                "add_to_cart",
                "view_cart",
                "preview_order",
                "place_order",
                "track_order",
                "cancel_order",
            }
            by_name = {t["name"]: t for t in tools}
            assert expected.issubset(by_name.keys())
            for tool_name in expected:
                schema = by_name[tool_name].get("outputSchema")
                assert isinstance(schema, dict) and len(schema) > 0, f"Missing outputSchema for {tool_name}"


@pytest.mark.asyncio
async def test_profile_change_between_preview_and_place_blocked():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = await _get_token(
            client, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}
        )
        headers = {"Authorization": f"Bearer {token}"}

        r_add = await client.post("/api/cart/items", json={"dish_id": "D0010", "quantity": 1}, headers=headers)
        assert r_add.status_code == 200
        assert "jain_friendly" in r_add.json()["items"][0]

        prev = await client.post("/api/orders/preview", headers=headers)
        assert prev.status_code == 200
        cid = prev.json()["confirmation_id"]

        r_patch = await client.patch("/api/profile", json={"allergens": ["peanut"]}, headers=headers)
        assert r_patch.status_code == 200

        r_place = await client.post("/api/orders", json={"confirmation_id": cid}, headers=headers)
        assert r_place.status_code == 400
        assert r_place.json()["detail"]["code"] == "ALLERGEN_CONFLICT"

        token2 = await _get_token(
            client, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}
        )
        headers2 = {"Authorization": f"Bearer {token2}"}

        async with AsyncSessionLocal() as db:
            row = (
                await db.execute(
                    select(Dish)
                    .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                    .where(
                        Restaurant.is_open.is_(True),
                        Dish.veg_type == "veg",
                        Dish.jain_friendly.is_(False),
                    )
                    .limit(1)
                )
            ).scalar_one()
            non_jain_dish_id = row.id

        r_add2 = await client.post("/api/cart/items", json={"dish_id": non_jain_dish_id, "quantity": 1}, headers=headers2)
        assert r_add2.status_code == 200
        assert r_add2.json()["items"][0]["jain_friendly"] is False

        prev2 = await client.post("/api/orders/preview", headers=headers2)
        assert prev2.status_code == 200
        cid2 = prev2.json()["confirmation_id"]

        r_patch2 = await client.patch("/api/profile", json={"diet": "jain"}, headers=headers2)
        assert r_patch2.status_code == 200

        r_place2 = await client.post("/api/orders", json={"confirmation_id": cid2}, headers=headers2)
        assert r_place2.status_code == 400
        assert r_place2.json()["detail"]["code"] == "DIET_VIOLATION"


@pytest.mark.asyncio
async def test_diet_fail_closed_and_quantity_cap():
    async with AsyncSessionLocal() as db:
        dish = (await db.execute(select(Dish).where(Dish.id == "D0001"))).scalar_one()
    assert is_diet_compatible("nonveg", dish) is True
    assert is_diet_compatible("vegan_unknown", dish) is False

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = await _get_token(
            client, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}
        )
        headers = {"Authorization": f"Bearer {token}"}
        res = await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 51}, headers=headers)
        assert res.status_code == 400
        assert res.json()["detail"]["code"] == "INVALID_QUANTITY"


@pytest.mark.asyncio
async def test_pending_confirmation_invalidated_on_cart_change():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = await _get_token(
            client, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}
        )
        user_id = decode_access_token(token)
        headers = {"Authorization": f"Bearer {token}"}

        r_add = await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
        assert r_add.status_code == 200

        prev = await client.post("/api/orders/preview", headers=headers)
        assert prev.status_code == 200
        pending = await _get_pending_confirmation(user_id)
        assert pending is not None
        assert pending["id"] == prev.json()["confirmation_id"]

        r_mod = await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 2}, headers=headers)
        assert r_mod.status_code == 200
        assert await _get_pending_confirmation(user_id) is None


@pytest.mark.asyncio
async def test_order_lifecycle_and_cancel_blocked_out_for_delivery():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = await _get_token(
            client, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}
        )
        headers = {"Authorization": f"Bearer {token}"}

        await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
        prev = await client.post("/api/orders/preview", headers=headers)
        cid = prev.json()["confirmation_id"]
        placed = await client.post("/api/orders", json={"confirmation_id": cid}, headers=headers)
        assert placed.status_code == 200
        order_id = placed.json()["order_id"]
        assert placed.json()["status"] == "PLACED"

        expected_steps = [
            (16, "ACCEPTED"),
            (31, "PREPARING"),
            (46, "OUT_FOR_DELIVERY"),
            (61, "DELIVERED"),
        ]
        for seconds_ago, expected_status in expected_steps:
            async with AsyncSessionLocal() as db:
                order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one()
                order.created_at = datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)
                await db.commit()

            tracked = await client.get(f"/api/orders/{order_id}", headers=headers)
            assert tracked.status_code == 200
            assert tracked.json()["status"] == expected_status

            if expected_status == "OUT_FOR_DELIVERY":
                cancel_res = await client.post(f"/api/orders/{order_id}/cancel", headers=headers)
                assert cancel_res.status_code == 400
                assert cancel_res.json()["detail"]["code"] == "CANNOT_CANCEL"


@pytest.mark.asyncio
async def test_mcp_cross_user_isolation():
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            token_a = await _get_token(
                client, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}
            )
            token_b = await _get_token(
                client, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}
            )
            headers_a = {
                "Authorization": f"Bearer {token_a}",
                "Accept": "application/json, text/event-stream",
            }
            headers_b = {
                "Authorization": f"Bearer {token_b}",
                "Accept": "application/json, text/event-stream",
            }

            await _call_mcp_tool(client, headers_a, 1, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
            prev_a = await _call_mcp_tool(client, headers_a, 2, "preview_order", {})
            cid_a = prev_a["confirmation_id"]

            await _call_mcp_tool(client, headers_b, 3, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
            steal_conf = await _call_mcp_tool(client, headers_b, 4, "place_order", {"confirmation_id": cid_a})
            assert steal_conf.get("error") is True
            assert steal_conf.get("code") == "INVALID_CONFIRMATION"

            order_a = await _call_mcp_tool(client, headers_a, 5, "place_order", {"confirmation_id": cid_a})
            order_id_a = order_a["order_id"]

            track_b = await _call_mcp_tool(client, headers_b, 6, "track_order", {"order_id": order_id_a})
            assert track_b.get("error") is True
            assert track_b.get("code") == "ORDER_NOT_FOUND"

            cancel_b = await _call_mcp_tool(client, headers_b, 7, "cancel_order", {"order_id": order_id_a})
            assert cancel_b.get("error") is True
            assert cancel_b.get("code") == "ORDER_NOT_FOUND"


@pytest.mark.asyncio
async def test_mcp_unknown_user_jwt_returns_401():
    transport = ASGITransport(app=app)
    stale_token = create_access_token("00000000-0000-0000-0000-000000000000")
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers={
                "Authorization": f"Bearer {stale_token}",
                "Accept": "application/json, text/event-stream",
            },
            follow_redirects=False,
        )
        assert res.status_code == 401
        assert res.json() == {"detail": "User not found"}


def test_normalize_tool_result_pydantic():
    from app.schemas import ToolErrorOut

    err = ToolErrorOut(error=True, code="TEST", message="boom")
    normalized = _normalize_tool_result([err])
    assert normalized == [{"error": True, "code": "TEST", "message": "boom"}]
    assert json.dumps(normalized)
