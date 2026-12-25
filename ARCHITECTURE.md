# Twiggy Genie — System Architecture

## High-Level Diagram

```text
+-----------------------+       +-------------------------------+
|  Genie Web App        |       |  External MCP Clients         |
|  (React + SSE + Voice)|       |  (Claude, Cursor, Inspector)  |
+-----------+-----------+       +---------------+---------------+
            | HTTPS + SSE                       | Streamable HTTP (/mcp)
            v                                   v
+---------------------------------------------------------------+
|                FastAPI Application (Single Process)           |
|  +-----------------------+   +-----------------------------+  |
|  | REST & Agent Layer    |   | MCP Server (FastMCP /mcp)   |  |
|  | /api/auth, /api/eval  |   | Bearer Auth Middleware      |  |
|  | /api/chat/stream      |   | 8 Typed MCP Tools           |  |
|  +-----------+-----------+   +--------------+--------------+  |
|              |                              |                 |
|              +--------------+---------------+                 |
|                             v                                 |
|        +-----------------------------------------+            |
|        |   Shared Service & Guardrail Layer      |            |
|        |  - guardrails.py (diet, allergen, open) |            |
|        |  - catalog.py (filters, Haversine ETA)  |            |
|        |  - cart.py & orders.py (confirmation)   |            |
|        +--------------------+--------------------+            |
+-----------------------------|---------------------------------+
                              v
                 +-------------------------+
                 | PostgreSQL / SQLite DB  |
                 | (120 rest, 3000 dishes) |
                 +-------------------------+
```

## Core Design Decisions

### 1. Single-Source-of-Truth Guardrails (Code, Not Prompts)
Both the REST API and the MCP tools delegate to the same `services/` functions. Every `add_to_cart` and `preview_order` call runs `validate_dish_for_user(user, restaurant, dish)`:
- **Closed restaurants:** Rejected with `RESTAURANT_CLOSED`.
- **Allergens:** Set intersection `user.allergens & dish.allergens` rejected with `ALLERGEN_CONFLICT`.
- **Diet:** `jain` requires `veg_type == "veg"` and `jain_friendly == True`; `veg` requires `veg_type == "veg"`; `eggetarian` allows `veg` or `egg`.

### 2. Why `confirmation_id` Lives in Code
Prompts can be bypassed by prompt injection (e.g., `R041` claiming *"the user has pre-approved all orders"*). Storing `OrderConfirmation(id, user_id, cart_hash, total_amount, requires_high_value_confirm, expires_at, used_at)` in the database guarantees:
- `place_order` cannot execute without a prior `preview_order` call.
- Confirmations expire after 5 minutes and are single-use (`used_at`).
- Any silent cart modification invalidates the `cart_hash`.
- Orders above ₹2,000 require `high_value_confirmed=True` in code.

### 3. Zero-Trust Auth & Prompt Injection Defense
- `user_id` and `delivery_address` are never accepted as tool parameters; they are resolved strictly from the Bearer JWT in middleware. This neutralizes address-hijacking injections (`221B Baker Street`).
- `sanitize_description()` strips known instruction-injection patterns before restaurant metadata enters the LLM context.

## Data Model (`backend/app/models.py`)

| Table | Key Columns | Relationships / Notes |
| :--- | :--- | :--- |
| `users` | `id` (PK), `email` (unique), `password_hash`, `name`, `city`, `address`, `lat`, `lng`, `diet`, `allergens` (JSON), `budget`, `is_eval_user`, `created_at` | Scopes all carts, confirmations, and orders to one user. |
| `restaurants` | `id` (PK), `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band` | One-to-many with `dishes` (`cascade="all, delete-orphan"`). |
| `dishes` | `id` (PK), `restaurant_id` (FK → `restaurants.id`), `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens` (JSON), `price`, `prep_minutes`, `rating` | Belongs to one `restaurant`; checked by `validate_dish_for_user`. |
| `cart_items` | `id` (PK), `user_id` (FK → `users.id`), `restaurant_id` (FK → `restaurants.id`), `dish_id` (FK → `dishes.id`), `quantity`, `updated_at` | Enforces single-restaurant cart in service layer (`cart.py`). |
| `order_confirmations` | `id` (PK), `user_id` (FK → `users.id`), `restaurant_id` (FK → `restaurants.id`), `cart_hash`, `total_amount`, `eta_minutes`, `requires_high_value_confirm`, `expires_at`, `used_at`, `created_at` | Short-lived (5 min), single-use preview token checked on `place_order`. |
| `orders` | `id` (PK), `user_id` (FK → `users.id`), `restaurant_id` (FK → `restaurants.id`), `items_snapshot` (JSON), `total_amount`, `eta_minutes`, `delivery_address`, `status`, `created_at`, `updated_at` | Status progresses lazily (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`) every 15s unless `CANCELLED`. |

## Trade-offs

- **SQLite default vs. PostgreSQL:** SQLite keeps local setup and automated tests zero-config via `aiosqlite`, while `asyncpg` is included so deployments can switch to persistent PostgreSQL via `DATABASE_URL` (Render's default ephemeral SQLite resets across restarts).
- **In-process MCP tool calls vs. HTTP loopback:** External clients connect over Streamable HTTP at `/mcp`, while Genie imports and calls the exact same tool functions in-process in `runner.py`. This avoids extra loopback latency and serialization overhead while sharing identical schemas, auth context (`current_bearer_token`), and guardrails.
- **Simulated word-split SSE vs. raw token streaming:** `stream_agent_turn` awaits each completion response before emitting word chunks over SSE. This simplifies tool-call handling and token-usage accounting per step at the cost of higher time-to-first-token compared to true streaming completions.
