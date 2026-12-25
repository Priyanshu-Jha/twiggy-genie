# Twiggy Genie — AI Food Ordering Platform & Remote MCP Server

Twiggy Genie is a full-stack food-delivery platform that exposes its restaurant catalogue, cart, and order lifecycle as a remote **Streamable HTTP MCP server** (`/mcp`) alongside **Genie**, an AI-powered conversational web assistant built on the exact same MCP tools.

## Live Deployment
- **Genie Web App (Frontend):** https://twiggy-genie-nine-coral.vercel.app/
- **Backend API & Swagger Docs:** https://twiggy-genie-pz8n.onrender.com/docs
- **Remote MCP Endpoint:** https://twiggy-genie-pz8n.onrender.com/mcp
- **Health Check:** https://twiggy-genie-pz8n.onrender.com/health

## Documentation
- **[System Architecture](./ARCHITECTURE.md)** — High-level diagram, single-process design, and core engineering tradeoffs.
- **[Features & User Flows](./docs/FEATURES.md)** — Complete breakdown of M1–M6, G1/G3, bonus features, and order lifecycle.
- **[API & MCP Reference](./docs/API_AND_MCP.md)** — REST endpoints, all 8 MCP tools, schemas, and MCP Inspector / Claude / Cursor setup.
- **[Security & Guardrails](./docs/SECURITY_AND_GUARDRAILS.md)** — Deterministic code-level safety checks, `confirmation_id` state machine, and prompt-injection defense.
- **[Evaluation Report](./docs/EVALUATION.md)** — Reproducible M6 harness, baseline vs. post-fix metrics, and failure analysis.

---

## Quick Start (Local Development)

### 1. Backend & MCP Server
```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env             # Set LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, JWT_SECRET
python scripts/seed.py           # Seeds 120 restaurants & 3,000 dishes
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```

### 3. Tests & Evals
```bash
cd backend
pytest -v   # 14 passing tests
python scripts/run_evals.py --limit 25 --delay 2.5
```

> **Database Note:** Render uses SQLite (`sqlite+aiosqlite:///./twiggy.db`) by default unless `DATABASE_URL` is configured to point to a persistent PostgreSQL database (`postgresql+asyncpg://...`). On ephemeral filesystems, SQLite data resets on container restart/redeploy.

---

## Connecting External MCP Clients

1. **Generate a scoped Bearer token:**
```bash
curl -X POST https://twiggy-genie-pz8n.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

2. **Configure your MCP client (MCP Inspector, Claude Desktop, Cursor):**
   - **Transport:** Streamable HTTP
   - **URL:** `https://twiggy-genie-pz8n.onrender.com/mcp`
   - **Header:** `Authorization: Bearer <TOKEN>`

---

## Evaluation Summary (M6)

| Metric | Baseline (`openai/gpt-oss-120b`) | Post-Fix (`gemini-2.5-flash`) |
| :--- | :--- | :--- |
| Intents Evaluated | 25 | 25 |
| Task Success Rate | 15/25 (60.0%) | **23/25 (92.0%)** |
| Constraint Violations | **0** | **0** |
| Avg Tool Calls / Intent | 2.44 | 2.44 |
| Latency (Avg / p50 / p95) | 31,768 ms / 5,930 ms / 93,814 ms | **10,083 ms / 7,572 ms / 21,111 ms** |
| Tokens (In / Out) | 157,566 / 9,483 | 185,320 / 3,454 |
| Estimated Cost (USD) | $0.03910 | $0.06423 |

See **[docs/EVALUATION.md](./docs/EVALUATION.md)** for full failure analysis and iteration notes.

---

## Feature Status

| Requirement | Feature | Status |
| :--- | :--- | :--- |
| M1 | Auth & Profile (`signup`, `login`, `PATCH /api/profile`, `/api/eval/token`) | Done |
| M2 | Commerce API (filters, Haversine ETA, closed-restaurant block, order lifecycle) | Done |
| M3 | Remote Streamable HTTP MCP Server (`/mcp`, 8 typed tools, confirmation flow) | Done |
| M4 | Genie Agent (multi-turn edits, clarifying questions, preview before order) | Done |
| M5 | Code-Level Guardrails (allergen, diet, `> ₹2,000` re-confirm, prompt injection) | Done |
| M6 | Reproducible Evals (25 intents, latency/cost/violations) | Done |
| G1 | Streaming replies with collapsible tool-call trace | Done |
| G2 | Preference memory from past orders | Not implemented |
| G3 | Live order tracking via SSE | Done |
| Bonus | Hinglish support | Done |
| Bonus | Voice ordering (speech-in via `SpeechRecognition` + speech-out via `speechSynthesis`) | Done |
| Bonus | IST meal-time awareness | Done |
| Bonus | Group orders (shared link) | Not implemented |

## Test Access / Logins

- **Quick Demo (default tab):** Uses `POST /api/eval/token` to create a fresh isolated user with your chosen city, diet, allergens, and budget—no password needed.
- **Account Auth:** Use the **Sign Up** tab (`POST /api/auth/signup`) to register with an email and password, and **Log In** (`POST /api/auth/login`) to return to an existing account.
- **Profile Editing:** Once inside the app, click **Edit Profile** in the sidebar to update city, address, diet, allergens, or budget (`PATCH /api/profile`).

## AI Usage Log

AI coding assistants were used for boilerplate scaffolding, test-case generation, and code review feedback. System architecture, guardrail design, debugging, evaluation runs, and live deployment verification were owned and tested by the author.
