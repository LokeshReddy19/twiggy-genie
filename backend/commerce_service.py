from sqlalchemy import select

from fastapi import HTTPException

from models import Restaurant, Dish, UserProfile

from utils import calculate_distance, calculate_eta

from guardrails import (
    is_dish_allowed,
    is_diet_allowed,
    is_allergen_safe
)


# Retrieve user profile
def get_user_profile(db, user_id):

    profile = db.get(UserProfile, user_id)

    if profile is None:

        raise HTTPException(
            status_code=404,
            detail="User profile not found"
        )

    return profile


# Retrieve dishes matching search filters
def find_matching_dishes(
    db,
    user_id,
    filters,
    restaurant_id=None
):

    profile = get_user_profile(db, user_id)

    # User budget is always respected
    budget = profile.budget

    if filters.max_price is not None:

        budget = min(budget, filters.max_price)

    # Basic database filters
    statement = (
        select(Dish, Restaurant)
        .join(
            Restaurant,
            Dish.restaurant_id == Restaurant.id
        )
        .where(
            Restaurant.city == profile.city,
            Restaurant.is_open.is_(True),
            Dish.price <= budget
        )
    )

    if restaurant_id:

        statement = statement.where(
            Restaurant.id == restaurant_id
        )

    if filters.min_rating is not None:

        statement = statement.where(
            Restaurant.rating >= filters.min_rating
        )

    if filters.min_dish_rating is not None:

        statement = statement.where(
            Dish.rating >= filters.min_dish_rating
        )

    if filters.min_spice is not None:

        statement = statement.where(
            Dish.spice_level >= filters.min_spice
        )

    if filters.max_spice is not None:

        statement = statement.where(
            Dish.spice_level <= filters.max_spice
        )

    if filters.veg_type is not None:

        statement = statement.where(
            Dish.veg_type == filters.veg_type
        )

    records = db.execute(statement).all()

    results = []

    for dish, restaurant in records:

        # Validate stored user preferences
        if not is_dish_allowed(dish, profile):
            continue

        # Validate additional diet filter
        if filters.diet is not None:

            if not is_diet_allowed(dish, filters.diet):
                continue

        # Validate additional allergens
        if not is_allergen_safe(
            dish,
            filters.exclude_allergens
        ):
            continue

        # Restaurant name filter
        if filters.restaurant_name:

            if (
                filters.restaurant_name.lower()
                not in restaurant.name.lower()
            ):
                continue

        if filters.query:

            query = filters.query.strip().casefold()

            if query and (
                query not in restaurant.name.casefold()
                and query not in dish.name.casefold()
            ):
                continue

        # Cuisine filter
        if filters.cuisine:

            if (
                filters.cuisine.lower()
                not in restaurant.cuisine.lower()
            ):
                continue

        # Dish name filter
        if filters.dish_name:

            if (
                filters.dish_name.lower()
                not in dish.name.lower()
            ):
                continue

        # Calculate restaurant distance
        distance = calculate_distance(
            profile.lat,
            profile.lng,
            restaurant.lat,
            restaurant.lng
        )

        # Calculate delivery time
        eta = calculate_eta(
            dish.prep_minutes,
            distance
        )

        if filters.max_eta is not None:

            if eta > filters.max_eta:
                continue

        results.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "cuisine": restaurant.cuisine,
            "city": restaurant.city,
            "restaurant_rating": restaurant.rating,
            "dish_rating": dish.rating,
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "spice_level": dish.spice_level,
            "allergens": dish.allergens,
            "price": float(dish.price),
            "prep_minutes": dish.prep_minutes,
            "distance_km": round(distance, 2),
            "delivery_eta": eta
        })

    # Sort matching dishes
    if filters.sort_by == "price":

        results.sort(
            key=lambda item: item["price"]
        )

    elif filters.sort_by == "eta":

        results.sort(
            key=lambda item: item["delivery_eta"]
        )

    else:

        results.sort(
            key=lambda item: item["dish_rating"],
            reverse=True
        )

    return results


# Search restaurants
def search_restaurants(db, user_id, filters):

    dishes = find_matching_dishes(
        db,
        user_id,
        filters
    )

    restaurants = {}

    for dish in dishes:

        restaurant_id = dish["restaurant_id"]

        if restaurant_id not in restaurants:

            restaurants[restaurant_id] = {
                "restaurant_id": restaurant_id,
                "name": dish["restaurant_name"],
                "cuisine": dish["cuisine"],
                "city": dish["city"],
                "rating": dish["restaurant_rating"],
                "distance_km": dish["distance_km"],
                "min_price": dish["price"],
                "min_eta": dish["delivery_eta"],
                "matching_dishes": []
            }

        restaurant = restaurants[restaurant_id]

        restaurant["matching_dishes"].append(dish)

        restaurant["min_price"] = min(
            restaurant["min_price"],
            dish["price"]
        )

        restaurant["min_eta"] = min(
            restaurant["min_eta"],
            dish["delivery_eta"]
        )

    results = list(restaurants.values())

    if filters.sort_by == "price":

        results.sort(
            key=lambda item: item["min_price"]
        )

    elif filters.sort_by == "eta":

        results.sort(
            key=lambda item: item["min_eta"]
        )

    else:

        results.sort(
            key=lambda item: item["rating"],
            reverse=True
        )

    for restaurant in results:

        restaurant["matching_dish_count"] = len(
            restaurant["matching_dishes"]
        )

        restaurant["matching_dishes"] = (
            restaurant["matching_dishes"][:5]
        )

    return {
        "total_restaurants": len(results),
        "restaurants": results[:filters.limit]
    }


# Retrieve restaurant menu
def get_menu(db, user_id, restaurant_id, filters):

    profile = get_user_profile(db, user_id)

    restaurant = db.get(Restaurant, restaurant_id)

    if restaurant is None or restaurant.city != profile.city:

        raise HTTPException(
            status_code=404,
            detail="Restaurant not found in your city"
        )

    if not restaurant.is_open:

        raise HTTPException(
            status_code=409,
            detail="Restaurant is currently closed"
        )

    dishes = find_matching_dishes(
        db,
        user_id,
        filters,
        restaurant_id
    )

    return {
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "cuisine": restaurant.cuisine,
        "rating": restaurant.rating,
        "is_open": restaurant.is_open,
        "total_dishes": len(dishes),
        "menu": dishes
    }