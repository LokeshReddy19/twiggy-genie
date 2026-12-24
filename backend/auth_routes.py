import os
import uuid
import secrets

from fastapi import APIRouter, Depends, HTTPException

from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db

from models import User, UserProfile, Cart, CartItem

from schemas import (
    SignupRequest,
    LoginRequest,
    ProfileInput,
    TokenResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    CITY_COORDINATES
)

from auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    DUMMY_HASH
)


router = APIRouter(
    prefix="/api",
    tags=["Authentication"]
)


# Prepare profile data
def prepare_profile(data):

    profile_data = data.model_dump()

    if profile_data["lat"] is None:

        lat, lng = CITY_COORDINATES[data.city]

        profile_data["lat"] = lat
        profile_data["lng"] = lng

    return profile_data


# Create user and profile
def create_account(db, name, email, password, profile_data):

    try:

        user = User(
            name=name,
            email=email,
            password_hash=hash_password(password)
        )

        db.add(user)
        db.flush()

        profile = UserProfile(
            user_id=user.id,
            **profile_data
        )

        db.add(profile)

        db.commit()
        db.refresh(user)

        return user

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Account could not be created"
        )

    except Exception:

        db.rollback()

        raise


# Signup
@router.post(
    "/auth/signup",
    response_model=TokenResponse,
    status_code=201
)
def signup(
    data: SignupRequest,
    db: Session = Depends(get_db)
):

    email = str(data.email).strip().lower()

    existing_user = db.scalar(
        select(User).where(User.email == email)
    )

    if existing_user:

        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    user = create_account(
        db,
        data.name,
        email,
        data.password,
        prepare_profile(data.profile)
    )

    return {
        "token": create_access_token(user.id),
        "token_type": "bearer"
    }


# Login
@router.post(
    "/auth/login",
    response_model=TokenResponse
)
def login(
    data: LoginRequest,
    db: Session = Depends(get_db)
):

    email = str(data.email).strip().lower()

    user = db.scalar(
        select(User).where(User.email == email)
    )

    stored_hash = (
        user.password_hash if user else DUMMY_HASH
    )

    password_valid = verify_password(
        data.password,
        stored_hash
    )

    if not user or not password_valid:

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    return {
        "token": create_access_token(user.id),
        "token_type": "bearer"
    }


# Get user profile
@router.get("/profile")
def get_profile(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    profile = db.get(UserProfile, user.id)

    if profile is None:

        raise HTTPException(
            status_code=404,
            detail="Profile not found"
        )

    return {
        "user_id": user.id,
        "name": user.name,
        "email": user.email,
        "city": profile.city,
        "address": profile.address,
        "lat": profile.lat,
        "lng": profile.lng,
        "diet": profile.diet,
        "allergens": profile.allergens,
        "budget": float(profile.budget)
    }


# Update user profile
@router.put("/profile")
def update_profile(
    data: ProfileInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    profile = db.scalar(
        select(UserProfile)
        .where(UserProfile.user_id == user.id)
        .with_for_update()
    )

    if profile is None:

        raise HTTPException(
            status_code=404,
            detail="Profile not found"
        )

    updated_data = prepare_profile(data)

    changed = any(
        getattr(profile, key) != value
        for key, value in updated_data.items()
    )

    for key, value in updated_data.items():

        setattr(profile, key, value)

    cart_reset = False

    if changed:

        cart = db.scalar(
            select(Cart)
            .where(Cart.user_id == user.id)
            .with_for_update()
        )

        if cart:

            db.execute(
                delete(CartItem).where(
                    CartItem.cart_id == cart.id
                )
            )

            cart.version += 1
            cart.budget_limit = None
            cart.constraints = {}

            cart_reset = True

    db.commit()

    return {
        "message": "Profile updated successfully",
        "cart_reset": cart_reset
    }


# Mandatory evaluation token endpoint
@router.post(
    "/eval/token",
    response_model=EvalTokenResponse
)
def create_eval_token(
    data: EvalTokenRequest,
    db: Session = Depends(get_db)
):

    if os.getenv("ENABLE_EVAL_TOKEN", "true").lower() != "true":
        raise HTTPException(404, "Evaluation disabled")
    unique_id = uuid.uuid4().hex

    email = f"eval_{unique_id}@example.invalid"

    password = secrets.token_urlsafe(32)

    lat, lng = CITY_COORDINATES[data.city]

    profile_data = {
        **data.model_dump(),
        "address": f"Evaluation address, {data.city}",
        "lat": lat,
        "lng": lng
    }

    user = create_account(
        db,
        "Evaluation User",
        email,
        password,
        profile_data
    )

    return {
        "token": create_access_token(user.id)
    }