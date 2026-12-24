from decimal import Decimal

from pydantic import BaseModel, Field

from schemas import DietType


class CartConstraints(BaseModel, extra="forbid"):

    budget_limit: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=10,
        decimal_places=2
    )

    diet: DietType | None = None

    exclude_allergens: list[str] = Field(default_factory=list)

    max_eta: int | None = Field(default=None, gt=0)


class AddToCartRequest(CartConstraints):

    dish_id: str = Field(pattern=r"^D[0-9]{4}$")

    quantity: int = Field(default=1, ge=1, le=100, strict=True)


class UpdateCartRequest(CartConstraints):

    quantity: int = Field(ge=1, le=100, strict=True)


class SwapCartRequest(AddToCartRequest):
    old_dish_id: str = Field(pattern=r"^D[0-9]{4}$")
    quantity: int | None = Field(default=None, ge=1, le=100, strict=True)
