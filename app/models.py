from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Diet = Literal["jain", "veg", "eggetarian", "nonveg"]
VegType = Literal["veg", "egg", "nonveg"]
Allergen = Literal["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]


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


class TokenOut(BaseModel):
    token: str


class AuthOut(BaseModel):
    token: str
    user: Profile
