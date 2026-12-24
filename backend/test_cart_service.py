import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import HTTPException
from pydantic import ValidationError

from cart_schemas import AddToCartRequest
from cart_service import merge_constraints, validate_cart


class CartServiceTests(unittest.TestCase):

    def test_merge_constraints_keeps_strictest_values(self):
        profile = SimpleNamespace(budget=Decimal("500.00"))
        cart = SimpleNamespace(
            budget_limit=None,
            constraints={
                "diets": ["veg"],
                "exclude_allergens": ["peanuts"],
                "max_eta": 35
            }
        )
        request = AddToCartRequest(
            dish_id="D0001",
            budget_limit=300,
            diet="jain",
            exclude_allergens=["dairy"],
            max_eta=45
        )

        merge_constraints(cart, profile, request)

        self.assertEqual(cart.budget_limit, Decimal("300"))
        self.assertEqual(
            cart.constraints,
            {
                "diets": ["jain", "veg"],
                "exclude_allergens": ["milk", "peanut"],
                "max_eta": 35
            }
        )

        stricter_request = AddToCartRequest(
            dish_id="D0002",
            budget_limit=400,
            max_eta=20
        )
        merge_constraints(cart, profile, stricter_request)

        self.assertEqual(cart.budget_limit, Decimal("300"))
        self.assertEqual(cart.constraints["max_eta"], 20)

    def test_budget_violation_rejects_cart_total(self):
        profile = SimpleNamespace(
            budget=Decimal("500.00"),
            allergens=[],
            diet="veg",
            city="Hyderabad",
            lat=17.3850,
            lng=78.4867
        )
        cart = SimpleNamespace(
            id="cart-1",
            budget_limit=None,
            constraints={}
        )
        cart_item = SimpleNamespace(quantity=3)
        dish = SimpleNamespace(
            name="Paneer Biryani",
            price=Decimal("200.00"),
            prep_minutes=20,
            allergens=[],
            veg_type="veg",
            jain_friendly=False
        )
        restaurant = SimpleNamespace(
            name="Open Restaurant",
            city="Hyderabad",
            is_open=True,
            lat=17.3850,
            lng=78.4867
        )
        db = Mock()
        db.execute.return_value.all.return_value = [
            (cart_item, dish, restaurant)
        ]

        with self.assertRaises(HTTPException) as raised:
            validate_cart(db, cart, profile)

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(
            raised.exception.detail,
            {
                "message": "Cart budget exceeded",
                "total": 600.0,
                "budget": 500.0,
                "exceeded_by": 100.0
            }
        )

    def test_diet_and_allergen_violations_are_rejected(self):
        profile = SimpleNamespace(
            budget=Decimal("500.00"),
            allergens=["peanuts"],
            diet="jain",
            city="Hyderabad",
            lat=17.3850,
            lng=78.4867
        )
        cart = SimpleNamespace(
            id="cart-1",
            budget_limit=None,
            constraints={}
        )
        restaurant = SimpleNamespace(
            name="Open Restaurant",
            city="Hyderabad",
            is_open=True,
            lat=17.3850,
            lng=78.4867
        )
        db = Mock()
        dish = SimpleNamespace(
            name="Paneer Biryani",
            price=Decimal("200.00"),
            prep_minutes=20,
            allergens=["peanuts"],
            veg_type="veg",
            jain_friendly=False
        )
        db.execute.return_value.all.return_value = [
            (SimpleNamespace(quantity=1), dish, restaurant)
        ]

        with self.assertRaises(HTTPException) as raised:
            validate_cart(db, cart, profile)

        self.assertEqual(raised.exception.status_code, 400)
        self.assertIn("diet restrictions", raised.exception.detail)

        dish.jain_friendly = True

        with self.assertRaises(HTTPException) as raised:
            validate_cart(db, cart, profile)

        self.assertEqual(raised.exception.status_code, 400)
        self.assertIn("allergen restrictions", raised.exception.detail)

    def test_closed_restaurant_rejects_cart(self):
        profile = SimpleNamespace(
            budget=Decimal("500.00"),
            allergens=[],
            diet="veg",
            city="Hyderabad",
            lat=17.3850,
            lng=78.4867
        )
        cart = SimpleNamespace(
            id="cart-1",
            budget_limit=None,
            constraints={}
        )
        dish = SimpleNamespace(
            name="Paneer Biryani",
            price=Decimal("200.00"),
            prep_minutes=20,
            allergens=[],
            veg_type="veg",
            jain_friendly=False
        )
        restaurant = SimpleNamespace(
            name="Closed Restaurant",
            city="Hyderabad",
            is_open=False,
            lat=17.3850,
            lng=78.4867
        )
        db = Mock()
        db.execute.return_value.all.return_value = [
            (SimpleNamespace(quantity=1), dish, restaurant)
        ]

        with self.assertRaises(HTTPException) as raised:
            validate_cart(db, cart, profile)

        self.assertEqual(raised.exception.status_code, 409)
        self.assertEqual(raised.exception.detail, "Closed Restaurant is closed")

    def test_add_quantity_is_capped(self):
        with self.assertRaises(ValidationError):
            AddToCartRequest(
                dish_id="D0001",
                quantity=101
            )


if __name__ == "__main__":
    unittest.main()
