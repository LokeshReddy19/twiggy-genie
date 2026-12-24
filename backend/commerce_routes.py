from typing import Annotated

from fastapi import APIRouter, Depends, Query

from sqlalchemy.orm import Session

from database import get_db

from models import User

from auth import get_current_user

from commerce_schemas import SearchFilters

from commerce_service import (
    search_restaurants,
    get_menu
)


router = APIRouter(
    prefix="/api",
    tags=["Commerce"]
)


# Search restaurants
@router.get("/restaurants/search")
def search_restaurants_api(
    filters: Annotated[SearchFilters, Query()],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    return search_restaurants(
        db,
        user.id,
        filters
    )


# Retrieve restaurant menu
@router.get("/restaurants/{restaurant_id}/menu")
def get_menu_api(
    restaurant_id: str,
    filters: Annotated[SearchFilters, Query()],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    return get_menu(
        db,
        user.id,
        restaurant_id,
        filters
    )