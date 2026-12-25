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
