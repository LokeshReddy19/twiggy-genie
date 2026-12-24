from schemas import normalize_allergens


# Check dietary compatibility
def is_diet_allowed(dish, diet):

    if dish.veg_type not in ("veg", "egg", "nonveg"):
        return False

    if diet == "veg":

        return dish.veg_type == "veg"

    if diet == "jain":

        return (
            dish.veg_type == "veg"
            and dish.jain_friendly is True
        )

    if diet == "eggetarian":

        return dish.veg_type in ("veg", "egg")

    if diet == "nonveg":

        return True

    return False


# Check allergy compatibility
def is_allergen_safe(dish, user_allergens):

    if not isinstance(dish.allergens, list):
        return False

    if not all(
        isinstance(value, str) and value.strip()
        for value in dish.allergens
    ):
        return False

    dish_allergens = set(
        normalize_allergens(dish.allergens)
    )

    restricted_allergens = set(
        normalize_allergens(user_allergens)
    )

    return not bool(
        dish_allergens.intersection(restricted_allergens)
    )


# Validate dish against user profile
def is_dish_allowed(dish, profile):

    return (
        is_diet_allowed(dish, profile.diet)
        and is_allergen_safe(dish, profile.allergens)
    )