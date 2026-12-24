import logging
from catalogue_intent import fulfill, parse_request
from fastapi import HTTPException
from preference_service import get_preference_memory, get_meal_period
from language_utils import normalize_hinglish_constraints, requires_allergy_clarification, is_hinglish
from sse_utils import silent_emit, traced_tool
import asyncio
import re

from genie_agent import run_genie_agent, sanitize_result

from genie_mcp_client import (
    connect_mcp,
    execute_tool
)

from chat_service import (
    load_conversation,
    save_conversation,
    consume_pending_confirmation
)

from agent_constraints import (
    extract_constraints,
    merge_constraints
)


logger = logging.getLogger(__name__)
from weakref import WeakValueDictionary
USER_LOCKS = WeakValueDictionary()


CONFIRMATIONS = {
    "yes",
    "confirm",
    "yes please",
    "place order",
    "yes place the order",
    "haan", "han", "हाँ", "हां", "order kar do"
}


REJECTIONS = {
    "no",
    "no thanks",
    "not now",
    "cancel preview",
    "nahi", "nahin", "नहीं", "mat karo"
}


QUANTITY_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10
}


def extract_requested_quantity(message):

    match = re.search(
        r"\bmake\s+(?:it|that|them)\s+"
        r"(one|two|three|four|five|six|seven|eight|nine|ten|\d+)\b",
        message.lower()
    )

    if not match:
        return None

    value = match.group(1)

    return QUANTITY_WORDS.get(value, int(value) if value.isdigit() else None)


