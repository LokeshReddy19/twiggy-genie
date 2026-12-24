"""Integration checks against a seeded development API. Creates simulated orders."""
import asyncio
import os
from pathlib import Path
import secrets
import sys

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from evals.run_evals import BASE_URL
os.environ["MCP_URL"] = BASE_URL + "/mcp"
from genie_mcp_client import connect_mcp, execute_tool


async def account(api, **overrides):
    profile = {"city": "Pune", "diet": "veg", "budget": 3000, **overrides}
    result = (await api.post("/api/eval/token", json=profile)).raise_for_status().json()
    assert set(result) == {"token"}
    return result["token"]


def headers(token):
    return {"Authorization": "Bearer " + token}


async def call(session, name, **args):
    result = await execute_tool(session, name, args)
    assert "error" not in result, name
    return result


async def denied(session, name, reason="", **args):
    result = await execute_tool(session, name, args)
    assert "error" in result and reason in result["error"].lower(), name


async def isolation(api):
    a, b = await account(api), await account(api)
    assert a != b
    for h in ({}, headers("bad"), headers(a[:-8] + "corrupted")):
        assert (await api.post("/mcp", headers=h, json={})).status_code == 401
    async with connect_mcp(a) as one, connect_mcp(b) as two:
        tools = {t.name: t for t in (await one.list_tools()).tools}
        assert len(tools) >= 8 and all(t.outputSchema.get("properties") for t in tools.values())
        print("Typed tools", sorted(tools), flush=True)
        assert not (await call(one, "view_cart"))["items"]
        assert not (await call(two, "order_history"))["orders"]
        await denied(one, "add_to_cart", dish_id="D0559", quantity=True)
        await call(one, "add_to_cart", dish_id="D0559", quantity=20)
        assert not (await call(two, "view_cart"))["items"]
        preview = await call(one, "preview_order")
        assert preview["total_amount"] == 2000 and not preview["requires_extra_confirmation"]
        assert not (await call(one, "order_history"))["orders"]
        cid = preview["confirmation_id"]
        await denied(one, "place_order")
        await denied(one, "place_order", "invalid", confirmation_id=secrets.token_urlsafe(32))
        await denied(two, "place_order", "invalid", confirmation_id=cid)
        await call(one, "update_cart_item", dish_id="D0559", quantity=19)
        await denied(one, "place_order", "changed", confirmation_id=cid)
        await call(one, "update_cart_item", dish_id="D0559", quantity=20)
        before = await call(one, "preview_order")
        async def approve():
            return await api.post("/api/orders/place", headers=headers(a),
                                  json={"confirmation_id":before["confirmation_id"]})
        pair = await asyncio.gather(approve(), approve())
        assert sorted(r.status_code for r in pair) == [200,409]
        order = next(r.json() for r in pair if r.is_success)
        oid = order["order_id"]
        await denied(two, "track_order", "not found", order_id=oid)
        await denied(two, "cancel_order", "not found", order_id=oid)
        assert (await api.get(f"/api/orders/{oid}/events", headers=headers(b))).status_code == 404
        tracked = await call(one, "track_order", order_id=oid)
        assert tracked["delivery_address"]["address"] == "Evaluation address, Pune"
        assert len((await call(one, "order_history"))["orders"]) == 1
        assert not (await call(one, "view_cart"))["items"]
        print("PASS auth, stale, concurrent checkout, INR 2000, address, SSE isolation", flush=True)
        await call(one, "add_to_cart", dish_id="D0559", quantity=21)
        p = await call(one, "preview_order")
        stage = await call(one, "place_order", confirmation_id=p["confirmation_id"])
        assert stage["approval_stage"] == 2 and not stage["order_placed"]
        assert stage["confirmation_id"] != p["confirmation_id"]
        await denied(one, "place_order", "already used", confirmation_id=p["confirmation_id"])
        await denied(two, "place_order", "invalid", confirmation_id=stage["confirmation_id"])
        second = await call(one, "place_order", confirmation_id=stage["confirmation_id"])
        cancelled = await call(one, "cancel_order", order_id=second["order_id"])
        assert cancelled["status"] == "CANCELLED"
        assert (await call(one, "track_order", order_id=second["order_id"]))["status"] == "CANCELLED"
        await denied(one, "place_order", "already used", confirmation_id=stage["confirmation_id"])
        print("PASS stage two, cancellation and replay", flush=True)
        return a, oid


