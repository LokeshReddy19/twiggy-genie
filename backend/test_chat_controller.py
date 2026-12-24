import unittest
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

from chat_controller import process_chat
from chat_schemas import ChatRequest


class ChatQuantityEditTests(unittest.IsolatedAsyncioTestCase):

    async def test_make_it_two_updates_existing_item_and_previews_order(self):
        session = object()
        conversation = {
            "session_id": "session-1",
            "state": {
                "constraints": {
                    "budget_limit": 500,
                    "diet": "veg",
                    "exclude_allergens": ["peanut"],
                    "max_eta": 30
                }
            },
            "history": []
        }

        @asynccontextmanager
        async def fake_connect(_token):
            yield session

        async def fake_execute_tool(_session, name, arguments):
            if name == "view_cart":
                return {
                    "items": [{
                        "dish_id": "D0001",
                        "quantity": 1
                    }]
                }
            if name == "update_cart_item":
                self.assertEqual(arguments["dish_id"], "D0001")
                self.assertEqual(arguments["quantity"], 2)
                return {"total_amount": 368}
            if name == "preview_order":
                return {
                    "confirmation_id": "confirmation-1234567890",
                    "total_amount": 368,
                    "delivery_eta": 26,
                    "items": [{
                        "dish_id": "D0001",
                        "dish_name": "Idli Sambar",
                        "quantity": 2,
                        "subtotal": 368
                    }]
                }
            self.fail(f"Unexpected tool call: {name}")

        with (
            patch("chat_controller.load_conversation", return_value=conversation),
            patch("chat_controller.save_conversation"),
            patch("chat_controller.connect_mcp", fake_connect),
            patch("chat_controller.execute_tool", side_effect=fake_execute_tool),
            patch("chat_controller.run_genie_agent", new_callable=AsyncMock) as agent
        ):
            result = await process_chat(
                "user-1",
                "token",
                ChatRequest(
                    message="Make it two",
                    session_id="session-1"
                )
            )

        self.assertEqual(
            [call["tool"] for call in result["tool_calls"]],
            ["view_cart", "update_cart_item", "preview_order"]
        )
        self.assertEqual(result["preview"]["total_amount"], 368)
        self.assertTrue(result["awaiting_confirmation"])
        self.assertIn("pending_confirmation", conversation["state"])
        agent.assert_not_awaited()

    async def test_make_it_two_without_cart_asks_what_to_order(self):
        session = object()

        @asynccontextmanager
        async def fake_connect(_token):
            yield session

        conversation = {
            "session_id": "session-2",
            "state": {},
            "history": []
        }

        with (
            patch("chat_controller.load_conversation", return_value=conversation),
            patch("chat_controller.save_conversation"),
            patch("chat_controller.connect_mcp", fake_connect),
            patch(
                "chat_controller.execute_tool",
                new=AsyncMock(return_value={"items": []})
            ) as execute_tool,
            patch("chat_controller.run_genie_agent", new_callable=AsyncMock) as agent
        ):
            result = await process_chat(
                "user-1",
                "token",
                ChatRequest(
                    message="Make it two",
                    session_id="session-2"
                )
            )

        self.assertEqual(execute_tool.await_count, 1)
        self.assertIn("What would you like to order?", result["answer"])
        self.assertFalse(result["awaiting_confirmation"])
        agent.assert_not_awaited()

    async def test_confirmation_returns_the_placed_order_to_the_client(self):
        session = object()
        conversation = {
            "session_id": "session-3",
            "state": {
                "pending_confirmation": "confirmation-1234567890"
            },
            "history": []
        }

        @asynccontextmanager
        async def fake_connect(_token):
            yield session

        async def fake_execute_tool(_session, name, arguments):
            self.assertEqual(name, "place_order")
            self.assertEqual(
                arguments["confirmation_id"],
                "confirmation-1234567890"
            )
            return {
                "order_placed": True,
                "order_id": "ORD-123",
                "status": "PLACED",
                "total_amount": 368,
                "delivery_eta": 26
            }

        with (
            patch("chat_controller.load_conversation", return_value=conversation),
            patch("chat_controller.save_conversation"),
            patch(
                "chat_controller.consume_pending_confirmation",
                return_value=True
            ),
            patch("chat_controller.connect_mcp", fake_connect),
            patch("chat_controller.execute_tool", side_effect=fake_execute_tool)
        ):
            result = await process_chat(
                "user-1",
                "token",
                ChatRequest(
                    message="yes",
                    session_id="session-3"
                )
            )

        self.assertEqual(result["order"]["order_id"], "ORD-123")
        self.assertEqual(result["order"]["delivery_eta"], 26)
        self.assertIn("26 minutes", result["answer"])
        self.assertFalse(result["awaiting_confirmation"])


if __name__ == "__main__":
    unittest.main()
