import asyncio
from fastapi.responses import StreamingResponse
from sse_utils import SSE_HEADERS, sse_event
from database import SessionLocal
from chat_routes import get_authenticated_identity
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import User
from cart_schemas import CartConstraints
from order_schemas import PlaceOrderRequest
from order_service import (
    cancel_order,
    get_order_history,
    place_order,
    preview_order,
    track_order
)


router = APIRouter(
    prefix="/api/orders",
    tags=["Orders"]
)


@router.post("/preview")
def preview_order_api(
    restrictions: CartConstraints | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return preview_order(db, user.id, restrictions)


@router.post("/place")
def place_order_api(
    data: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return place_order(db, user.id, data)


@router.get("/history")
def order_history_api(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return get_order_history(db, user.id)


@router.get("/{order_id}/track")
def track_order_api(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return track_order(db, user.id, order_id)


@router.post("/{order_id}/cancel")
def cancel_order_api(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return cancel_order(db, user.id, order_id)


@router.get("/{order_id}/events")
async def order_events(order_id: str, identity=Depends(get_authenticated_identity)):
    user_id, _ = identity

    def read_order():
        with SessionLocal() as db:
            return track_order(db, user_id, order_id)

    # Check ownership before committing the HTTP status and streaming headers.
    initial = await asyncio.to_thread(read_order)

    async def generate():
        order = initial
        previous = None
        while True:
            status = order["status"]
            if status != previous:
                yield sse_event("status", order)
                previous = status
            else:
                yield ": keep-alive\n\n"
            if status in ("DELIVERED", "CANCELLED"):
                return
            await asyncio.sleep(5)
            try:
                order = await asyncio.to_thread(read_order)
            except Exception:
                yield sse_event("error", {"message": "Order tracking interrupted."})
                return

    return StreamingResponse(generate(), media_type="text/event-stream", headers=SSE_HEADERS)
