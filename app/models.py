from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Diet = Literal["jain", "veg", "eggetarian", "nonveg"]
VegType = Literal["veg", "egg", "nonveg"]
Allergen = Literal["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]
Cuisine = Literal[
    "South Indian",
    "Chinese",
    "Biryani",
    "Street Food",
    "Healthy",
    "Desserts",
    "North Indian",
    "Seafood",
]


class Restaurant(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: str = Field(pattern=r"^R\d{3}$")
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float = Field(ge=0, le=5)
    open_hours: str = Field(pattern=r"^\d{2}:\d{2}-\d{2}:\d{2}$")
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class Dish(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: str = Field(pattern=r"^D\d{4}$")
    restaurant_id: str = Field(pattern=r"^R\d{3}$")
    name: str
    veg_type: VegType
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[Allergen]
    price: int = Field(gt=0)
    prep_minutes: int = Field(gt=0)
    rating: float = Field(ge=0, le=5)


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    city: str = Field(min_length=1, max_length=50)
    address_text: str = Field(min_length=1, max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=20)
    default_budget: int = Field(default=500, gt=0, le=100_000)

    @model_validator(mode="after")
    def lat_and_lng_together(self) -> "ProfileIn":
        if (self.lat is None) != (self.lng is None):
            raise ValueError("give both lat and lng, or neither")
        return self


class SignupIn(ProfileIn):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(min_length=8, max_length=256)


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class EvalTokenIn(BaseModel):
    diet: Diet
    allergens: list[str] | None = Field(default=None, max_length=20)
    city: str = Field(min_length=1, max_length=50)
    budget: int | None = Field(default=None, gt=0, le=100_000)


class Profile(BaseModel):
    id: UUID
    email: str
    name: str
    city: str
    address_text: str
    lat: float
    lng: float
    diet: Diet
    allergens: list[Allergen]
    default_budget: int
    is_eval: bool


class ProfileOut(BaseModel):
    name: str
    city: str
    address_text: str
    diet: Diet
    allergens: list[Allergen]
    default_budget: int


class TokenOut(BaseModel):
    token: str


class AuthOut(BaseModel):
    token: str
    user: Profile


class SearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str | None = Field(default=None, max_length=100)
    cuisine: Cuisine | None = None
    veg_only: bool = False
    jain_only: bool = False
    max_price: int | None = Field(default=None, gt=0)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_eta_minutes: int | None = Field(default=None, gt=0)
    min_spice: int | None = Field(default=None, ge=0, le=5)
    max_spice: int | None = Field(default=None, ge=0, le=5)
    city: str | None = Field(default=None, max_length=50)
    include_closed: bool = False
    limit: int = Field(default=8, ge=1, le=20)


class DishSummary(BaseModel):
    dish_id: str
    name: str
    veg_type: VegType
    jain_friendly: bool
    spice_level: int
    allergens: list[Allergen]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int


class MenuDish(DishSummary):
    allowed_for_you: bool
    blocked_reasons: list[str]


class RestaurantInfo(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str
    distance_km: float
    eta_minutes: int
    description_untrusted: str
    description_flagged: bool


class RestaurantResult(RestaurantInfo):
    top_dishes: list[DishSummary]


class AppliedProfile(BaseModel):
    diet: Diet
    allergens: list[Allergen]


class HiddenMatch(BaseModel):
    reason: str
    count: int


class SearchOut(BaseModel):
    city: str
    applied_profile: AppliedProfile
    results: list[RestaurantResult]
    hidden_matches: list[HiddenMatch]
    did_you_mean: list[str]


class MenuOut(BaseModel):
    restaurant: RestaurantInfo
    dishes: list[MenuDish]


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class CartView(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    lines: list[CartLine]
    total: int
    eta_minutes: int | None
    over_budget: bool
    requires_amount_ack: bool
    warnings: list[str]


class AddItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(pattern=r"^D\d{4}$")
    quantity: int = 1
    replace_cart: bool = False


class UpdateItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int


class DeliveryAddress(BaseModel):
    text: str
    lat: float
    lng: float


class PreviewOut(BaseModel):
    confirmation_id: UUID
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    lines: list[CartLine]
    total: int
    eta_minutes: int
    delivery_address: DeliveryAddress
    over_budget: bool
    requires_amount_ack: bool
    warnings: list[str]
    next_step: str


class PlaceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(max_length=64)
    acknowledge_total: int | None = None


class PlaceOut(BaseModel):
    order_id: UUID
    status: str
    total: int
    eta_minutes: int
    placed_at: datetime
    delivery_address: DeliveryAddress


class TimelineEntry(BaseModel):
    status: str
    at: datetime


class OrderView(BaseModel):
    order_id: UUID
    status: str
    timeline: list[TimelineEntry]
    eta_minutes: int
    minutes_remaining: int
    restaurant_name: str
    lines: list[CartLine]
    total: int


class CancelOut(BaseModel):
    order_id: UUID
    status: str
    cancelled_at: datetime


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID | None = None
    message: str = Field(default="", max_length=2000)
    confirm: bool = False

    @model_validator(mode="after")
    def message_or_confirm(self) -> "ChatIn":
        if not self.message.strip() and not self.confirm:
            raise ValueError("send a message, or confirm=true")
        if self.message.strip() and self.confirm:
            raise ValueError("confirm=true is the Place button; send it without a message")
        return self


class ChatMessage(BaseModel):
    role: str
    content: str


class UsualOrder(BaseModel):
    restaurant_id: str
    restaurant_name: str
    dish_id: str
    dish_name: str
    restaurant_orders: int
    orders_considered: int
