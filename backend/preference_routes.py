import httpx
from fastapi import APIRouter, Depends, HTTPException

from chat_routes import get_authenticated_identity
from preference_service import get_meal_period, get_preference_memory

router = APIRouter(prefix="/api/preferences", tags=["Preferences"])


@router.get("")
async def get_preferences(identity=Depends(get_authenticated_identity)):
    try:
        preferences = await get_preference_memory(identity[1])
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Order history unavailable") from exc
    return {**preferences, "meal_period": get_meal_period()}
