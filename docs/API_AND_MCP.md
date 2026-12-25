# API & MCP Tool Reference

**Base URL:** `https://twiggy-genie-pz8n.onrender.com`

## Authentication
All protected REST endpoints and `/mcp` require:
```http
Authorization: Bearer <JWT>
```

### Generate a Test Token
```http
POST /api/eval/token
Content-Type: application/json

{
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Bengaluru",
  "budget": 500
}
```

---

## REST Endpoints

| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `GET` | `/health` | No | Service health check |
| `POST` | `/api/auth/signup` | No | Register a new user and return JWT |
| `POST` | `/api/auth/login` | No | Authenticate user and return JWT |
| `POST` | `/api/eval/token` | No | Create an isolated test user and return JWT |
| `GET` | `/api/profile` | Yes | Fetch authenticated user profile |
| `PATCH` | `/api/profile` | Yes | Update profile (`name`, `city`, `address`, `diet`, `allergens`, `budget`) |
| `GET` | `/api/restaurants` | Yes | Search restaurants (`city`, `cuisine`, `min_rating`, `max_price_band`, `veg_only`, `max_eta_minutes`, `only_open`, `query`, `limit`) |
| `GET` | `/api/restaurants/{restaurant_id}/menu` | Yes | Get restaurant menu with `safe_for_user` flags (`only_safe`, `max_price`, `min_spice`, `max_spice`) |
| `GET` | `/api/cart` | Yes | Fetch current user's cart items, subtotal, ETA, and `cart_hash` |
| `POST` | `/api/cart/items` | Yes | Set exact quantity of a dish in cart (`quantity=0` removes item; max `50`) |
| `DELETE` | `/api/cart` | Yes | Clear the current user's cart |
| `POST` | `/api/orders/preview` | Yes | Validate cart and mint a 5-minute, single-use `confirmation_id` |
| `POST` | `/api/orders` | Yes | Place order using `confirmation_id` and optional `high_value_confirmed` |
| `GET` | `/api/orders` | Yes | List the authenticated user's orders |
| `GET` | `/api/orders/{order_id}` | Yes | Track live status of an order |
| `POST` | `/api/orders/{order_id}/cancel` | Yes | Cancel an order before `OUT_FOR_DELIVERY` |
| `POST` | `/api/chat/stream` | Yes | SSE endpoint for Genie multi-turn chat and tool-call trace |
| `GET` | `/api/orders/{order_id}/stream` | Yes | SSE endpoint streaming live order status updates |

---

## MCP Tools (`/mcp`)

Transport: **Streamable HTTP** (`Accept: application/json, text/event-stream`). Both `/mcp` and `/mcp/` are accepted without `307` redirects.

All 8 MCP tools expose typed Pydantic **`inputSchema`** and **`outputSchema`** definitions in `tools/list` (`app/schemas.py`).

| Tool Name | Key Parameters | Output Schema | Purpose |
| :--- | :--- | :--- | :--- |
| `search_restaurants` | `city`, `cuisine`, `min_rating`, `max_price_band`, `veg_only`, `max_eta_minutes`, `only_open`, `query`, `limit` | `list[RestaurantSummaryOut]` | Search restaurants with live ETA filtering |
| `get_menu` | `restaurant_id` (req), `only_safe`, `max_price`, `min_spice`, `max_spice` | `MenuOut \| ToolErrorOut` | Retrieve dishes with `safe_for_user` flags and sanitized descriptions |
| `add_to_cart` | `dish_id` (req), `quantity` | `CartOut \| ToolErrorOut` | Set exact dish quantity in cart (`quantity=0` removes item; max `50`) |
| `view_cart` | *(none)* | `CartOut` | Return current cart items, subtotal, ETA, and `cart_hash` |
| `preview_order` | *(none)* | `OrderPreviewOut \| ToolErrorOut` | Validate cart and mint a 5-minute, single-use `confirmation_id` |
| `place_order` | `confirmation_id` (req), `high_value_confirmed` | `OrderOut \| ToolErrorOut` | Place order after verifying confirmation token, cart hash, and safety guardrails |
| `track_order` | `order_id` (req) | `OrderOut \| ToolErrorOut` | Return live order status and ETA |
| `cancel_order` | `order_id` (req) | `OrderOut \| ToolErrorOut` | Cancel an order if status is before `OUT_FOR_DELIVERY` |

### Smoke Test (JSON-RPC)
```bash
curl -X POST https://twiggy-genie-pz8n.onrender.com/mcp \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
```

---

## Connecting External MCP Clients

### MCP Inspector
```bash
npx @modelcontextprotocol/inspector
```
- **Transport Type:** Streamable HTTP
- **URL:** `https://twiggy-genie-pz8n.onrender.com/mcp`
- **Custom Header:** `Authorization: Bearer <TOKEN>`

### Cursor (`~/.cursor/mcp.json` or `.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy-genie-pz8n.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer <TOKEN>"
      }
    }
  }
}
```

### Claude Desktop (`claude_desktop_config.json`)
Using `mcp-remote` to bridge Streamable HTTP with Bearer auth:
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://twiggy-genie-pz8n.onrender.com/mcp",
        "--header",
        "Authorization: Bearer <TOKEN>"
      ]
    }
  }
}
```
