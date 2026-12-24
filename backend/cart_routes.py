from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth import get_current_user
from cart_schemas import SwapCartRequest, AddToCartRequest, UpdateCartRequest
from cart_service import (
    swap_cart_item,
    add_to_cart,
    clear_cart,
    remove_from_cart,
    update_cart_item,
    view_cart
)
from database import get_db
from models import User


router = APIRouter(
    prefix="/api/cart",
    tags=["Cart"]
)


@router.post("/items")
def add_item_api(
    data: AddToCartRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return add_to_cart(db, user.id, data)


@router.get("")
def view_cart_api(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return view_cart(db, user.id)


@router.put("/items/{dish_id}")
def update_item_api(
    dish_id: str,
    data: UpdateCartRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return update_cart_item(db, user.id, dish_id, data)


@router.delete("/items/{dish_id}")
def remove_item_api(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return remove_from_cart(db, user.id, dish_id)


@router.delete("")
def clear_cart_api(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return clear_cart(db, user.id)


@router.post("/swap")
def swap_item_api(data: SwapCartRequest, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    return swap_cart_item(db, user.id, data)
