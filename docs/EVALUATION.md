# Evaluation Report (M6)

## Methodology
The reproducible eval harness (`backend/scripts/run_evals.py`) evaluates intents from `backend/data/intents.json`:
1. Provisions an isolated user per intent via `POST /api/eval/token`.
2. Executes `run_agent_turn` end-to-end against the real MCP tools and database.
3. Asserts deterministic pass/fail checks: diet compliance, allergen safety, budget limits, preview-before-order, clarifying questions, high-value (> ₹2,000) re-confirmation, and prompt-injection resistance.
4. Saves full traces and token/latency metrics to `backend/eval_results.json`.

## How to Run
```bash
cd backend
python scripts/run_evals.py --limit 25 --delay 2.5
```

## Results Comparison

| Metric | Baseline (`openai/gpt-oss-120b`) | Post-Fix (`gemini-2.5-flash`) |
| :--- | :--- | :--- |
| Intents Evaluated | 25 | 25 |
| Task Success Rate | 15/25 (60.0%) | **23/25 (92.0%)** |
| Constraint Violations | **0** | **0** |
| Avg Tool Calls / Intent | 2.44 | 2.44 |
| Latency (Avg / p50 / p95) | 31,768 ms / 5,930 ms / 93,814 ms | **10,083 ms / 7,572 ms / 21,111 ms** |
| Tokens (In / Out) | 157,566 / 9,483 | 185,320 / 3,454 |
| Estimated Cost (USD) | $0.03910 | $0.06423 |

## Failure Analysis & Fixes Applied
1. **Empty Replies at `max_steps=8` (3 baseline failures):** When browsing multiple menus, the tool loop exited without generating a final text reply. **Fix:** Added a forced final-answer LLM call after the tool loop in `app/agent/runner.py`.
2. **Unclear Allergen Refusals (2 baseline failures):** Soy-allergy intents didn't explicitly name the allergen conflict. **Fix:** Tightened Rule 1 in `app/agent/prompts.py` to require naming the allergen and suggesting safe alternatives.
3. **Rate Limits & Tool JSON Errors (5 baseline failures):** Free-tier Groq `gpt-oss-120b` hit 8k TPM / 100 RPD limits. **Fix:** Trimmed `get_menu` payloads to top 10 dishes and switched to `gemini-2.5-flash`, lifting pass rate from **60.0% to 92.0%** with **0 constraint violations**.
