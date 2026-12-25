# Twiggy Genie — Architecture

Twiggy Genie is a full-stack food-ordering platform exposing its catalog, cart, and order lifecycle through both REST endpoints and a remote **Streamable HTTP MCP server** (`/mcp/`), paired with **Genie**, a streaming AI ordering assistant that operates on the exact same MCP tools.

## High-Level Components

```mermaid
flowchart LR
    UI["Frontend (React/Vite)"] -->|REST + SSE| API["FastAPI Backend"]
    Client["External MCP Clients"] -->|Streamable HTTP + Bearer JWT| MW["mcp_bearer_auth_middleware"]
    MW -->|/mcp rewritten to /mcp/| MCP["FastMCP Server (8 Tools)"]
    API --> Routers["Routers: auth, commerce, chat"]
    Routers --> Agent["Genie Agent Runner (OpenAI SDK)"]
    Agent -->|Calls MCP tools| MCP
    MCP --> Guard["Guardrails & Domain Services"]
    Routers --> Guard
    Guard --> DB[("SQLite / SQLAlchemy Async")]
    Agent -->|LLM API| LLM["OpenAI-compatible LLM (e.g. Groq / Gemini)"]
```

## Backend Structure (`backend/app/`)

- **`main.py`** — FastAPI app entrypoint, lifespan hook (`init_db()` and `mcp.session_manager.run()`), CORS middleware, `mcp_bearer_auth_middleware` (normalizes `/mcp` → `/mcp/` to avoid `307` redirects on `POST`, validates Bearer JWT, binds `current_bearer_token` contextvar), router registration, `/mcp` mount, and `/health`.
- **`mcp_server.py`** — FastMCP Streamable HTTP server exposing 8 typed tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`.
- **`auth.py` / `config.py` / `db.py` / `models.py` / `schemas.py`** — JWT auth, environment configuration (`pydantic-settings`), async SQLAlchemy setup, ORM models, and API schemas.
- **`guardrails.py` & `services/`** (`catalog.py`, `cart.py`, `orders.py`) — Deterministic domain enforcement shared by REST and MCP:
  - Per-user data isolation using the authenticated Bearer token.
  - Dietary (`veg`, `jain`, `eggetarian`) and allergen blocking.
  - Closed-restaurant blocking and Haversine-based ETA calculation.
  - Order confirmation guardrails (`confirmation_id` lifecycle and high-value > ₹2,000 re-confirmation).
  - Order status progression and cancellation rules.
- **`routers/`** (`auth.py`, `commerce.py`, `chat.py`) — Auth/profile and eval-token endpoints, catalog/cart/order REST APIs, SSE chat streaming (`POST /api/chat/stream`), and SSE order tracking (`GET /api/orders/{order_id}/stream`).
- **`agent/`** (`prompts.py`, `runner.py`) — System prompt builder (user profile, IST meal slot, safety/confirmation/injection rules) and `AsyncOpenAI` multi-step tool-calling loop with SSE event streaming (`token`, `tool_start`, `tool_end`, `cart_update`, `done`).

## Frontend (`frontend/src/`)

- React + Vite chat and ordering interface (`App.jsx`) supporting session profile setup via `POST /api/eval/token`, SSE streaming chat replies, collapsible tool-call trace cards, live cart state, live order tracking via SSE, and browser Web Speech API voice input.

## Request & Auth Flows

1. **External MCP Client** sends `POST /mcp` or `POST /mcp/` with `Authorization: Bearer <jwt>`. `mcp_bearer_auth_middleware` rewrites `/mcp` to `/mcp/`, verifies the JWT, sets `current_bearer_token`, and dispatches to `mcp_app`.
2. **Genie Web Chat** sends `POST /api/chat/stream` with Bearer JWT and message history. `stream_agent_turn` binds `current_bearer_token`, calls the configured OpenAI-compatible LLM with the 8 tool definitions, executes the matching functions from `mcp_server.py`, and streams events back as SSE.
3. **Live Order Tracking** opens `GET /api/orders/{order_id}/stream` and polls the database until the order reaches `DELIVERED` or `CANCELLED`.

## Testing & Verification

- **`backend/tests/`** — Automated test suite configured via `backend/pytest.ini` (`asyncio_mode = strict`, `asyncio_default_fixture_loop_scope = function`).
- **`backend/scripts/run_evals.py`** — Reproducible end-to-end eval harness.
