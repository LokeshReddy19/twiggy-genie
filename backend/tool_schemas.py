"""Structured success payloads published by FastMCP at tools/list."""
from typing import Literal
from pydantic import BaseModel, Field


class Dish(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    cuisine: str
    city: str
    restaurant_rating: float
    dish_rating: float
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: float
    prep_minutes: int
    distance_km: float
    delivery_eta: int


class Restaurant(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float
    distance_km: float
    min_price: float
    min_eta: int
    matching_dish_count: int
    matching_dishes: list[Dish]


class SearchResult(BaseModel):
    total_restaurants: int
    restaurants: list[Restaurant]


class Menu(BaseModel):
    restaurant_id: str
    restaurant_name: str
    cuisine: str
    rating: float
    is_open: bool
    total_dishes: int
    menu: list[Dish]


class Item(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    quantity: int
    unit_price: float
    subtotal: float
    veg_type: str
    allergens: list[str]
    delivery_eta: int


class Basket(BaseModel):
    items: list[Item]
    total_amount: float
    delivery_eta: int


class Cart(Basket):
    cart_id: str | None
    cart_version: int
    total_quantity: int
    budget_limit: float
    remaining_budget: float
    requires_extra_confirmation: bool
    constraints: dict


class Address(BaseModel):
    address: str
    city: str
    lat: float
    lng: float


class Preview(Basket):
    message: str
    confirmation_id: str
    expires_at: str
    expires_in_seconds: int
    delivery_address: Address
    requires_extra_confirmation: bool
    order_placed: Literal[False]


def optional():
    return Field(default=None, exclude_if=lambda v: v is None)


class Checkout(Basket):
    message: str
    order_placed: bool
    order_id: str | None = optional()
    status: str | None = optional()
    confirmation_id: str | None = optional()
    requires_extra_confirmation: bool | None = optional()
    approval_stage: int | None = optional()
    delivery_address: Address | None = optional()
    expires_at: str | None = optional()


class Transition(BaseModel):
    status: str
    at: str


class Order(Basket):
    order_id: str
    status: str
    created_at: str
    cancelled_at: str | None


class Tracking(Order):
    delivery_address: Address
    can_cancel: bool
    status_history: list[Transition]


class Cancellation(BaseModel):
    message: str
    order_id: str
    status: Literal["CANCELLED"]
    cancelled_at: str


class History(BaseModel):
    total_orders: int
    orders: list[Order]
