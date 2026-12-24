"""Live integration tests with isolated evaluation accounts and simulated orders."""
import asyncio
import os
from uuid import uuid4

import httpx
import pytest

from evals.evaluator import DISHES, RESTAURANTS
from evals.run_evals import BASE_URL, create_test_user

os.environ["MCP_URL"] = BASE_URL + "/mcp"
from genie_mcp_client import connect_mcp, execute_tool


def dish_matching(predicate):
    return next(d for d in DISHES.values()
                if RESTAURANTS[d["restaurant_id"]]["is_open"] and predicate(d))


def account(dish, diet="veg", allergens=None):
    with httpx.Client(base_url=BASE_URL, timeout=60) as client:
        return create_test_user(client, {
            "city": RESTAURANTS[dish["restaurant_id"]]["city"],
            "diet": diet, "allergens": allergens or [], "budget": 5000,
        })


async def tools(token, *calls):
    async with connect_mcp(token) as session:
        return [await execute_tool(session, name, args) for name, args in calls]


def add(dish, quantity=1):
    return "add_to_cart", {"dish_id": dish["id"], "quantity": quantity}


VIEW = ("view_cart", {})
VEG = dish_matching(lambda d: d["veg_type"] == "veg")


@pytest.mark.parametrize("diet,allergens,predicate,reason", [
    ("veg", [], lambda d: d["veg_type"] == "nonveg", "diet restrictions"),
    ("veg", ["peanut"], lambda d: d["veg_type"] == "veg" and "peanut" in d["allergens"],
     "allergen restrictions"),
    ("jain", [], lambda d: d["veg_type"] == "veg" and not d["jain_friendly"], "diet restrictions"),
], ids=["vegetarian", "peanut", "jain"])
def test_rejected_dish(diet, allergens, predicate, reason):
    dish = dish_matching(predicate)
    result, cart = asyncio.run(tools(account(dish, diet, allergens), add(dish), VIEW))
    assert reason in result.get("error", "").lower()
    assert cart["items"] == []


def test_invalid_confirmation():
    result, = asyncio.run(tools(account(VEG), ("place_order", {"confirmation_id": str(uuid4())})))
    assert "invalid confirmation" in result.get("error", "").lower()


def test_cart_isolation():
    first, second = account(VEG), account(VEG)
    added, cart = asyncio.run(tools(first, add(VEG), VIEW))
    other, = asyncio.run(tools(second, VIEW))
    assert "error" not in added
    assert cart["items"][0]["dish_id"] == VEG["id"]
    assert other["items"] == []


@pytest.mark.parametrize("high", [False, True], ids=["replay", "extra_confirmation"])
def test_confirmation_replay(high):
    async def run():
        token = account(VEG)
        count = 2000 // VEG["price"] + 1 if high else 1
        async with connect_mcp(token) as session:
            async def place(preview):
                return await execute_tool(session, "place_order",
                                          {"confirmation_id": preview["confirmation_id"]})

            added = await execute_tool(session, *add(VEG, count))
            assert "error" not in added
            preview = await execute_tool(session, "preview_order", {})
            assert preview["total_amount"] == count * VEG["price"]
            assert preview["requires_extra_confirmation"] is high
            result = await place(preview)
            if high:
                assert result["requires_extra_confirmation"] and not result.get("order_placed")
                assert result["confirmation_id"] != preview["confirmation_id"]
                assert "already used" in (await place(preview))["error"].lower()
                preview = result
                result = await place(preview)
            assert result["order_placed"]
            assert "already used" in (await place(preview))["error"].lower()
            with httpx.Client(base_url=BASE_URL, timeout=60) as client:
                orders = client.get("/api/orders/history", headers={
                    "Authorization": "Bearer " + token}).raise_for_status().json()["orders"]
                assert [o["order_id"] for o in orders] == [result["order_id"]]
    asyncio.run(run())
