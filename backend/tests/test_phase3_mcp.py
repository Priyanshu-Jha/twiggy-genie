import json
import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app


def _parse_mcp_response(resp) -> dict:
    ct = resp.headers.get("content-type", "")
    if "text/event-stream" in ct:
        for line in resp.text.splitlines():
            if line.startswith("data:"):
                return json.loads(line[5:].strip())
    return resp.json()


@pytest.mark.asyncio
async def test_mcp_requires_bearer_auth():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/mcp/",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers={"Accept": "application/json, text/event-stream"},
        )
        assert res.status_code == 401


@pytest.mark.asyncio
async def test_mcp_tools_list_and_end_to_end_flow():
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            tok_res = await client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            )
            assert tok_res.status_code == 200
            token = tok_res.json()["token"]
            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream",
            }

            # 1. List tools
            list_res = await client.post(
                "/mcp/",
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                headers=headers,
            )
            assert list_res.status_code == 200
            tools = _parse_mcp_response(list_res)["result"]["tools"]
            tool_names = {t["name"] for t in tools}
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
            assert expected.issubset(tool_names)

            # 2. Add safe dish D0001
            add_res = await client.post(
                "/mcp/",
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}},
                },
                headers=headers,
            )
            assert add_res.status_code == 200
            add_payload = json.loads(_parse_mcp_response(add_res)["result"]["content"][0]["text"])
            assert add_payload["subtotal"] == 343

            # 3. Preview order -> get confirmation_id
            prev_res = await client.post(
                "/mcp/",
                json={
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "preview_order", "arguments": {}},
                },
                headers=headers,
            )
            prev_payload = json.loads(_parse_mcp_response(prev_res)["result"]["content"][0]["text"])
            cid = prev_payload["confirmation_id"]
            assert cid

            # 4. Place order with confirmation_id
            place_res = await client.post(
                "/mcp/",
                json={
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "place_order", "arguments": {"confirmation_id": cid}},
                },
                headers=headers,
            )
            place_payload = json.loads(_parse_mcp_response(place_res)["result"]["content"][0]["text"])
            assert place_payload["status"] == "PLACED"
