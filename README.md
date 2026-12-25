# Twiggy Genie — AI Food Ordering Platform & MCP Server

Twiggy Genie is a full-stack food-delivery platform exposing its catalogue, cart, and order lifecycle as a remote **Streamable HTTP MCP server** (`/mcp`) alongside **Genie**, an AI ordering web assistant that uses the exact same MCP tools.

## Live Links
- **Genie Web App:** `<YOUR_VERCEL_URL>`
- **Backend API & Docs:** `<YOUR_RENDER_URL>/docs`
- **Remote MCP Endpoint:** `<YOUR_RENDER_URL>/mcp/`

---

## Features Implemented

### Mandatory (M1–M6)
- **M1 Auth & Profile:** JWT signup/login, user profile (city, address, diet, allergens, default budget), strict per-user data isolation, and `POST /api/eval/token` for automated testing.
- **M2 Commerce API:** Seeded with all 120 restaurants (`R001`–`R120`) and 3,000 dishes (`D0001`–`D3000`). Supports cuisine, veg, rating, price-band, and Haversine-based delivery ETA filtering, closed-restaurant blocking, and an automatic order-status simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
- **M3 Streamable HTTP MCP Server:** Mounted at `/mcp/` with per-user Bearer token auth and all 8 typed tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- **M4 Genie Agent:** Multi-turn natural-language ordering, clarifying questions for ambiguous intents, mandatory cart preview + explicit confirmation before ordering.
- **M5 Code-Level Guardrails:** Deterministic enforcement in `guardrails.py` and `services/`—blocks allergens, diet violations (`veg`/`jain`/`eggetarian`), closed restaurants, missing/expired/reused `confirmation_id`, orders > ₹2,000 without explicit re-confirmation, and sanitizes prompt injections in restaurant descriptions.
- **M6 Reproducible Evals:** End-to-end eval harness (`backend/scripts/run_evals.py`) across 25+ sample intents.

### Good-to-Have & Bonus
- **G1:** SSE streaming replies with collapsible tool-call trace cards.
- **G3:** Live order-status tracking pushed to the UI via SSE (`/api/orders/{id}/stream`).
- **Bonus:** Hinglish support, browser-native Voice Ordering (Web Speech API), and IST time-of-day meal context.

---

## Getting a Test Bearer Token

```bash
curl -X POST <YOUR_RENDER_URL>/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

## Local Setup

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate

pip install -r requirements.txt
python scripts/seed.py
uvicorn app.main:app --reload --port 8000
```