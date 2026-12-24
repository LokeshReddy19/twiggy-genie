import os
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

load_dotenv()
BASE_URL = os.getenv("COMMERCE_BASE_URL", f"http://127.0.0.1:{os.getenv('PORT', '8000')}")
INDIA = ZoneInfo("Asia/Kolkata")


def get_meal_period(now=None):
    hour = (now or datetime.now(INDIA)).astimezone(INDIA).hour
    if 5 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 16 <= hour < 19:
        return "snack"
    if 19 <= hour < 23:
        return "dinner"
    return "late night"


def summarize_orders(orders):
    dishes, restaurants = Counter(), Counter()
    dish_names, restaurant_names = {}, {}
    completed = 0
    last = []
    # History is returned newest first. Counter ties prefer recent items.
    for order in orders:
        if order["status"] != "DELIVERED":
            continue
        completed += 1
        seen_dishes, seen_restaurants = {}, {}
        for item in order["items"]:
            dish, restaurant = item["dish_id"], item["restaurant_id"]
            dish_names.setdefault(dish, item["dish_name"])
            restaurant_names.setdefault(restaurant, item.get("restaurant_name", ""))
            seen_dishes[dish] = 1
            seen_restaurants[restaurant] = 1
        dishes.update(seen_dishes)
        restaurants.update(seen_restaurants)
        if completed == 1:
            last = [{"dish_id": d, "name": dish_names[d]} for d in list(seen_dishes)[:5]]
    return {
        "completed_orders": completed,
        "last_order_dishes": last,
        "favorite_dishes": [{"dish_id": d, "name": dish_names[d], "order_count": count}
                            for d, count in dishes.most_common(5)],
        "favorite_restaurants": [{"restaurant_id": r, "name": restaurant_names[r],
                                  "order_count": count}
                                 for r, count in restaurants.most_common(3)],
    }


async def get_preference_memory(token):
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=5, trust_env=False) as client:
        response = await client.get("/api/orders/history",
                                    headers={"Authorization": "Bearer " + token})
        return summarize_orders(response.raise_for_status().json()["orders"])
