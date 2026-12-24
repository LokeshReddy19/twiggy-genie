from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import delete, select

from guardrails import is_allergen_safe, is_diet_allowed
from models import Cart, CartItem, Dish, Restaurant, UserProfile
from schemas import normalize_allergens
from utils import calculate_distance, calculate_eta


def get_locked_cart(db, user_id, create=False):

    profile = db.scalar(
        select(UserProfile)
        .where(UserProfile.user_id == user_id)
        .with_for_update()
    )

    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="User profile not found"
        )

    cart = db.scalar(
        select(Cart)
        .where(Cart.user_id == user_id)
        .with_for_update()
    )

    if cart is None and create:
        cart = Cart(
            user_id=user_id,
            version=1,
            constraints={}
        )
        db.add(cart)
        db.flush()

    return profile, cart


def get_cart_items(db, cart_id):

    statement = (
        select(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(CartItem.cart_id == cart_id)
    )

    return db.execute(statement.order_by(Dish.id).with_for_update(read=True)).all()


def get_effective_budget(profile, cart):

    if cart is None or cart.budget_limit is None:
        return profile.budget

    return min(profile.budget, cart.budget_limit)


def _get_constraints(cart):

    constraints = cart.constraints

    if constraints is None:
        return {}

    if not isinstance(constraints, dict):
        raise HTTPException(
            status_code=500,
            detail="Stored cart constraints are invalid"
        )

    diets = constraints.get("diets", [])
    allergens = constraints.get("exclude_allergens", [])
    max_eta = constraints.get("max_eta")

    if (
        not isinstance(diets, list)
        or not all(isinstance(diet, str) for diet in diets)
        or not isinstance(allergens, list)
        or not all(isinstance(allergen, str) for allergen in allergens)
        or (
            max_eta is not None
            and (not isinstance(max_eta, int) or max_eta <= 0)
        )
    ):
        raise HTTPException(
            status_code=500,
            detail="Stored cart constraints are invalid"
        )

    return constraints


def merge_constraints(cart, profile, request):

    constraints = dict(_get_constraints(cart))

    if request.budget_limit is not None:
        cart.budget_limit = min(
            get_effective_budget(profile, cart),
            request.budget_limit
        )

    diets = set(constraints.get("diets", []))

    if request.diet is not None:
        diets.add(request.diet)

    constraints["diets"] = sorted(diets)
    constraints["exclude_allergens"] = normalize_allergens(
        constraints.get("exclude_allergens", [])
        + request.exclude_allergens
    )

    if request.max_eta is not None:
        existing_eta = constraints.get("max_eta")
        constraints["max_eta"] = (
            request.max_eta
            if existing_eta is None
            else min(existing_eta, request.max_eta)
        )

    cart.constraints = constraints


def validate_cart(db, cart, profile):

    records = get_cart_items(db, cart.id)
    constraints = _get_constraints(cart)
    profile_allergens = profile.allergens

    if (
        not isinstance(profile_allergens, list)
        or not all(isinstance(allergen, str) for allergen in profile_allergens)
    ):
        raise HTTPException(
            status_code=500,
            detail="Stored profile allergen preferences are invalid"
        )

    restricted_allergens = normalize_allergens(
        profile_allergens
        + constraints.get("exclude_allergens", [])
    )
    diets = [profile.diet, *constraints.get("diets", [])]
    total = Decimal("0.00")

    for cart_item, dish, restaurant in records:
        if not restaurant.is_open:
            raise HTTPException(
                status_code=409,
                detail=f"{restaurant.name} is closed"
            )

        if restaurant.city != profile.city:
            raise HTTPException(
                status_code=400,
                detail="Restaurant is outside your city"
            )

        if not 1 <= cart_item.quantity <= 100:
            raise HTTPException(
                status_code=400,
                detail="Invalid dish quantity"
            )

        if not all(is_diet_allowed(dish, diet) for diet in diets):
            raise HTTPException(
                status_code=400,
                detail=f"{dish.name} does not match diet restrictions"
            )

        if not is_allergen_safe(dish, restricted_allergens):
            raise HTTPException(
                status_code=400,
                detail=f"{dish.name} conflicts with allergen restrictions"
            )

        distance = calculate_distance(
            profile.lat,
            profile.lng,
            restaurant.lat,
            restaurant.lng
        )
        eta = calculate_eta(dish.prep_minutes, distance)
        max_eta = constraints.get("max_eta")

        if max_eta is not None and eta > max_eta:
            raise HTTPException(
                status_code=400,
                detail=f"{dish.name} exceeds the delivery time limit"
            )

        if not Decimal(dish.price).is_finite() or dish.price <= 0:
            raise HTTPException(409, "Invalid catalogue price")
        total += dish.price * cart_item.quantity

    budget = get_effective_budget(profile, cart)

    if total > budget:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Cart budget exceeded",
                "total": float(total),
                "budget": float(budget),
                "exceeded_by": float(total - budget)
            }
        )

    return total


