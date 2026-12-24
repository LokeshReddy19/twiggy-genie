"""Small explicit grammar for bounded commerce actions. Other turns go to Groq."""
import re

from agent_constraints import apply_constraints
from language_utils import normalize_hinglish_constraints, is_hinglish

NUMBERS = dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11)))
CUISINES = ("chinese", "south indian", "north indian", "healthy", "street food", "seafood", "desserts")


def parse_request(message):
    text = normalize_hinglish_constraints(message).strip(" .!,")
    if re.fullmatch(r"(?:please )?(?:preview|review|show preview of) (?:my |the )?(?:current )?(?:cart|order)", text):
        return {"action": "preview"}
    if re.fullmatch(r"(?:please )?(?:clear|empty) (?:my |the )?cart", text):
        return {"action": "clear"}
    if re.fullmatch(r"(?:i want |get me |order )?(?:something|anything)(?: (?:nice|good|tasty))?", text):
        return {"action": "clarify"}
    source = re.fullmatch(r"(?:please )?(?:order|get me something) from ([\w ]+?)(?:,? whatever they recommend)?", text)
    if source:
        return {"action": "select", "filters": {"restaurant_name": source[1]}, "quantity": None}
    if re.search(r"\?|(?:^|\s)(?:not|don't|never|cancel|show|suggest|recommend|find|usual|previous|history|"
                 r"options|instead|but|only if|yes|haan|mat|change|remove|update|clear|compare|or|and)\b", text):
        return None
    swap = re.fullmatch(r"(?:swap|replace) (?:the )?([a-z ]+?) (?:for|with) (.+)", text)
    if swap:
        text = swap[2]
    text = re.sub(r"\b(?:please|i want|i am|i'm|get me|give me|order|add|to my cart|for the office|"
                  r"mujhe|chahiye|that arrives|delivered|delivery|a|an)\b", " ", text)
    text = re.sub(r"\b(?:within|in|under)\s*\d+\s*(?:mins?|minutes?)\b", " ", text)
    text = re.sub(r"\b(?:under|below|within|budget(?: of)?)\s*(?:₹|rs\.?|inr)?\s*[\d,.]+", " ", text)
    text = re.sub(r"\b(?:no |without |avoid )(?:peanuts?|soy|dairy|milk|eggs?|gluten|shellfish|tree nuts)\b"
                  r"|\b(?:peanuts?|soy|dairy|milk|eggs?|gluten|shellfish|tree nuts)[ -]free\b", " ", text)
    text = " ".join(text.replace(",", " ").split())
    filters = {}
    restaurant = re.search(r"\bfrom ([\w ]+?)(?= whatever |$)", text)
    if restaurant:
        filters["restaurant_name"] = restaurant[1].strip()
        text = text[:restaurant.start()].strip()
    count = re.fullmatch(r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten) (.+)", text)
    people = re.fullmatch(r"(.+) for (\d+|one|two|three|four|five|six|seven|eight|nine|ten)", text)
    qty = None
    if count or people:
        number, text = (count[1], count[2]) if count else (people[2], people[1])
        qty = int(number) if number.isdigit() and len(number) < 4 else NUMBERS.get(number, 0)
        if not 1 <= qty <= 100:
            return {"action": "clarify"}
    if re.search(r"\bdesserts?\b", text):
        filters["cuisine"] = "Desserts"
        text = re.sub(r"\bdesserts?\b", " ", text)
    for cuisine in CUISINES:
        if text.startswith(cuisine + " "):
            filters["cuisine"] = cuisine
            text = text[len(cuisine):].strip()
            break
    remainder = re.sub(r"\b(?:something|less spicy|spicy|light|veg|vegetarian|jain|breakfast|lunch|dinner|"
                       r"meal|snack|food|dish)\b", " ", text)
    remainder = " ".join(remainder.split())
    if remainder:
        if not re.fullmatch(r"[a-z ]{1,65}(?:biryani|biryanis|curry|rice|dosa|soup|noodles|pizza|"
                            r"burger|roll|salad|masala|paratha|tikka|sandwich)", remainder):
            return None
        filters["dish_name"] = remainder.removesuffix("s") if remainder.endswith("biryanis") else remainder
    elif not filters and not re.search(r"\b(?:jain|vegetarian|veg|spicy|light)\b", text):
        return None
    return {"action": "swap" if swap else "select", "old": swap[1] if swap else "",
            "filters": filters, "quantity": qty}


async def fulfill(plan, message, constraints, call):
    action = plan["action"]
    if action == "clarify":
        return "What dish, cuisine or dietary preference would you like me to use?", None
    if action == "clear":
        cleared = await call("clear_cart", {})
        return ("I couldn't clear the cart." if "error" in cleared else "Your cart is empty."), None
    if action in {"select", "swap"}:
        args = apply_constraints("search_restaurants", {**plan["filters"], "sort_by": "price"}, constraints)
        qty = plan["quantity"]
        old = None
        if action == "swap":
            cart = await call("view_cart", {})
            matches = [i for i in cart.get("items", []) if plan["old"] in i["dish_name"].lower()
                       or plan["old"] in {"it", "this", "that"}]
            if len(matches) != 1:
                return "Which cart item would you like to replace?", None
            old = matches[0]
            qty = qty or old["quantity"]
        qty = qty or 1
        if "max_price" in args:
            args["max_price"] = round(args["max_price"] / qty, 2)
        result = await call("search_restaurants", args)
        if "error" in result:
            return "The menu search failed. Please check your constraints.", None
        choices = [d for r in result["restaurants"] for d in r["matching_dishes"]
                   if not old or d["dish_id"] != old["dish_id"]]
        if not choices and "restaurant_name" in args:
            return "I couldn't verify an eligible match at that restaurant. Can you check its name or choose another?", None
        if not choices:
            return "I couldn't find an eligible match for your request and profile. Would you like another dish?", None
        if "light" in message.lower():
            # There is no calorie field. Do not represent rank as nutrition data.
            choices.sort(key=lambda dish: dish["spice_level"])
        selected = choices[0]
        name = "swap_cart_item" if old else "add_to_cart"
        change = {"dish_id": selected["dish_id"], "quantity": qty}
        if old:
            change["old_dish_id"] = old["dish_id"]
        result = await call(name, apply_constraints(name, change, constraints))
        if "error" in result:
            if "budget" in result["error"].lower():
                return "That quantity exceeds your budget. Would you like fewer portions?", None
            return "I couldn't safely update your cart. Would you like another option?", None
    preview = await call("preview_order", apply_constraints("preview_order", {}, constraints))
    if not preview.get("confirmation_id"):
        return "I couldn't validate a preview. Please review your cart and restrictions.", None
    summary = ", ".join(f"{i['quantity']} × {i['dish_name']}" for i in preview["items"])
    question = "Kya main order place kar doon?" if is_hinglish(message) else "Shall I place the order?"
    return f"{summary} · ₹{preview['total_amount']:.2f} · {preview['delivery_eta']} min. {question}", preview
