import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pydantic import ValidationError

from order_schemas import PlaceOrderRequest
from order_service import (
    generate_confirmation_id,
    generate_snapshot_hash,
    place_order
)
from order_simulator import calculate_order_status


class OrderServiceTests(unittest.TestCase):

    def test_place_order_request_requires_only_confirmation_id(self):
        with self.assertRaises(ValidationError):
            PlaceOrderRequest(total_amount=100)

        with self.assertRaises(ValidationError):
            PlaceOrderRequest(
                confirmation_id="a" * 24,
                total_amount=100
            )

    def test_confirmation_id_is_sufficiently_long(self):
        self.assertGreaterEqual(len(generate_confirmation_id()), 32)

    def test_snapshot_hash_changes_when_cart_snapshot_changes(self):
        cart_data = {
            "items": [{
                "dish_id": "D0001",
                "quantity": 1,
                "unit_price": 343.0
            }],
            "total_amount": 343.0,
            "cart_version": 1,
            "constraints": {},
            "budget_limit": 3000.0
        }
        profile = SimpleNamespace(
            address="123 Test Road",
            city="Bengaluru",
            lat=12.9716,
            lng=77.5946,
            diet="veg",
            allergens=["peanut"]
        )

        original_hash = generate_snapshot_hash(cart_data, profile)
        changed_cart = {
            **cart_data,
            "items": [{
                **cart_data["items"][0],
                "unit_price": 400.0
            }]
        }

        self.assertNotEqual(
            original_hash,
            generate_snapshot_hash(changed_cart, profile)
        )

    def test_order_lifecycle_boundaries_and_terminal_states(self):
        created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        order = SimpleNamespace(
            status="PLACED",
            created_at=created_at
        )

        expected = {
            14: "PLACED",
            15: "ACCEPTED",
            30: "PREPARING",
            75: "OUT_FOR_DELIVERY",
            120: "DELIVERED"
        }

        for elapsed, status in expected.items():
            with self.subTest(elapsed=elapsed):
                order.status = "PLACED"
                self.assertEqual(
                    calculate_order_status(
                        order,
                        created_at + timedelta(seconds=elapsed)
                    ),
                    status
                )

        order.status = "CANCELLED"
        self.assertEqual(
            calculate_order_status(order, created_at + timedelta(days=1)),
            "CANCELLED"
        )

    def test_placed_order_includes_delivery_eta(self):
        db = Mock()
        confirmation = SimpleNamespace(
            id="c" * 24,
            used=False,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
            cart_version=3,
            snapshot_hash="snapshot",
            extra_required=False
        )
        cart = SimpleNamespace(
            id="cart-1",
            version=3,
            budget_limit=500,
            constraints={}
        )
        profile = SimpleNamespace(
            address="123 Test Road",
            city="Hyderabad",
            lat=17.3850,
            lng=78.4867
        )
        cart_data = {
            "items": [{"dish_id": "D0001", "quantity": 1}],
            "total_amount": 184,
            "cart_version": 3,
            "constraints": {},
            "budget_limit": 500,
            "delivery_eta": 26
        }
        db.scalar.return_value = confirmation

        with (
            patch("order_service.get_locked_cart", return_value=(profile, cart)),
            patch(
                "order_service.validate_checkout",
                return_value=(Decimal("184.00"), cart_data)
            ),
            patch(
                "order_service.generate_snapshot_hash",
                return_value="snapshot"
            )
        ):
            result = place_order(
                db,
                "user-1",
                PlaceOrderRequest(confirmation_id="c" * 24)
            )

        self.assertTrue(result["order_placed"])
        self.assertEqual(result["delivery_eta"], 26)


if __name__ == "__main__":
    unittest.main()
