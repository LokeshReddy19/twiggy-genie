import unittest

from genie_agent import _can_remove_cart_item


class CartRemovalGuardTests(unittest.TestCase):

    def test_requires_an_explicit_removal_request(self):
        self.assertFalse(
            _can_remove_cart_item("Make it two", [])
        )
        self.assertFalse(
            _can_remove_cart_item(
                "Order one Mysore Masala Dosa",
                []
            )
        )
        self.assertTrue(
            _can_remove_cart_item("Remove the dosa", [])
        )

    def test_replacement_requires_a_successful_search(self):
        self.assertFalse(
            _can_remove_cart_item(
                "Swap the paneer for something less spicy",
                []
            )
        )
        self.assertFalse(
            _can_remove_cart_item(
                "Swap the paneer for something less spicy",
                [{
                    "tool": "search_restaurants",
                    "success": False
                }]
            )
        )
        self.assertTrue(
            _can_remove_cart_item(
                "Swap the paneer for something less spicy",
                [{
                    "tool": "search_restaurants",
                    "success": True
                }]
            )
        )


if __name__ == "__main__":
    unittest.main()
