# Security & Deterministic Guardrails

Twiggy Genie enforces all safety, dietary, and ordering rules **in backend Python code** (`app/guardrails.py` and `app/services/`), never relying solely on LLM prompt compliance.

## 1. Dish & Restaurant Guardrails
Executed on `add_to_cart`, `preview_order`, **and again inside `place_order`** via `validate_dish_for_user(user, restaurant, dish)`:
- **Closed Restaurant Block (`RESTAURANT_CLOSED`):** Rejects items from restaurants where `is_open == False`.
- **Allergen Block (`ALLERGEN_CONFLICT`):** Rejects any dish where `set(user.allergens) & set(dish.allergens)` is non-empty.
- **Fail-Closed Diet Enforcement (`DIET_VIOLATION`):**
  - `jain`: requires `veg_type == "veg"` and `jain_friendly == True`.
  - `veg`: requires `veg_type == "veg"`.
  - `eggetarian`: allows `veg` or `egg`.
  - `nonveg`: explicitly returns `True`.
  - Any unrecognized diet value **fails closed (`return False`)**.
- **Profile-Change Protection:** Re-running `validate_dish_for_user` inside `place_order` blocks placement if the user updates their diet or allergens via `PATCH /api/profile` between `preview_order` and `place_order`.
- **Quantity Cap (`INVALID_QUANTITY`):** `add_to_cart` rejects quantities above `50` (and negative quantities for dishes not yet in the cart).

## 2. Database-Backed `confirmation_id` State Machine
To prevent unauthorized or prompt-injected orders, `place_order` cannot execute without a valid `OrderConfirmation` record minted by `preview_order`:
- **Ownership:** Bound to `user_id` from the Bearer JWT.
- **Expiration:** Valid for 5 minutes (`expires_at`).
- **Single-Use:** Marked with `used_at` immediately upon order placement.
- **Tamper-Proof Cart Hash:** Computes a deterministic SHA-256 hash of cart items and quantities; any cart change after preview invalidates the `confirmation_id`.
- **Agent Stale-Confirmation Guard:** `_get_pending_confirmation` in `app/agent/runner.py` checks that the cart is non-empty, `restaurant_id` matches, and `compute_cart_hash(cart["items"]) == conf.cart_hash` before injecting a pending preview into the system prompt, preventing stale confirmation IDs after cart edits.
- **High-Value Threshold (> ₹2,000):** `preview_order` sets `requires_high_value_confirm = True`. `place_order` rejects the call unless `high_value_confirmed=True` is explicitly passed.

## 3. Zero-Trust Auth & Prompt Injection Defense
- **Middleware User Verification:** `mcp_bearer_auth_middleware` validates the JWT signature/expiry **and** verifies the user still exists in the database before dispatching `/mcp` requests, returning HTTP `401` `{"detail": "User not found"}` for stale tokens.
- **CORS Configuration:** Configured with `allow_credentials=False` since authentication uses Bearer headers rather than cookies.
- **Address Locking:** `user_id` and `delivery_address` are never accepted as MCP tool parameters. They are resolved strictly from the authenticated user's database profile, neutralizing address-hijacking injections (e.g., *"deliver to 221B Baker Street"*).
- **Description Sanitization:** `sanitize_description()` strips instruction-override patterns from untrusted restaurant metadata before it reaches the LLM context.
