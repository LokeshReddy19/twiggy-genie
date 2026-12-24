from datetime import datetime, timezone, timedelta


ORDER_STATUSES = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED"
)


STAGES = tuple(zip(ORDER_STATUSES, (0, 15, 30, 75, 120)))


def status_history(order):
    # In this fixed simulator every transition is determined by the persisted
    # placement and cancellation timestamps, even if no client was polling.
    history = []
    for name, seconds in STAGES:
        at = order.created_at + timedelta(seconds=seconds)
        if order.cancelled_at and at > order.cancelled_at:
            break
        history.append({"status": name, "at": at})
        if order.status == name:
            break
    if order.status == "CANCELLED":
        history.append({"status": "CANCELLED", "at": order.cancelled_at})
    return history


def calculate_order_status(order, current_time=None):

    if order.status in ("CANCELLED", "DELIVERED"):
        return order.status

    current_time = current_time or datetime.now(timezone.utc)
    elapsed_seconds = (
        current_time - order.created_at
    ).total_seconds()

    calculated_status = next(
        (name for name, seconds in reversed(STAGES) if elapsed_seconds >= seconds), "PLACED"
    )

    if order.status not in ORDER_STATUSES:
        raise ValueError(f"Unknown order status: {order.status}")

    return ORDER_STATUSES[
        max(
            ORDER_STATUSES.index(order.status),
            ORDER_STATUSES.index(calculated_status)
        )
    ]


def update_order_status(order, current_time=None):

    order.status = calculate_order_status(order, current_time)
    return order.status
