from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import BadRequestException
from app.core.logging import logger
from app.core.rate_limit import get_client_ip, login_limiter, signup_limiter
from app.core.security import create_access_token
from app.models.user import User
from app.repositories.user_repo import UserRepository
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    data: RegisterRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
):
    """Register a new user account."""
    ip = get_client_ip(request)
    if not await signup_limiter.check(ip):
        logger.warning("Signup rate limit exceeded for IP: {}", ip)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many registration attempts. Please try again later.",
        )

    existing = await UserRepository.get_by_username(session, data.username)
    if existing:
        raise BadRequestException("Username already taken")

    existing_email = await UserRepository.get_by_email(session, data.email)
    if existing_email:
        raise BadRequestException("Email already registered")

    user = await UserRepository.create(
        session,
        username=data.username,
        email=data.email,
        password=data.password,
    )
    await session.commit()

    logger.info("New user registered: '{}' (id={})", user.username, user.id)
    return user


@router.post("/login", response_model=TokenResponse)
async def login(
    data: LoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
):
    """Authenticate and receive a JWT token."""
    ip = get_client_ip(request)

    # Check if IP is locked out
    if await login_limiter.is_locked(ip):
        logger.warning("Login attempt from locked IP: {}", ip)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please try again in 15 minutes.",
        )

    user = await UserRepository.authenticate(
        session, data.username, data.password
    )
    if user is None:
        remaining = await login_limiter.record_failure(ip)
        if remaining > 0:
            detail = f"Invalid username or password ({remaining} attempts remaining)"
        else:
            detail = "Too many failed login attempts. Please try again in 15 minutes."
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
        )

    await login_limiter.record_success(ip)
    token = create_access_token({"sub": user.id, "role": user.role})
    logger.info("User logged in: '{}' (id={})", user.username, user.id)
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserOut)
async def get_me(
    current_user: User = Depends(get_current_user),
):
    """Get current authenticated user info."""
    return current_user
