import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import delete, select

from cart_service import (
    merge_constraints,
    build_cart_response,
    get_locked_cart,
    validate_cart
)
from models import CartItem, Dish, Restaurant
from order_models import CheckoutConfirmation, PurchaseOrder, PurchaseOrderEvent
from sqlalchemy.dialects.postgresql import insert
from order_simulator import status_history, update_order_status


CONFIRMATION_EXPIRY_MINUTES = 5
EXTRA_CONFIRMATION_LIMIT = 2000


def generate_confirmation_id():

    return secrets.token_urlsafe(32)


def generate_order_id():

    return "ORD-" + uuid4().hex.upper()


def get_delivery_address(profile):

    return jsonable_encoder({
        "address": profile.address,
        "city": profile.city,
        "lat": profile.lat,
        "lng": profile.lng
    })


def generate_snapshot_hash(cart_data, profile):

    items = sorted(
        cart_data["items"],
        key=lambda item: item["dish_id"]
    )
    snapshot = {
        "items": items,
        "total": cart_data["total_amount"],
        "cart_id": cart_data.get("cart_id"),
        "version": cart_data["cart_version"],
        "constraints": cart_data["constraints"],
        "budget": cart_data["budget_limit"],
        "delivery_address": get_delivery_address(profile),
        "diet": profile.diet,
        "allergens": sorted(profile.allergens or [])
    }
    encoded = json.dumps(
        jsonable_encoder(snapshot),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


def validate_checkout(db, cart, profile):

    if cart is None:
        raise HTTPException(
            status_code=400,
            detail="Cart is empty"
        )

    statement = (
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .join(CartItem, CartItem.dish_id == Dish.id)
        .where(CartItem.cart_id == cart.id)
        .order_by(Restaurant.id, Dish.id)
        .with_for_update(read=True)
    )
    records = db.execute(statement).all()

    if not records:
        raise HTTPException(
            status_code=400,
            detail="Cart is empty"
        )

    total = validate_cart(db, cart, profile)
    cart_data = build_cart_response(db, cart, profile)

    return total, cart_data


def _run_transaction(db, operation):

    try:
        result = operation()
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def preview_order(db, user_id, restrictions=None):

    def operation():
        profile, cart = get_locked_cart(db, user_id)
        if restrictions is not None and cart is not None and restrictions.model_fields_set:
            previous = cart.constraints, cart.budget_limit
            merge_constraints(cart, profile, restrictions)
            if previous != (cart.constraints, cart.budget_limit):
                cart.version += 1
        total, cart_data = validate_checkout(db, cart, profile)
        confirmation_id = generate_confirmation_id()
        expires_at = datetime.now(timezone.utc) + timedelta(
            minutes=CONFIRMATION_EXPIRY_MINUTES
        )
        requires_extra_confirmation = (
            total > EXTRA_CONFIRMATION_LIMIT
        )
        confirmation = CheckoutConfirmation(
            id=confirmation_id,
            user_id=str(user_id),
            cart_version=cart.version,
            snapshot_hash=generate_snapshot_hash(cart_data, profile),
            total_amount=total,
            extra_required=requires_extra_confirmation,
            expires_at=expires_at
        )
        db.add(confirmation)
        db.flush()

        return {
            "message": "Please confirm your order",
            "confirmation_id": confirmation_id,
            "expires_in_seconds": CONFIRMATION_EXPIRY_MINUTES * 60,
            "expires_at": expires_at,
            "items": cart_data["items"],
            "total_amount": float(total),
            "delivery_eta": cart_data["delivery_eta"],
            "delivery_address": get_delivery_address(profile),
            "requires_extra_confirmation": requires_extra_confirmation,
            "order_placed": False
        }

    return _run_transaction(db, operation)


def place_order(db, user_id, request):

    def operation():
        profile, cart = get_locked_cart(db, user_id)
        confirmation = db.scalar(
            select(CheckoutConfirmation)
            .where(
                CheckoutConfirmation.id == request.confirmation_id,
                CheckoutConfirmation.user_id == str(user_id)
            )
            .with_for_update()
        )

        if confirmation is None:
            raise HTTPException(
                status_code=400,
                detail="Invalid confirmation ID"
            )

        if confirmation.used:
            raise HTTPException(
                status_code=409,
                detail="Confirmation already used"
            )

        now = datetime.now(timezone.utc)

        if confirmation.expires_at <= now:
            raise HTTPException(
                status_code=410,
                detail="Confirmation expired. Preview again."
            )

        total, cart_data = validate_checkout(db, cart, profile)
        snapshot_hash = generate_snapshot_hash(cart_data, profile)

        if (
            cart.version != confirmation.cart_version
            or not hmac.compare_digest(
                snapshot_hash,
                confirmation.snapshot_hash
            )
        ):
            raise HTTPException(
                status_code=409,
                detail="Cart changed. Preview again."
            )

        requires_extra_confirmation = (
            total > EXTRA_CONFIRMATION_LIMIT
        )

        if confirmation.extra_required != requires_extra_confirmation:
            raise HTTPException(
                status_code=409,
                detail="Order total changed. Preview again."
            )

        if requires_extra_confirmation and not confirmation.first_confirmed:
            confirmation.used = True
            second_confirmation_id = generate_confirmation_id()
            second_confirmation = CheckoutConfirmation(
                id=second_confirmation_id,
                user_id=str(user_id),
                cart_version=cart.version,
                snapshot_hash=snapshot_hash,
                total_amount=total,
                extra_required=True,
                first_confirmed=True,
                expires_at=confirmation.expires_at
            )
            db.add(second_confirmation)
            db.flush()

            return {
                "message": (
                    f"Your order total is ₹{total:.2f}. "
                    "It exceeds ₹2000. Please confirm again to proceed."
                ),
                "items": cart_data["items"],
                "delivery_eta": cart_data["delivery_eta"],
                "delivery_address": get_delivery_address(profile),
                "expires_at": confirmation.expires_at,
                "approval_stage": 2,
                "confirmation_id": second_confirmation_id,
                "total_amount": float(total),
                "requires_extra_confirmation": True,
                "order_placed": False
            }

        confirmation.used = True
        order = PurchaseOrder(
            id=generate_order_id(),
            user_id=str(user_id),
            confirmation_id=confirmation.id,
            items=jsonable_encoder(cart_data["items"]),
            delivery_address=get_delivery_address(profile),
            total_amount=total,
            delivery_eta=cart_data["delivery_eta"],
            status="PLACED", created_at=now
        )
        db.add(order)
        db.execute(
            delete(CartItem).where(CartItem.cart_id == cart.id)
        )
        cart.version += 1
        cart.budget_limit = None
        cart.constraints = {}
        db.flush()
        record_events(db, order)

        return {
            "message": "Order placed successfully",
            "order_placed": True,
            "order_id": order.id,
            "status": order.status,
            "total_amount": float(total),
            "delivery_eta": cart_data["delivery_eta"],
            "items": cart_data["items"]
        }

    return _run_transaction(db, operation)


def record_events(db, order):
    events = status_history(order)
    db.execute(insert(PurchaseOrderEvent).values([
        dict(order_id=order.id, status=e["status"], occurred_at=e["at"]) for e in events
    ]).on_conflict_do_nothing(index_elements=["order_id", "status"]))
    return events


def get_user_order(db, user_id, order_id):

    order = db.scalar(
        select(PurchaseOrder)
        .where(
            PurchaseOrder.id == order_id,
            PurchaseOrder.user_id == str(user_id)
        )
        .with_for_update()
    )

    if order is None:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    return order


def track_order(db, user_id, order_id):

    def operation():
        order = get_user_order(db, user_id, order_id)
        update_order_status(order)

        return {
            "order_id": order.id,
            "status": order.status,
            "items": order.items,
            "total_amount": float(order.total_amount),
            "delivery_eta": order.delivery_eta,
            "delivery_address": order.delivery_address,
            "created_at": order.created_at,
            "cancelled_at": order.cancelled_at,
            "status_history": record_events(db, order),
            "can_cancel": order.status in ("PLACED", "ACCEPTED")
        }

    return _run_transaction(db, operation)


def cancel_order(db, user_id, order_id):

    def operation():
        order = get_user_order(db, user_id, order_id)
        update_order_status(order)

        if order.status == "CANCELLED":
            raise HTTPException(
                status_code=409,
                detail="Order is already cancelled"
            )

        if order.status not in ("PLACED", "ACCEPTED"):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot cancel order in {order.status} status"
            )

        order.status = "CANCELLED"
        order.cancelled_at = datetime.now(timezone.utc)
        record_events(db, order)

        return {
            "message": "Order cancelled successfully",
            "order_id": order.id,
            "status": order.status,
            "cancelled_at": order.cancelled_at
        }

    return _run_transaction(db, operation)


def get_order_history(db, user_id):

    def operation():
        orders = db.scalars(
            select(PurchaseOrder)
            .where(PurchaseOrder.user_id == str(user_id))
            .order_by(PurchaseOrder.created_at.desc())
            .limit(50)
            .with_for_update()
        ).all()
        results = []

        for order in orders:
            previous = order.status
            update_order_status(order)
            if previous != order.status:
                record_events(db, order)
            results.append({
                "order_id": order.id,
                "status": order.status,
                "items": order.items,
                "total_amount": float(order.total_amount),
                "delivery_eta": order.delivery_eta,
                "created_at": order.created_at,
                "cancelled_at": order.cancelled_at
            })

        return {
            "total_orders": len(results),
            "orders": results
        }

    return _run_transaction(db, operation)
