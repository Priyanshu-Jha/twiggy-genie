# Features & Functional Specification

## Core Platform Capabilities

### 1. Authentication & User Profiles (M1)
- JWT-based signup (`POST /api/auth/signup`), login (`POST /api/auth/login`), and profile management (`GET` / `PATCH /api/profile` for `city`, `address`, `diet`, `allergens`, `budget`).
- Frontend auth screen supports **Quick Demo** (`/api/eval/token`), **Sign Up**, and **Log In** tabs, plus an inline **Edit Profile** form in the sidebar.
- Strict per-user isolation: carts, confirmations, and orders are scoped exclusively to the authenticated `user_id`.
- Automated evaluation token endpoint (`POST /api/eval/token`) for spinning up isolated test users with custom dietary/allergen profiles.

### 2. Commerce Engine & Live Simulator (M2)
- Seeded with **120 restaurants (`R001`–`R120`)** and **3,000 dishes (`D0001`–`D3000`)**.
- **Search & Filtering:** City, cuisine, minimum rating, max price band (`1–3`), veg-only, open-only, and live Haversine-based delivery ETA (`prep_time + travel_time`).
- **Cart Management:** Single-restaurant cart enforcement, exact quantity updates (`quantity=0` removes item, max `50`), `jain_friendly` metadata per item, live subtotal, and ETA calculation.
- **Order Lifecycle Simulator:** Automatically advances orders every 15 seconds:
  `PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`.
- **Cancellation Policy:** Orders can be cancelled anytime before `OUT_FOR_DELIVERY`.

### 3. Remote Streamable HTTP MCP Server (M3)
- Mounted at `/mcp` inside the FastAPI process (supports both `/mcp` and `/mcp/` without `307` redirects).
- Exposes 8 typed tools with Pydantic `inputSchema` and `outputSchema`, backed by the exact same service layer and guardrails as the REST API.

### 4. Genie Conversational Agent (M4)
- Multi-turn natural-language ordering with automatic tool orchestration and formatted Markdown rendering (`react-markdown` + `remark-gfm`) for tables, lists, and emphasis.
- Asks a single clarifying question for underspecified intents (e.g., *"something nice"*) or empty-cart edits (e.g., *"make it two"*).
- Enforces preview-before-order: displays itemized cart, total, delivery address, and ETA, then waits for explicit user confirmation (and a second confirmation above ₹2,000).
- Persists active `confirmation_id` across turns only while the cart hash remains unchanged so confirming an order triggers `place_order` immediately without redundant searches.

### 5. Real-Time UX & Bonus Features (G1, G3, Bonus)
- **SSE Streaming Chat (G1):** Streams replies with buffered chunk parsing, inline error replacement, and collapsible tool-call trace cards.
- **Live Order Tracker (G3):** Pushes order status transitions to the UI via Server-Sent Events (`/api/orders/{id}/stream`) with disconnect detection on the backend.
- **Hinglish Support:** Understands and responds naturally in Hindi-English code-mixed prompts.
- **Full Bidirectional Voice Ordering:** Speech-in via the Web Speech API (`SpeechRecognition`, with graceful error feedback on unsupported/blocked browsers) and speech-out via `window.speechSynthesis` (toggleable `Voice Reply: On/Off`).
- **IST Meal-Time Awareness:** Injects current IST meal slot (breakfast, lunch, evening snacks, dinner, late-night) into agent context.
