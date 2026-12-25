from datetime import datetime, timezone
import json
import time
from collections.abc import AsyncGenerator
from openai import AsyncOpenAI
from pydantic import BaseModel
from sqlalchemy import select
from app.agent.prompts import build_system_prompt
from app.config import settings
from app.db import AsyncSessionLocal
from app.mcp_server import (
    add_to_cart,
    cancel_order,
    current_bearer_token,
    get_menu,
    place_order,
    preview_order,
    search_restaurants,
    track_order,
    view_cart,
)
from app.models import OrderConfirmation, User
from app.services import cart as cart_svc

TOOL_FUNCTIONS = {
    "search_restaurants": search_restaurants,
    "get_menu": get_menu,
    "add_to_cart": add_to_cart,
    "view_cart": view_cart,
    "preview_order": preview_order,
    "place_order": place_order,
    "track_order": track_order,
    "cancel_order": cancel_order,
}

OPENAI_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_restaurants",
            "description": "Search Twiggy restaurants in the user's city with filters and live ETA.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string"},
                    "cuisine": {"type": "string"},
                    "min_rating": {"type": "number"},
                    "max_price_band": {
                        "type": "integer",
                        "description": "Price tier integer from 1 (budget) to 3 (premium). Do NOT pass rupee amounts.",
                    },
                    "veg_only": {"type": "boolean"},
                    "max_eta_minutes": {"type": "integer"},
                    "only_open": {"type": "boolean"},
                    "query": {"type": "string"},
                    "limit": {"type": "integer"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_menu",
            "description": "Get a restaurant's menu with dish details, ETA, and safe_for_user flags.",
            "parameters": {
                "type": "object",
                "properties": {
                    "restaurant_id": {"type": "string"},
                    "only_safe": {"type": "boolean"},
                    "max_price": {"type": "integer"},
                    "min_spice": {
                        "type": "integer",
                        "description": "Spice level integer from 1 (mild) to 5 (very spicy).",
                    },
                    "max_spice": {
                        "type": "integer",
                        "description": "Spice level integer from 1 (mild) to 5 (very spicy).",
                    },
                },
                "required": ["restaurant_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_to_cart",
            "description": "Set the exact quantity of a dish in the user's cart (use quantity=0 to remove).",
            "parameters": {
                "type": "object",
                "properties": {
                    "dish_id": {"type": "string"},
                    "quantity": {"type": "integer"},
                },
                "required": ["dish_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "view_cart",
            "description": "View the user's current cart items, subtotal, and estimated ETA.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "preview_order",
            "description": "Preview the cart and generate a confirmation_id required by place_order.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "place_order",
            "description": "Place an order using a valid confirmation_id from preview_order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "confirmation_id": {"type": "string"},
                    "high_value_confirmed": {"type": "boolean"},
                },
                "required": ["confirmation_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "track_order",
            "description": "Track live status of a placed order.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_order",
            "description": "Cancel an order before it is OUT_FOR_DELIVERY.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    },
]


def _get_client() -> AsyncOpenAI:
    if not settings.llm_api_key:
        raise RuntimeError("LLM_API_KEY is not set in backend/.env")
    return AsyncOpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url)


def _normalize_tool_result(value):
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, list):
        return [_normalize_tool_result(item) for item in value]
    return value


async def _get_pending_confirmation(user_id: str) -> dict | None:
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(OrderConfirmation)
            .where(
                OrderConfirmation.user_id == user_id,
                OrderConfirmation.used_at.is_(None),
            )
            .order_by(OrderConfirmation.created_at.desc())
            .limit(1)
        )
        conf = res.scalar_one_or_none()
        if not conf:
            return None
        exp = conf.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > exp:
            return None
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if not user:
            return None
        cart = await cart_svc.view_cart(db, user)
        if not cart["items"]:
            return None
        current_hash = cart_svc.compute_cart_hash(cart["items"])
        if current_hash != conf.cart_hash or cart["restaurant_id"] != conf.restaurant_id:
            return None
        return {
            "id": conf.id,
            "total_amount": conf.total_amount,
            "requires_high_value_confirm": conf.requires_high_value_confirm,
        }


async def stream_agent_turn(
    user: User,
    bearer_token: str,
    messages: list[dict],
    max_steps: int = 8,
) -> AsyncGenerator[dict, None]:
    client = _get_client()
    pending_conf = await _get_pending_confirmation(user.id)
    convo = [{"role": "system", "content": build_system_prompt(user, pending_conf)}] + messages
    ctx_token = current_bearer_token.set(bearer_token)
    started = time.perf_counter()
    tool_call_count = 0
    prompt_tokens = 0
    completion_tokens = 0

    try:
        replied = False
        for _ in range(max_steps):
            resp = await client.chat.completions.create(
                model=settings.llm_model,
                messages=convo,
                tools=OPENAI_TOOLS,
                tool_choice="auto",
                temperature=0.2,
            )
            if resp.usage:
                prompt_tokens += resp.usage.prompt_tokens or 0
                completion_tokens += resp.usage.completion_tokens or 0

            msg = resp.choices[0].message
            if msg.tool_calls:
                convo.append(msg.model_dump(exclude_none=True))
                for tc in msg.tool_calls:
                    name = tc.function.name
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}

                    tool_call_count += 1
                    yield {"type": "tool_start", "name": name, "args": args}

                    fn = TOOL_FUNCTIONS.get(name)
                    if not fn:
                        result = {"error": True, "message": f"Unknown tool: {name}"}
                    else:
                        try:
                            result = _normalize_tool_result(await fn(**args))
                        except Exception as exc:
                            result = {"error": True, "message": str(exc)}

                    yield {"type": "tool_end", "name": name, "args": args, "result": result}
                    if name in ("add_to_cart", "place_order", "view_cart"):
                        cart_state = _normalize_tool_result(await view_cart())
                        yield {"type": "cart_update", "cart": cart_state}

                    tool_payload = result
                    if name == "get_menu" and isinstance(result, dict) and "dishes" in result:
                        tool_payload = {**result, "dishes": result["dishes"][:10]}

                    convo.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": json.dumps(tool_payload),
                        }
                    )
            else:
                text = msg.content or ""
                for chunk in text.split(" "):
                    yield {"type": "token", "content": chunk + " "}
                replied = True
                break

        if not replied:
            final_resp = await client.chat.completions.create(
                model=settings.llm_model,
                messages=convo
                + [
                    {
                        "role": "system",
                        "content": "Stop calling tools now and give a concise final answer to the user based on what you found.",
                    }
                ],
                temperature=0.2,
            )
            if final_resp.usage:
                prompt_tokens += final_resp.usage.prompt_tokens or 0
                completion_tokens += final_resp.usage.completion_tokens or 0
            text = (
                final_resp.choices[0].message.content
                or "I checked the available menus—could you clarify your preference?"
            )
            for chunk in text.split(" "):
                yield {"type": "token", "content": chunk + " "}

        cart_state = _normalize_tool_result(await view_cart())
        yield {"type": "cart_update", "cart": cart_state}
        yield {
            "type": "done",
            "metrics": {
                "tool_calls": tool_call_count,
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
            },
        }
    finally:
        current_bearer_token.reset(ctx_token)


async def run_agent_turn(user: User, bearer_token: str, messages: list[dict]) -> dict:
    reply_parts: list[str] = []
    tool_trace: list[dict] = []
    cart: dict = {}
    metrics: dict = {}

    async for event in stream_agent_turn(user, bearer_token, messages):
        if event["type"] == "token":
            reply_parts.append(event["content"])
        elif event["type"] == "tool_end":
            tool_trace.append(
                {"name": event["name"], "args": event["args"], "result": event["result"]}
            )
        elif event["type"] == "cart_update":
            cart = event["cart"]
        elif event["type"] == "done":
            metrics = event["metrics"]

    return {
        "reply": "".join(reply_parts).strip(),
        "tool_trace": tool_trace,
        "cart": cart,
        "metrics": metrics,
    }
