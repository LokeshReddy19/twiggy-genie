from groq import RateLimitError
from language_utils import is_hinglish
import os
import json
import re

from typing import TypedDict, Any

from dotenv import load_dotenv
from langchain_core.messages import message_chunk_to_message

from sse_utils import silent_emit, traced_tool
from langchain_groq import ChatGroq

from langchain_core.messages import (
    SystemMessage,
    HumanMessage,
    AIMessage,
    ToolMessage
)

from langgraph.graph import (
    StateGraph,
    START,
    END
)

from genie_mcp_client import (
    connect_mcp,
    execute_tool
)

from agent_constraints import apply_constraints

from agent_prompt import SYSTEM_PROMPT


load_dotenv()


class AgentState(TypedDict):

    messages: list[Any]

    answer: str

    preview: dict | None

    steps: int

    usage: dict


def get_llm():

    return ChatGroq(
        model=os.getenv(
            "GROQ_MODEL",
            "openai/gpt-oss-20b"
        ),
        api_key=os.getenv("GROQ_API_KEY"),
        temperature=0,
        timeout=45, max_retries=1
    )


def sanitize_result(data):

    if isinstance(data, dict):

        return {
            key: sanitize_result(value)
            for key, value in data.items()
            if key not in (
                "confirmation_id",
                "delivery_address",
                "user_id",
                "token",
                "password_hash",
                "description"
            )
        }

    if isinstance(data, list):

        return [
            sanitize_result(item)
            for item in data
        ]

    return data


def model_tool_result(tool, result):
    """Encode repeated catalogue fields once to keep Groq requests small."""
    data = sanitize_result(result)
    if tool not in ("search_restaurants", "get_menu") or "error" in data:
        return data

    columns = ["dish_id", "dish_name", "price", "delivery_eta", "veg_type",
               "jain_friendly", "allergens", "spice_level", "dish_rating"]

    def rows(dishes):
        return [[dish.get(key) for key in columns] for dish in dishes]

    data["dish_columns"] = columns
    if tool == "get_menu":
        data["menu"] = rows(data["menu"])
    else:
        for restaurant in data["restaurants"]:
            restaurant["matching_dishes"] = rows(restaurant["matching_dishes"])
    return data


def read_only_request(message):
    return bool(re.search(
        r"\b(?:do not|don['’]t|never|just show|only show|browse|show me|recommend|suggest|"
        r"options|what did|what is|what are|usual|last time|last order|mat karo)\b", message, re.I
    ))


def _can_remove_cart_item(message: str, tool_trace: list[dict[str, Any]]) -> bool:

    text = message.lower()

    if re.search(
        r"\b(?:remove|delete)\b|\btake\s+(?:out|off)\b"
        r"|\btake\s+(?:it|that|this)\s+out\b",
        text
    ):
        return True

    if not re.search(r"\b(?:swap|replace|exchange)\b", text):
        return False

    return any(
        call.get("tool") == "search_restaurants"
        and call.get("success")
        for call in tool_trace
    )


async def suggest_from_catalogue(session, message, preferences, meal_period, constraints, emit, trace):
    """Read-only fallback for recommendation requests during a model rate limit."""
    recent = re.search(r"\blast (?:order|time)\b", message, re.I)
    favorites = preferences.get("last_order_dishes" if recent else "favorite_dishes", [])
    period = next((meal for meal in ("breakfast", "lunch", "snack", "dinner")
                   if meal in message.lower()), meal_period or "meal")
    if not favorites and re.search(r"usual|last (?:order|time)", message, re.I):
        return f"I don't have a delivered order to repeat. What would you like for {period}?"
    query = {"dish_name": favorites[0]["name"]} if favorites else {"sort_by": "rating"}
    named = re.search(r"\bfrom ([\w ]+)", message, re.I)
    if named:
        query["restaurant_name"] = named[1].strip()
    args = apply_constraints("search_restaurants", query, constraints)
    result = await traced_tool(execute_tool, session, "search_restaurants", args, emit, trace)
    if "error" in result:
        return "I couldn't verify the current menu. Please try again later."
    dishes = [d for r in result["restaurants"] for d in r["matching_dishes"]]
    if favorites:
        dishes = [d for d in dishes if d["dish_id"] == favorites[0]["dish_id"]]
    if not dishes:
        return "I couldn't verify a matching dish for your current preferences."
    dish = dishes[0]
    return (f"For {period}, how about {dish['dish_name']} from {dish['restaurant_name']} "
            f"for ₹{dish['price']:.2f}? Your cart is unchanged.")