async def process_chat(
    user_id,
    token,
    request,
    emit=silent_emit
):

    lock = USER_LOCKS.setdefault(
        user_id,
        asyncio.Lock()
    )

    if lock.locked():
        raise HTTPException(409, "A message is already in progress. Review the result before continuing.")
    async with lock:

        conversation = await asyncio.to_thread(
            load_conversation,
            user_id,
            request.session_id
        )

        session_id = conversation["session_id"]

        await emit("session", {"session_id": session_id})
        state = conversation["state"]

        history = conversation["history"]

        message = request.message.strip()

        normalized_message = re.sub(
            r"[.!?,।]+$",
            "",
            message.lower()
        ).strip()

        pending_confirmation = state.get(
            "pending_confirmation"
        )

        constraint_text = normalize_hinglish_constraints(message)
        unclear_allergy = requires_allergy_clarification(message)
        if state.get("awaiting_allergen"):
            # A bare ingredient can answer the previous clarification.
            answer_text = "no " + constraint_text
            if extract_constraints(answer_text).get("exclude_allergens") and not unclear_allergy:
                constraint_text = answer_text
                state.pop("awaiting_allergen", None)
            else:
                unclear_allergy = True
        requested_quantity = extract_requested_quantity(
            normalized_message
        )

        plan = parse_request(message)
        tool_calls = []

        async def run_tool(session, name, arguments):
            return await traced_tool(
                execute_tool, session, name, arguments, emit, tool_calls
            )


        preview = None

        order = None

        usage = {}
        route = "controller"

        # ---------------- USER CONFIRMATION ----------------

        if normalized_message in CONFIRMATIONS:

            if not pending_confirmation:

                answer = (
                    "There is no pending order. "
                    "Please review a cart preview first."
                )

            else:

                consumed = await asyncio.to_thread(
                    consume_pending_confirmation,
                    user_id,
                    session_id,
                    pending_confirmation
                )

                state.pop(
                    "pending_confirmation",
                    None
                )

                if not consumed:

                    answer = (
                        "Confirmation is no longer active. "
                        "Please preview the order again."
                    )

                else:

                    async with connect_mcp(token) as session:

                        result = await run_tool(
                            session,
                            "place_order",
                            {
                                "confirmation_id":
                                    pending_confirmation
                            }
                        )


                    if "error" in result:

                        answer = (
                            "Order could not be placed. "
                            f"{result['error']}"
                        )

                    elif result.get("order_placed"):

                        order = result

                        state.pop("constraints", None)

                        answer = (
                            "Order placed successfully! "
                            f"Order ID: {result['order_id']}. "
                            f"Estimated delivery: "
                            f"{result['delivery_eta']} minutes."
                        )

                    elif result.get("confirmation_id"):

                        # Second confirmation for high value order
                        state["pending_confirmation"] = (
                            result["confirmation_id"]
                        )

                        preview = result

                        answer = (
                            f"Your order total is "
                            f"₹{result['total_amount']:.2f}. "
                            "It exceeds ₹2000. "
                            "Please confirm again."
                        )

                    else:

                        answer = (
                            "Order not placed. "
                            "Please generate a new preview."
                        )

        # ---------------- USER REJECTION ----------------

        elif normalized_message in REJECTIONS:

            if pending_confirmation:

                await asyncio.to_thread(
                    consume_pending_confirmation,
                    user_id,
                    session_id,
                    pending_confirmation
                )

            state.pop(
                "pending_confirmation",
                None
            )

            answer = (
                "Okay. No order has been placed. "
                "Your cart is still available."
            )

        # ---------------- EXPLICIT QUANTITY EDIT ----------------

        elif requested_quantity is not None and not unclear_allergy:

            if pending_confirmation:

                await asyncio.to_thread(
                    consume_pending_confirmation,
                    user_id,
                    session_id,
                    pending_confirmation
                )

            state.pop(
                "pending_confirmation",
                None
            )

            if not 1 <= requested_quantity <= 100:

                answer = "Choose a quantity between 1 and 100."

            else:

                constraints = merge_constraints(
                    state.get("constraints", {}),
                    extract_constraints(constraint_text)
                )

                state["constraints"] = constraints

                async with connect_mcp(token) as session:

                    cart = await run_tool(
                        session,
                        "view_cart",
                        {}
                    )


                    items = cart.get("items", [])

                    if "error" in cart:

                        answer = (
                            "I couldn't retrieve your cart. "
                            f"{cart['error']}"
                        )

                    elif not items:

                        answer = (
                            "There isn't an item in your cart "
                            "to change yet. What would you like "
                            "to order?"
                        )

                    elif len(items) > 1:

                        answer = (
                            "Which cart item should I change? "
                            "Your cart currently has multiple dishes."
                        )

                    else:

                        item = items[0]

                        update_result = await run_tool(
                            session,
                            "update_cart_item",
                            {
                                "dish_id": item["dish_id"],
                                "quantity": requested_quantity,
                                **{k: v for k, v in constraints.items() if k not in ("min_spice", "max_spice")}
                            }
                        )


                        if "error" in update_result:

                            answer = (
                                "I couldn't update the quantity. "
                                f"{update_result['error']}"
                            )

                        else:

                            preview_result = await run_tool(
                                session,
                                "preview_order",
                                {}
                            )


                            if "error" in preview_result:

                                answer = (
                                    "The quantity was updated, but "
                                    "I couldn't preview the order. "
                                    f"{preview_result['error']}"
                                )

                            elif preview_result.get(
                                "confirmation_id"
                            ):

                                preview = preview_result

                                state["pending_confirmation"] = (
                                    preview_result[
                                        "confirmation_id"
                                    ]
                                )

                                answer = (
                                    f"Updated the quantity to "
                                    f"{requested_quantity}. Your "
                                    f"order total is "
                                    f"₹{preview_result['total_amount']:.2f}. "
                                    "Please review the updated cart. "
                                    "Shall I place the order?"
                                )

                            else:

                                answer = (
                                    "The quantity was updated, but "
                                    "no order preview is available."
                                )

        # ---------------- NORMAL AGENT REQUEST ----------------

        else:

            # Invalidate pending approval before an edit
            if pending_confirmation:

                await asyncio.to_thread(
                    consume_pending_confirmation,
                    user_id,
                    session_id,
                    pending_confirmation
                )

            state.pop(
                "pending_confirmation",
                None
            )

            constraints = merge_constraints(
                state.get("constraints", {}),
                extract_constraints(constraint_text)
            )

            if re.search(
                r"\b(clear cart|empty cart|start over)\b",
                message.lower()
            ):

                constraints = extract_constraints(
                    constraint_text
                )

            state["constraints"] = constraints

            if unclear_allergy:
                state["awaiting_allergen"] = True
                result = {
                    "answer": ("Aapko kis ingredient se allergy hai?" if is_hinglish(message)
                               else "Which ingredient are you allergic to?"),
                    "tool_calls": [], "preview": None, "usage": {},
                }
            elif plan:
                if plan["action"] == "clarify":
                    answer, preview = await fulfill(plan, message, constraints, None)
                else:
                    async with connect_mcp(token) as session:
                        async def call(name, arguments):
                            return await run_tool(session, name, arguments)
                        answer, preview = await fulfill(plan, message, constraints, call)
                result = {"answer": answer, "preview": preview, "tool_calls": tool_calls, "usage": {}}
            else:
                try:
                    preferences = await get_preference_memory(token)
                except Exception as exc:
                    logger.warning("Preference memory unavailable (%s)", type(exc).__name__)
                    preferences = {}
                route = "groq"
                result = await run_genie_agent(
                    token=token,
                    message=message,
                    history=history,
                    constraints=constraints,
                    emit=emit,
                    preferences=preferences,
                    meal_period=get_meal_period(),
                )

            answer = result["answer"]

            tool_calls = result["tool_calls"]

            preview = result["preview"]

            usage = result["usage"]

            if preview:

                state["pending_confirmation"] = (
                    preview["confirmation_id"]
                )

        # ---------------- SAVE CHAT HISTORY ----------------

        await asyncio.to_thread(
            save_conversation,
            user_id,
            session_id,
            message,
            answer,
            state,
            tool_calls
        )

        return {
            "session_id": session_id,
            "route": route,
            "answer": answer,
            "tool_calls": tool_calls,
            "preview": sanitize_result(preview),
            "order": sanitize_result(order),
            "awaiting_confirmation": bool(
                state.get("pending_confirmation")
            ),
            "usage": usage
        }