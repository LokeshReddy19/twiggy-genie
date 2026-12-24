from uuid import uuid4
import json

from fastapi.encoders import jsonable_encoder


def sse_event(event: str, data: dict) -> str:
    payload = json.dumps(
        jsonable_encoder(data),
        ensure_ascii=False
    )

    return f"event: {event}\ndata: {payload}\n\n"


SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "X-Accel-Buffering": "no"
}


async def silent_emit(event: str, data: dict):
    pass

async def traced_tool(execute, session, name, arguments, emit, trace, call_id=None):
    call = {"call_id": call_id or str(uuid4()), "tool": name}
    await emit("tool_start", call.copy())
    try:
        result = await execute(session, name, arguments)
    except Exception:
        await emit("tool_end", {**call, "success": False})
        raise
    call["success"] = "error" not in result
    evidence = call.copy()
    # Never log checkout secrets, profile details or arbitrary provider payloads.
    evidence["arguments"] = {key: value for key, value in arguments.items()
                             if key in {"dish_id", "old_dish_id", "quantity", "restaurant_id",
                                        "budget_limit", "max_price", "max_eta", "min_spice", "max_spice",
                                        "diet", "exclude_allergens"}}
    if name == "search_restaurants" and call["success"]:
        evidence["restaurant_ids"] = [r["restaurant_id"] for r in result["restaurants"]]
    if name == "get_menu" and call["success"]:
        evidence["restaurant_ids"] = [result["restaurant_id"]]
    if name in {"add_to_cart", "update_cart_item", "swap_cart_item", "remove_from_cart",
                "clear_cart", "preview_order", "place_order"} and call["success"]:
        evidence["snapshot"] = {k: result[k] for k in ("total_amount", "delivery_eta") if k in result}
        evidence["snapshot"]["items"] = [
            {k: item[k] for k in ("dish_id", "quantity", "delivery_eta") if k in item}
            for item in result.get("items", [])
        ]
    trace.append(evidence)
    await emit("tool_end", call)
    return result