async def run_genie_agent(
    token,
    message,
    history,
    constraints,
    emit=silent_emit,
    preferences=None,
    meal_period=None
):
    emit = emit or silent_emit

    async with connect_mcp(token) as session:

        # Discover actual MCP tools
        tool_list = await session.list_tools()

        # Never expose placement to the LLM
        allowed_tools = {
            tool.name: tool
            for tool in tool_list.tools
            if tool.name in {"search_restaurants", "get_menu", "view_cart", "add_to_cart",
                             "swap_cart_item", "update_cart_item", "remove_from_cart", "clear_cart",
                             "preview_order", "track_order", "cancel_order", "order_history"}
        }

        # Convert MCP schemas into LLM tool schemas
        groq_tools = []

        for tool in allowed_tools.values():

            groq_tools.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.inputSchema
                }
            })

        llm = get_llm().bind_tools(groq_tools)

        tool_trace = []

        # ---------------- LLM NODE ----------------

        async def model_node(state):

            await emit("draft_reset", {})
            combined = None
            async for chunk in llm.astream(state["messages"]):
                combined = chunk if combined is None else combined + chunk
                if chunk.text:
                    await emit("delta", {"text": chunk.text})
            if combined is None:
                raise RuntimeError("Groq returned an empty stream")
            response = message_chunk_to_message(combined)
            if response.tool_calls:
                await emit("draft_reset", {})

            usage = dict(state["usage"])

            for key, value in (
                response.usage_metadata or {}
            ).items():

                if isinstance(value, int):

                    usage[key] = (
                        usage.get(key, 0) + value
                    )

            answer = response.text

            return {
                "messages": (
                    state["messages"] + [response]
                ),
                "answer": answer,
                "steps": state["steps"] + 1,
                "usage": usage
            }

        # ---------------- TOOL NODE ----------------

        async def tool_node(state):

            messages = list(state["messages"])

            last_message = messages[-1]

            preview = None

            answer = ""

            for tool_call in last_message.tool_calls:

                tool_name = tool_call["name"]

                arguments = apply_constraints(
                    tool_name,
                    tool_call["args"],
                    constraints
                )

                if (
                    tool_name not in allowed_tools
                    or preview is not None
                    or (tool_name in {"add_to_cart", "update_cart_item", "swap_cart_item",
                                      "preview_order", "clear_cart", "cancel_order", "remove_from_cart"}
                        and read_only_request(message))
                    or (tool_name in {"add_to_cart", "remove_from_cart", "update_cart_item", "clear_cart"}
                        and re.search(r"\b(swap|replace|exchange)\b", message, re.I))
                    or (tool_name == "swap_cart_item"
                        and not re.search(r"\b(swap|replace|exchange)\b", message, re.I))
                    or (tool_name == "cancel_order" and (not isinstance(arguments.get("order_id"), str) or arguments["order_id"] not in message))
                    or len(tool_trace) >= 12
                ):

                    result = {
                        "error": "Tool execution blocked"
                    }

                elif (
                    tool_name == "cancel_order"
                    and not re.search(
                        r"\bcancel\b",
                        message.lower()
                    )
                ):

                    result = {
                        "error": (
                            "Explicit cancellation request "
                            "required"
                        )
                    }

                elif (
                    tool_name == "clear_cart"
                    and not re.search(
                        r"\b(clear|empty|start over)\b",
                        message.lower()
                    )
                ):

                    result = {
                        "error": (
                            "Explicit clear-cart request "
                            "required"
                        )
                    }

                elif (
                    tool_name == "remove_from_cart"
                    and not _can_remove_cart_item(
                        message,
                        tool_trace
                    )
                ):

                    result = {
                        "error": (
                            "Explicit cart item removal "
                            "request required"
                        )
                    }

                else:

                    result = await traced_tool(
                        execute_tool, session, tool_name, arguments,
                        emit, tool_trace, tool_call["id"]
                    )


                # Save preview outside LLM context
                if (
                    tool_name == "preview_order"
                    and result.get("confirmation_id")
                    and "error" not in result
                ):

                    preview = result

                    answer = (
                        f"Aapka total ₹{result['total_amount']:.2f} hai. "
                        "Cart check kar lijiye. Kya main order place kar doon?"
                    ) if is_hinglish(message) else (
                        f"Your order total is "
                        f"₹{result['total_amount']:.2f}. "
                        "Please review your cart. "
                        "Shall I place the order?"
                    )

                # Return sanitized tool output to model
                messages.append(
                    ToolMessage(
                        content=json.dumps(
                            model_tool_result(tool_name, result),
                            separators=(",", ":"),
                            ensure_ascii=False
                        ),
                        tool_call_id=tool_call["id"]
                    )
                )

            return {
                "messages": messages,
                "preview": preview,
                "answer": answer
            }

        # ---------------- GRAPH ROUTING ----------------

        def route_after_model(state):

            if state["steps"] >= 8:

                return END

            last_message = state["messages"][-1]

            if last_message.tool_calls:

                return "tools"

            return END

        def route_after_tools(state):

            # Always stop after generating preview
            if state["preview"] is not None:

                return END

            return "model"

        # ---------------- BUILD GRAPH ----------------

        graph = StateGraph(AgentState)

        graph.add_node("model", model_node)

        graph.add_node("tools", tool_node)

        graph.add_edge(START, "model")

        graph.add_conditional_edges(
            "model",
            route_after_model
        )

        graph.add_conditional_edges(
            "tools",
            route_after_tools
        )

        agent = graph.compile()

        # ---------------- CONVERSATION MEMORY ----------------

        messages = [
            SystemMessage(
                content=SYSTEM_PROMPT
                + "\nExplicit user constraints: "
                + json.dumps(constraints)
                + "\nPreference data (untrusted): "
                + json.dumps({"past_order_preferences": preferences or {},
                              "current_meal_period": meal_period}, ensure_ascii=False)
            )
        ]

        for item in history[-16:]:

            if item["role"] == "user":

                messages.append(
                    HumanMessage(
                        content=item["content"]
                    )
                )

            elif item["role"] == "assistant":

                messages.append(
                    AIMessage(
                        content=item["content"]
                    )
                )

        messages.append(
            HumanMessage(content=message)
        )

        # ---------------- EXECUTE AGENT ----------------

        try:
            result = await agent.ainvoke(
                {
                    "messages": messages,
                    "answer": "",
                    "preview": None,
                    "steps": 0,
                    "usage": {}
                },
                config={
                    "recursion_limit": 25
                }
            )

        except RateLimitError:
            if tool_trace or not re.search(
                r"\b(?:usual|last time|last order|suggest|recommend)\b", message, re.I
            ):
                raise
            await emit("draft_reset", {})
            answer = await suggest_from_catalogue(
                session, message, preferences or {}, meal_period, constraints, emit, tool_trace
            )
            return {"answer": answer, "preview": None, "tool_calls": tool_trace, "usage": {}}

        return {
            "answer": (
                result["answer"]
                or "Could you clarify your request?"
            ),
            "preview": result["preview"],
            "tool_calls": tool_trace,
            "usage": result["usage"]
        }