async def safety(api):
    a = await account(api, city="Bengaluru", budget=500, allergens=["groundnut"])
    async with connect_mcp(a) as session:
        for dish, reason in [("D0002","diet"), ("D0159","diet"), ("D0010","allergen"),
                             ("D0301","closed"), ("D0559","city")]:
            await denied(session, "add_to_cart", reason, dish_id=dish)
        assert not (await call(session, "view_cart"))["items"]
        await denied(session, "get_menu", "closed", restaurant_id="R013")
        await denied(session, "get_menu", "city", restaurant_id="R023")
        menu = await call(session, "get_menu", restaurant_id="R001", max_price=350, min_spice=4)
        assert all(i["price"] <= 350 and i["spice_level"] >= 4 for i in menu["menu"])
        current = await call(session, "add_to_cart", dish_id="D0001", budget_limit=343)
        await denied(session, "update_cart_item", "budget", dish_id="D0001", quantity=2, budget_limit=900)
        await denied(session, "preview_order", "budget", budget_limit=300)
        await denied(session, "preview_order", "time limit", max_eta=1)
        await denied(session, "swap_cart_item", "allergen", old_dish_id="D0001", dish_id="D0010")
        assert current == await call(session, "view_cart")
        changed = await call(session, "swap_cart_item", old_dish_id="D0001", dish_id="D0013")
        assert changed["items"][0]["dish_id"] == "D0013"
        p = await call(session, "preview_order")
        profile = {"city":"Bengaluru", "address":"Updated test address","budget":500,"allergens":["groundnut"]}
        assert (await api.put("/api/profile",json=profile,headers=headers(a))).json()["cart_reset"]
        await denied(session, "place_order", confirmation_id=p["confirmation_id"])
        assert not (await call(session,"order_history"))["orders"]
    egg = await account(api, city="Bengaluru", diet="eggetarian")
    async with connect_mcp(egg) as session:
        await call(session,"add_to_cart",dish_id="D0159")
        await denied(session,"add_to_cart","diet",dish_id="D0002")
    print("PASS dietary rules, closed, city, rollback, price, ETA, swap and profile reset", flush=True)


async def chat(api):
    a, b = await account(api), await account(api)
    sid = None

    async def send(message):
        nonlocal sid
        result = (await api.post("/api/chat", headers=headers(a),
                  json={"message": message, "session_id":sid})).raise_for_status().json()
        sid = result["session_id"]
        assert "confirmation_id" not in str(result)
        return result

    async with connect_mcp(a) as session:
        await call(session, "add_to_cart", dish_id="D0559", quantity=1)
        assert (await send("Preview my current cart"))["awaiting_confirmation"]
        assert (await api.post("/api/chat", headers=headers(b),json={
            "session_id":sid,"message":"yes"})).status_code == 404
        assert not (await send("no"))["order"]
        assert not (await send("yes"))["order"]
        assert (await send("make it two"))["preview"]["total_amount"] == 200
        assert not (await send("yes but make it 21"))["order"]
        assert not (await call(session,"order_history"))["orders"]
        assert (await send("haan"))["preview"]["approval_stage"] == 2
        assert not (await call(session,"order_history"))["orders"]
        assert (await send("yes"))["order"]["order_placed"]
        assert not (await send("yes"))["order"]
        assert len((await call(session,"order_history"))["orders"]) == 1
    print("PASS chat ownership, decline, edits, exact staged approval and no replay", flush=True)


async def main():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=180) as api:
        owner, oid = await isolation(api)
        await asyncio.gather(safety(api), chat(api))
        async with api.stream("GET", f"/api/orders/{oid}/events",headers=headers(owner)) as stream:
            stream.raise_for_status()
            import json
            statuses = [json.loads(line[5:]) async for line in stream.aiter_lines() if line.startswith("data:")]
        assert statuses[-1]["status"] == "DELIVERED"
        assert [s["status"] for s in statuses[-1]["status_history"]] == [
            "PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
        assert (await api.post(f"/api/orders/{oid}/cancel",headers=headers(owner))).status_code == 409
        print("PASS live delivery, status history, late cancellation", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
