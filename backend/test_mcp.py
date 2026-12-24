import asyncio
import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
from fastapi import FastAPI, Request
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

import main
from auth import create_access_token
from database import get_db
from mcp_client import configure_commerce_app


EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order"
}

MCP_URL = "http://127.0.0.1:8000/mcp"


class FakeDatabase:

    def get(self, model, user_id):
        return SimpleNamespace(id=user_id)


class MCPTests(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        main.app.dependency_overrides[get_db] = lambda: FakeDatabase()

        self.commerce_api = FastAPI()
        self.auth_by_dish = {}
        empty = dict(items=[], total_amount=0, delivery_eta=0)
        basket = dict(**empty, cart_id=None, cart_version=0, total_quantity=0,
                      budget_limit=500, remaining_budget=500, constraints={},
                      requires_extra_confirmation=False)
        address = dict(address="Example", city="Pune", lat=18, lng=73)

        @self.commerce_api.get("/api/restaurants/search")
        async def search(request: Request):
            self.auth_by_dish[request.query_params["dish_name"]] = request.headers["authorization"]
            return {"restaurants": [], "total_restaurants": 0}

        @self.commerce_api.get(
            "/api/restaurants/{restaurant_id}/menu"
        )
        async def menu(restaurant_id: str):
            return dict(restaurant_id=restaurant_id, restaurant_name="Cafe", cuisine="Indian", rating=4, is_open=True, total_dishes=0, menu=[])

        @self.commerce_api.post("/api/cart/items")
        async def add_cart(request: Request):
            self.submitted = [await request.json()]
            return basket

        @self.commerce_api.get("/api/cart")
        async def view_cart():
            return basket

        @self.commerce_api.post("/api/orders/preview")
        async def preview_order():
            return dict(**empty, message="Approve", confirmation_id="x", expires_at="time", expires_in_seconds=60, delivery_address=address, requires_extra_confirmation=False, order_placed=False)

        @self.commerce_api.post("/api/orders/place")
        async def place_order(request: Request):
            return dict(**empty, **await request.json(), order_placed=False, message="Approve again")

        @self.commerce_api.get(
            "/api/orders/{order_id}/track"
        )
        async def track_order(order_id: str):
            return dict(**empty, order_id=order_id, status="PLACED", can_cancel=True, created_at="time", cancelled_at=None, delivery_address=address, status_history=[])

        @self.commerce_api.post(
            "/api/orders/{order_id}/cancel"
        )
        async def cancel_order(order_id: str):
            return dict(order_id=order_id, status="CANCELLED", cancelled_at="time", message="Cancelled")

        configure_commerce_app(self.commerce_api)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        configure_commerce_app(main.app)

    @asynccontextmanager
    async def _session(self, token):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app),
            headers={"Authorization": f"Bearer {token}"}
        ) as client:
            async with streamable_http_client(
                MCP_URL,
                http_client=client
            ) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session

    @staticmethod
    def _tool_data(result):
        if result.isError:
            raise AssertionError(str(result.content))

        if result.structuredContent is not None:
            return result.structuredContent

        return json.loads(result.content[0].text)

    async def _search(self, token, dish_name):
        async with self._session(token) as session:
            result = await session.call_tool(
                "search_restaurants",
                arguments={"dish_name": dish_name}
            )
            return self._tool_data(result)

    async def test_authenticated_tools_and_request_scoped_tokens(self):
        tokens = [
            create_access_token("mcp-test-user-1"),
            create_access_token("mcp-test-user-2")
        ]

        async with main.app.router.lifespan_context(main.app):
            async with self._session(tokens[0]) as session:
                tools = await session.list_tools()
                menu = self._tool_data(await session.call_tool(
                    "get_menu",
                    arguments={"restaurant_id": "R001"}
                ))
                cart = self._tool_data(await session.call_tool(
                    "add_to_cart",
                    arguments={
                        "dish_id": "D0001",
                        "quantity": 2,
                        "budget_limit": 500,
                        "diet": "veg",
                        "exclude_allergens": ["peanut"],
                        "max_eta": 35
                    }
                ))
                cart_view = self._tool_data(await session.call_tool(
                    "view_cart",
                    arguments={}
                ))
                preview = self._tool_data(await session.call_tool(
                    "preview_order",
                    arguments={}
                ))
                placed = self._tool_data(await session.call_tool(
                    "place_order",
                    arguments={"confirmation_id": "c" * 24}
                ))
                tracked = self._tool_data(await session.call_tool(
                    "track_order",
                    arguments={"order_id": "ORD-123"}
                ))
                cancelled = self._tool_data(await session.call_tool(
                    "cancel_order",
                    arguments={"order_id": "ORD-123"}
                ))

            self.assertTrue(all(t.outputSchema.get("properties") for t in tools.tools))
            self.assertEqual(cart["total_amount"], 0)
            tool_names = {tool.name for tool in tools.tools}
            self.assertTrue(EXPECTED_TOOLS.issubset(tool_names))
            self.assertEqual(menu["restaurant_id"], "R001")
            self.assertEqual(
                self.submitted,
                [{
                    "dish_id": "D0001",
                    "quantity": 2,
                    "budget_limit": 500,
                    "diet": "veg",
                    "exclude_allergens": ["peanut"],
                    "max_eta": 35
                }]
            )
            self.assertEqual(cart_view["total_amount"], 0)
            self.assertFalse(preview["order_placed"])
            self.assertEqual(
                placed["confirmation_id"],
                "c" * 24
            )
            self.assertEqual(tracked["order_id"], "ORD-123")
            self.assertEqual(cancelled["status"], "CANCELLED")

            first, second = await asyncio.gather(
                self._search(tokens[0], "dosa"),
                self._search(tokens[1], "biryani")
            )

            transport = httpx.ASGITransport(app=main.app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://127.0.0.1:8000"
            ) as client:
                untrusted_host = await client.post(
                    "/mcp",
                    json={},
                    headers={
                        "Authorization": f"Bearer {tokens[0]}",
                        "Host": "attacker.example"
                    }
                )
                untrusted_origin = await client.post(
                    "/mcp",
                    json={},
                    headers={
                        "Authorization": f"Bearer {tokens[0]}",
                        "Origin": "https://attacker.example"
                    }
                )

        self.assertEqual(untrusted_host.status_code, 421)
        self.assertEqual(untrusted_origin.status_code, 403)
        self.assertEqual(first["restaurants"], [])
        self.assertEqual(second["restaurants"], [])
        self.assertEqual(self.auth_by_dish, {
            "dosa": f"Bearer {tokens[0]}", "biryani": f"Bearer {tokens[1]}"})

    async def test_missing_and_invalid_tokens_are_rejected(self):
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://127.0.0.1:8000"
        ) as client:
            missing = await client.post("/mcp", json={})
            invalid = await client.post(
                "/mcp",
                json={},
                headers={"Authorization": "Bearer invalidtoken"}
            )

        self.assertEqual(missing.status_code, 401)
        self.assertEqual(
            missing.json(),
            {"detail": "Bearer token required"}
        )
        self.assertEqual(invalid.status_code, 401)
        self.assertEqual(
            invalid.json(),
            {"detail": "Invalid or expired token"}
        )


if __name__ == "__main__":
    unittest.main()
