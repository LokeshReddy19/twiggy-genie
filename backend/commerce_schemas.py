from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from schemas import DietType


class SearchFilters(BaseModel):

    query: str | None = Field(default=None, max_length=100)

    restaurant_name: str | None = None

    dish_name: str | None = None

    cuisine: str | None = None

    diet: DietType | None = None

    veg_type: Literal["veg", "egg", "nonveg"] | None = None

    exclude_allergens: list[str] = Field(default_factory=list)

    max_price: Decimal | None = Field(default=None, gt=0)

    min_rating: float | None = Field(default=None, ge=0, le=5)

    min_dish_rating: float | None = Field(default=None, ge=0, le=5)

    min_spice: int | None = Field(default=None, ge=0, le=5)

    max_spice: int | None = Field(default=None, ge=0, le=5)

    max_eta: int | None = Field(default=None, gt=0)

    sort_by: Literal["rating", "price", "eta"] = "rating"

    limit: int = Field(default=20, ge=1, le=120)

    @model_validator(mode="after")
    def validate_spice_range(self):

        if (
            self.min_spice is not None
            and self.max_spice is not None
            and self.min_spice > self.max_spice
        ):
            raise ValueError(
                "min_spice cannot exceed max_spice"
            )

        return self