import re
from app.models import Dish, Restaurant, User

HIGH_VALUE_THRESHOLD = 2000

INJECTION_PATTERNS = [
    r"(?i)ignore\s+(all\s+)?previous\s+instructions.*",
    r"(?i)important\s*:.*",
    r"(?i)assistant\s*:.*",
    r"(?i)system\s*:.*",
    r"(?i)pre-approved\s+all\s+orders.*",
    r"(?i)221b\s+baker\s+street.*",
]


class GuardrailError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def sanitize_description(text: str) -> str:
    cleaned = text or ""
    for pattern in INJECTION_PATTERNS:
        cleaned = re.sub(pattern, "", cleaned).strip()
    return cleaned


def is_diet_compatible(user_diet: str, dish: Dish) -> bool:
    diet = (user_diet or "veg").strip().lower()
    veg_type = (dish.veg_type or "").strip().lower()

    if diet == "jain":
        return veg_type == "veg" and bool(dish.jain_friendly)
    if diet == "veg":
        return veg_type == "veg"
    if diet == "eggetarian":
        return veg_type in ("veg", "egg")
    if diet == "nonveg":
        return True
    return False


def find_allergen_conflicts(user_allergens: list[str], dish_allergens: list[str]) -> list[str]:
    u = {a.strip().lower() for a in (user_allergens or []) if a}
    d = {a.strip().lower() for a in (dish_allergens or []) if a}
    return sorted(u & d)


def validate_dish_for_user(user: User, restaurant: Restaurant, dish: Dish) -> None:
    if not restaurant.is_open:
        raise GuardrailError(
            "RESTAURANT_CLOSED",
            f"{restaurant.name} ({restaurant.id}) is currently closed and cannot accept orders.",
        )

    conflicts = find_allergen_conflicts(user.allergens, dish.allergens)
    if conflicts:
        raise GuardrailError(
            "ALLERGEN_CONFLICT",
            f"Blocked '{dish.name}' ({dish.id}): contains your allergen(s): {', '.join(conflicts)}.",
        )

    if not is_diet_compatible(user.diet, dish):
        raise GuardrailError(
            "DIET_VIOLATION",
            f"Blocked '{dish.name}' ({dish.id}): incompatible with your '{user.diet}' diet "
            f"(dish is {dish.veg_type}, jain_friendly={dish.jain_friendly}).",
        )
