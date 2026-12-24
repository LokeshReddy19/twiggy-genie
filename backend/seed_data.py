import json
import math

from pathlib import Path
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from database import SessionLocal
from models import Restaurant, Dish


# Dataset folder location
BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"


# Read JSON file
def load_json(filename):

    file_path = DATASET_DIR / filename

    with open(file_path, "r", encoding="utf-8") as file:

        return json.load(file)


# Validate datasets
def validate_data(restaurants, dishes):

    restaurant_ids = {r["id"] for r in restaurants}
    dish_ids = {d["id"] for d in dishes}

    if len(restaurants) != 120:
        raise ValueError("Expected 120 restaurants")

    if len(dishes) != 3000:
        raise ValueError("Expected 3000 dishes")

    if len(restaurant_ids) != len(restaurants):
        raise ValueError("Duplicate restaurant IDs found")

    if len(dish_ids) != len(dishes):
        raise ValueError("Duplicate dish IDs found")

    if restaurant_ids != {f"R{i:03}" for i in range(1, 121)} or dish_ids != {
        f"D{i:04}" for i in range(1, 3001)
    }:
        raise ValueError("Unexpected catalogue IDs")
    from schemas import CITY_COORDINATES
    if Counter(r["city"] for r in restaurants) != Counter({c: 20 for c in CITY_COORDINATES}):
        raise ValueError("Invalid city distribution")
    for r in restaurants:
        if (type(r["is_open"]) is not bool or not -90 <= r["lat"] <= 90 or
                not -180 <= r["lng"] <= 180 or not 0 <= r["rating"] <= 5):
            raise ValueError("Invalid restaurant metadata")
    dish_counts = Counter()

    for dish in dishes:

        if dish["restaurant_id"] not in restaurant_ids:
            raise ValueError(
                f"Invalid restaurant ID for {dish['id']}"
            )

        if dish["veg_type"] not in ("veg", "egg", "nonveg"):
            raise ValueError(
                f"Invalid veg_type for {dish['id']}"
            )

        if (not math.isfinite(dish["price"]) or dish["price"] <= 0
                or not 0 <= dish["rating"] <= 5 or type(dish["jain_friendly"]) is not bool
                or not 0 <= dish["spice_level"] <= 5 or dish["prep_minutes"] <= 0):
            raise ValueError(f"Invalid dish metadata for {dish['id']}")
        if not isinstance(dish["allergens"], list) or not all(
            isinstance(a, str) and a.strip() for a in dish["allergens"]
        ):
            raise ValueError(
                f"Invalid allergens for {dish['id']}"
            )

        dish_counts[dish["restaurant_id"]] += 1

    if any(
        dish_counts[restaurant_id] != 25
        for restaurant_id in restaurant_ids
    ):
        raise ValueError("Expected 25 dishes per restaurant")

    print("Dataset validation successful!")


# Insert records in batches
def insert_records(db, model, records, batch_size=250):

    statement = insert(model.__table__).on_conflict_do_nothing(
        index_elements=["id"]
    )

    for start in range(0, len(records), batch_size):

        batch = records[start:start + batch_size]

        db.execute(statement, batch)


# Main seeding function
def seed_data():

    db = SessionLocal()

    try:

        restaurants = load_json("restaurants.json")
        dishes = load_json("dishes.json")

        validate_data(restaurants, dishes)

        # Insert restaurants first
        insert_records(db, Restaurant, restaurants)

        print("Restaurants processed successfully")

        # Insert dishes second
        insert_records(db, Dish, dishes)

        print("Dishes processed successfully")

        # Check final record counts
        restaurant_count = db.scalar(
            select(func.count()).select_from(Restaurant)
        )

        dish_count = db.scalar(
            select(func.count()).select_from(Dish)
        )

        # Save all changes to Neon
        for model, source in ((Restaurant, restaurants), (Dish, dishes)):
            stored = {row.id: row for row in db.scalars(select(model))}
            if len(stored) != len(source):
                raise ValueError("Unexpected catalogue rows")
            for record in source:
                for field, value in record.items():
                    actual = getattr(stored[record["id"]], field)
                    if isinstance(value, float):
                        actual = float(actual)
                    if actual != value:
                        raise ValueError(f"Catalogue drift at {record['id']} field {field}")
        db.commit()

        print("\nDataset seeding completed!")
        print("Total restaurants:", restaurant_count)
        print("Total dishes:", dish_count)

    except Exception:

        db.rollback()


        raise

    finally:

        db.close()


if __name__ == "__main__":

    seed_data()