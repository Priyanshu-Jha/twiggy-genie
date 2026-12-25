from typing import Literal
from pydantic import BaseModel, EmailStr, Field

DietType = Literal["veg", "jain", "eggetarian", "nonveg"]


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    name: str = "Twiggy User"
    city: str = "Bengaluru"
    address: str = "City Center"
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, ge=50)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class EvalTokenRequest(BaseModel):
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=500, ge=50)
    address: str | None = None


class TokenResponse(BaseModel):
    token: str


class ProfileResponse(BaseModel):
    id: str
    email: str
    name: str
    city: str
    address: str
    lat: float
    lng: float
    diet: DietType
    allergens: list[str]
    budget: int

    model_config = {"from_attributes": True}


class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    city: str | None = None
    address: str | None = None
    diet: DietType | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=50)


class ToolErrorOut(BaseModel):
    error: bool = True
    code: str | None = None
    message: str


class RestaurantSummaryOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    estimated_eta_minutes: int
    safe_dish_count: int


class RestaurantInfoOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    estimated_eta_minutes: int
    rating: float
    safe_for_user: bool


class MenuOut(BaseModel):
    restaurant: RestaurantInfoOut
    dishes: list[DishOut]


class CartItemOut(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    line_total: int
    veg_type: str
    jain_friendly: bool = False
    spice_level: int
    allergens: list[str]


class CartOut(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartItemOut]
    subtotal: int
    estimated_eta_minutes: int
    cart_hash: str
    notice: str | None = None


class OrderPreviewOut(BaseModel):
    confirmation_id: str
    restaurant_id: str
    restaurant_name: str
    items: list[CartItemOut]
    total_amount: int
    eta_minutes: int
    delivery_address: str
    requires_high_value_confirm: bool
    high_value_warning: str | None = None
    expires_at: str


class OrderOut(BaseModel):
    order_id: str
    restaurant_id: str
    items: list[CartItemOut]
    total_amount: int
    eta_minutes: int
    delivery_address: str
    status: str
    created_at: str
    updated_at: str