def build_cart_response(db, cart, profile):

    items = []
    total = Decimal("0.00")
    total_quantity = 0
    delivery_eta = 0

    if cart is not None:
        for cart_item, dish, restaurant in get_cart_items(db, cart.id):
            subtotal = dish.price * cart_item.quantity
            distance = calculate_distance(
                profile.lat,
                profile.lng,
                restaurant.lat,
                restaurant.lng
            )
            eta = calculate_eta(dish.prep_minutes, distance)

            total += subtotal
            total_quantity += cart_item.quantity
            delivery_eta = max(delivery_eta, eta)
            items.append({
                "dish_id": dish.id,
                "dish_name": dish.name,
                "restaurant_id": restaurant.id,
                "restaurant_name": restaurant.name,
                "quantity": cart_item.quantity,
                "unit_price": float(dish.price),
                "subtotal": float(subtotal),
                "veg_type": dish.veg_type,
                "allergens": dish.allergens,
                "delivery_eta": eta
            })

    budget = get_effective_budget(profile, cart)

    return {
        "cart_id": cart.id if cart else None,
        "cart_version": cart.version if cart else 0,
        "items": items,
        "total_quantity": total_quantity,
        "total_amount": float(total),
        "budget_limit": float(budget),
        "remaining_budget": float(budget - total),
        "delivery_eta": delivery_eta,
        "requires_extra_confirmation": total > Decimal("2000"),
        "constraints": _get_constraints(cart) if cart else {}
    }


def _run_transaction(db, operation):

    try:
        result = operation()
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def add_to_cart(db, user_id, request):

    def operation():
        profile, cart = get_locked_cart(db, user_id, create=True)
        dish = db.get(Dish, request.dish_id)

        if dish is None:
            raise HTTPException(
                status_code=404,
                detail="Dish not found"
            )

        merge_constraints(cart, profile, request)
        item = db.scalar(
            select(CartItem)
            .where(
                CartItem.cart_id == cart.id,
                CartItem.dish_id == dish.id
            )
        )

        if item is None:
            item = CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=request.quantity
            )
            db.add(item)
        else:
            item.quantity += request.quantity

        db.flush()
        validate_cart(db, cart, profile)
        cart.version += 1
        return build_cart_response(db, cart, profile)

    return _run_transaction(db, operation)


def view_cart(db, user_id):

    def operation():
        profile, cart = get_locked_cart(db, user_id)
        return build_cart_response(db, cart, profile)

    return _run_transaction(db, operation)


def update_cart_item(db, user_id, dish_id, request):

    def operation():
        profile, cart = get_locked_cart(db, user_id)

        if cart is None:
            raise HTTPException(
                status_code=404,
                detail="Cart not found"
            )

        item = db.scalar(
            select(CartItem)
            .where(
                CartItem.cart_id == cart.id,
                CartItem.dish_id == dish_id
            )
        )

        if item is None:
            raise HTTPException(
                status_code=404,
                detail="Item not found in cart"
            )

        merge_constraints(cart, profile, request)
        item.quantity = request.quantity
        db.flush()
        validate_cart(db, cart, profile)
        cart.version += 1
        return build_cart_response(db, cart, profile)

    return _run_transaction(db, operation)


def remove_from_cart(db, user_id, dish_id):

    def operation():
        profile, cart = get_locked_cart(db, user_id)

        if cart is None:
            raise HTTPException(
                status_code=404,
                detail="Cart not found"
            )

        item = db.scalar(
            select(CartItem)
            .where(
                CartItem.cart_id == cart.id,
                CartItem.dish_id == dish_id
            )
        )

        if item is None:
            raise HTTPException(
                status_code=404,
                detail="Item not found in cart"
            )

        db.delete(item)
        db.flush()
        validate_cart(db, cart, profile)
        cart.version += 1
        return build_cart_response(db, cart, profile)

    return _run_transaction(db, operation)


def clear_cart(db, user_id):

    def operation():
        profile, cart = get_locked_cart(db, user_id)

        if cart is not None:
            db.execute(
                delete(CartItem).where(CartItem.cart_id == cart.id)
            )
            cart.version += 1
            cart.budget_limit = None
            cart.constraints = {}
            db.flush()

        return build_cart_response(db, cart, profile)

    return _run_transaction(db, operation)


def swap_cart_item(db, user_id, request):
    """Replace under the same profile/cart locks as checkout, or roll back both changes."""
    def operation():
        profile, cart = get_locked_cart(db, user_id)
        if cart is None:
            raise HTTPException(404, "Cart not found")
        if request.old_dish_id == request.dish_id:
            raise HTTPException(400, "Select a different replacement")
        items = {item.dish_id: item for item in db.scalars(
            select(CartItem).where(CartItem.cart_id == cart.id)
        )}
        old = items.get(request.old_dish_id)
        if old is None or db.get(Dish, request.dish_id) is None:
            raise HTTPException(404, "Cart item or replacement not found")
        merge_constraints(cart, profile, request)
        quantity = request.quantity or old.quantity
        if request.dish_id in items:
            items[request.dish_id].quantity += quantity
            db.delete(old)
        else:
            old.dish_id = request.dish_id
            old.quantity = quantity
        db.flush()
        validate_cart(db, cart, profile)
        cart.version += 1
        return build_cart_response(db, cart, profile)

    return _run_transaction(db, operation)
