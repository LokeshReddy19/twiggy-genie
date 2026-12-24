from decimal import Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    field_validator,
    model_validator
)


CITY_COORDINATES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567)
}


DietType = Literal[
    "veg",
    "nonveg",
    "jain",
    "eggetarian"
]


def normalize_allergens(values):

    aliases = {
        "peanuts": "peanut",
        "groundnut": "peanut",
        "groundnuts": "peanut",
        "tree_nuts": "tree_nut",
        "treenut": "tree_nut",
        "dairy": "milk",
        "eggs": "egg", "soya": "soy", "soybean": "soy",
        "prawn": "shellfish", "prawns": "shellfish", "shrimp": "shellfish",
        "tree_nut": "tree_nut", "treenuts": "tree_nut",
        "moongfali": "peanut", "मूंगफली": "peanut", "doodh": "milk", "दूध": "milk"
    }

    result = set()

    for value in values:

        value = value.strip().lower()
        value = value.replace(" ", "_").replace("-", "_")

        if value:
            result.add(aliases.get(value, value))

    return sorted(result)


class Preferences(BaseModel, extra="forbid"):

    city: str

    diet: DietType = "veg"

    allergens: list[str] = Field(default_factory=list)

    budget: Decimal = Field(
        default=500,
        gt=0,
        max_digits=10,
        decimal_places=2
    )

    @field_validator("city")
    @classmethod
    def validate_city(cls, value):

        value = value.strip().title()

        if value == "Bangalore":
            value = "Bengaluru"

        if value not in CITY_COORDINATES:
            raise ValueError("Unsupported city")

        return value

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, values):

        return normalize_allergens(values)


class ProfileInput(Preferences):

    address: str = Field(min_length=3, max_length=1000)

    lat: float | None = Field(default=None, ge=-90, le=90)

    lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("address")
    @classmethod
    def valid_address(cls, value):
        if len(value.strip()) < 3:
            raise ValueError("A delivery address is required")
        return value.strip()

    @model_validator(mode="after")
    def validate_coordinates(self):

        if (self.lat is None) != (self.lng is None):
            raise ValueError(
                "Provide both latitude and longitude or neither"
            )

        return self


class SignupRequest(BaseModel, extra="forbid"):

    name: str = Field(min_length=2, max_length=100)

    email: EmailStr

    password: str = Field(min_length=8, max_length=128)

    profile: ProfileInput


class LoginRequest(BaseModel, extra="forbid"):

    email: EmailStr

    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):

    token: str

    token_type: str = "bearer"


class EvalTokenRequest(Preferences):

    pass


class EvalTokenResponse(BaseModel):

    token: str