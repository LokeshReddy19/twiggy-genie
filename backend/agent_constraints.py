import re

from schemas import normalize_allergens


def extract_constraints(message):

    text = message.lower()

    constraints = {}

    # Explicit budget
    budgets = re.finditer(
        r"(?:under|below|budget(?: of)?|within)"
        r"\s*(?:₹|rs\.?|inr)?\s*"
        r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)(?!\d)",
        text
    )

    for budget in budgets:
        if not re.match(r"(minutes?|mins?|hours?)\b", text[budget.end():].strip()):
            value = float(budget.group(1).replace(",", ""))
            constraints["budget_limit"] = min(value, constraints.get("budget_limit", value))

    # Delivery ETA
    deliveries = re.finditer(
        r"(?:within|in|under)\s*(\d+)"
        r"\s*(?:minutes?|mins?)\b",
        text
    )

    for delivery in deliveries:
        value = int(delivery.group(1))
        constraints["max_eta"] = min(value, constraints.get("max_eta", value))

    if re.search(r"\bspicy\b", text) and not re.search(
        r"\b(?:not|less|no) spicy\b|\bspicy (?:nahi[n]?|नहीं)", text
    ):
        constraints["min_spice"] = 4

    if re.search(r"\b(?:less|not|no) spicy\b|\bmild\b", text):
        constraints["max_spice"] = 2

    # Diet
    if re.search(r"\bjain\b", text):

        constraints["diet"] = "jain"

    elif (
        re.search(r"\b(?:veg|vegetarian)\b", text)
        and not re.search(r"non[- ]?veg", text)
    ):

        constraints["diet"] = "veg"

    # Additional allergens
    allergen_names = [
        "peanut",
        "peanuts",
        "groundnut",
        "groundnuts",
        "dairy",
        "milk",
        "egg",
        "eggs",
        "gluten",
        "soy",
        "shellfish",
        "tree nuts"
    ]

    excluded = []

    for allergen in allergen_names:

        pattern = (
            r"(?:no|without|allergic to|avoid)"
            r"\s+(?:any\s+)?"
            + re.escape(allergen)
            + r"\b"
        )

        free_pattern = (
            re.escape(allergen)
            + r"[- ]free\b"
        )

        if (
            re.search(pattern, text)
            or re.search(free_pattern, text)
        ):

            excluded.append(allergen)

    if excluded:

        constraints["exclude_allergens"] = (
            normalize_allergens(excluded)
        )

    return constraints


def merge_constraints(existing, incoming):

    result = dict(existing or {})

    for key, value in incoming.items():

        if key == "exclude_allergens":

            result[key] = normalize_allergens(
                result.get(key, []) + value
            )

        elif key == "diet" and result.get("diet") == "jain":
            continue
        elif key in ("min_spice", "max_spice"):
            result.pop("min_spice" if key == "max_spice" else "max_spice", None)
            result[key] = value
        elif key in ("budget_limit", "max_eta"):

            result[key] = min(
                result.get(key, value),
                value
            )

        else:

            result[key] = value

    return result


def apply_constraints(name, arguments, constraints):

    arguments = dict(arguments)

    supported_tools = (
        "search_restaurants", "get_menu", "preview_order", "swap_cart_item",
        "add_to_cart",
        "update_cart_item"
    )

    if name not in supported_tools:

        return arguments

    for key, value in constraints.items():

        if key == "max_spice":
            if name in ("search_restaurants", "get_menu"):
                arguments[key] = min(arguments.get(key) if arguments.get(key) is not None else 5, value)
            continue
        if key == "min_spice":
            if name in ("search_restaurants", "get_menu"):
                arguments[key] = max(arguments.get(key) or 0, value)
            continue
        target = key

        if (
            name in ("search_restaurants", "get_menu")
            and key == "budget_limit"
        ):

            target = "max_price"

        if target == "exclude_allergens":

            arguments[target] = normalize_allergens(
                (arguments.get(target) or []) + value
            )

        elif target in (
            "max_price",
            "budget_limit",
            "max_eta"
        ):

            current = arguments.get(target)

            arguments[target] = (
                min(current, value)
                if current is not None
                else value
            )

        else:

            arguments[target] = value

    return arguments