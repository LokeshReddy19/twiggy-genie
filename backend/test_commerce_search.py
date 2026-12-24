import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

from commerce_schemas import SearchFilters
from commerce_service import find_matching_dishes


class CommerceSearchTests(unittest.TestCase):

    def setUp(self):
        profile = SimpleNamespace(
            city="Bengaluru",
            budget=Decimal("1000.00"),
            diet="veg",
            allergens=[],
            lat=12.9716,
            lng=77.5946
        )
        dish = SimpleNamespace(
            id="D0001",
            name="Mysore Masala Dosa",
            price=Decimal("343.00"),
            rating=4.5,
            veg_type="veg",
            jain_friendly=True,
            allergens=[],
            spice_level=2,
            prep_minutes=15
        )
        restaurant = SimpleNamespace(
            id="R001",
            name="Dosa Palace",
            cuisine="South Indian",
            city="Bengaluru",
            is_open=True,
            rating=4.6,
            lat=12.9716,
            lng=77.5946
        )
        self.db = Mock()
        self.db.get.return_value = profile
        self.db.execute.return_value.all.return_value = [
            (dish, restaurant)
        ]

    def test_query_matches_restaurant_or_dish_name_case_insensitively(self):
        for query in ("MASALA", "palace"):
            with self.subTest(query=query):
                matches = find_matching_dishes(
                    self.db,
                    "user-1",
                    SearchFilters(query=query)
                )
                self.assertEqual(len(matches), 1)

        no_matches = find_matching_dishes(
            self.db,
            "user-1",
            SearchFilters(query="biryani")
        )
        self.assertEqual(no_matches, [])


if __name__ == "__main__":
    unittest.main()
