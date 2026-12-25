from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth import create_access_token, get_current_user, hash_password, verify_password
from app.config import get_city_coords
from app.db import get_db
from app.models import User
from app.schemas import (
    EvalTokenRequest,
    LoginRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    SignupRequest,
    TokenResponse,
)

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(payload: SignupRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    existing = await db.execute(select(User).where(User.email == payload.email.lower()))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    lat, lng = get_city_coords(payload.city)
    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        name=payload.name,
        city=payload.city,
        address=payload.address,
        lat=lat,
        lng=lng,
        diet=payload.diet,
        allergens=[a.strip().lower() for a in payload.allergens],
        budget=payload.budget,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return TokenResponse(token=create_access_token(user.id))


@router.post("/auth/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return TokenResponse(token=create_access_token(user.id))


@router.post("/eval/token", response_model=TokenResponse)
async def create_eval_token(payload: EvalTokenRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    lat, lng = get_city_coords(payload.city)
    uid = str(uuid4())
    user = User(
        id=uid,
        email=f"eval-{uid}@twiggy.local",
        password_hash=hash_password(uid),
        name=f"Eval User ({payload.city})",
        city=payload.city,
        address=payload.address or f"MG Road, {payload.city}",
        lat=lat,
        lng=lng,
        diet=payload.diet,
        allergens=[a.strip().lower() for a in payload.allergens],
        budget=payload.budget,
        is_eval_user=True,
    )
    db.add(user)
    await db.commit()
    return TokenResponse(token=create_access_token(user.id))


@router.get("/profile", response_model=ProfileResponse)
async def get_profile(user: User = Depends(get_current_user)) -> ProfileResponse:
    return ProfileResponse.model_validate(user)


@router.patch("/profile", response_model=ProfileResponse)
async def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProfileResponse:
    if payload.name is not None:
        user.name = payload.name
    if payload.city is not None:
        user.city = payload.city
        user.lat, user.lng = get_city_coords(payload.city)
    if payload.address is not None:
        user.address = payload.address
    if payload.diet is not None:
        user.diet = payload.diet
    if payload.allergens is not None:
        user.allergens = [a.strip().lower() for a in payload.allergens]
    if payload.budget is not None:
        user.budget = payload.budget

    await db.commit()
    await db.refresh(user)
    return ProfileResponse.model_validate(user)
