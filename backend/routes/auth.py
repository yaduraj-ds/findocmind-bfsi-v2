from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.dependencies import get_current_user, require_permission
from core.auth import (
    authenticate_user,
    create_access_token,
    hash_password,
    record_audit_event,
)
from core.database import get_db
from core.models import User
from core.schemas import (
    LoginRequest,
    TokenResponse,
    UserContext,
    UserCreateRequest,
    UserResponse,
    UserRoleUpdateRequest,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication & RBAC"])


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    user = authenticate_user(db, payload.email, payload.password)
    if not user:
        record_audit_event(
            db=db,
            user_email=payload.email.lower().strip(),
            user_role="unknown",
            action="auth:login",
            status="failed",
            details="Invalid credentials or inactive account.",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(user)
    record_audit_event(
        db=db,
        user_email=user.email,
        user_role=user.role.value,
        action="auth:login",
        status="success",
    )
    return TokenResponse(access_token=token, user=user)


@router.get("/me", response_model=UserContext)
def get_me(
    current_user: Annotated[UserContext, Depends(get_current_user)],
) -> UserContext:
    return current_user


@router.get("/users", response_model=list[UserResponse])
def list_users(
    _admin: Annotated[UserContext, Depends(require_permission("manage_users"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[User]:
    return list(db.scalars(select(User).order_by(User.id)).all())


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    admin: Annotated[UserContext, Depends(require_permission("manage_users"))],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    normalized_email = payload.email.lower().strip()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=payload.role.value,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    record_audit_event(
        db=db,
        user_email=admin.email,
        user_role=admin.role.value,
        action="auth:create_user",
        status="success",
        details=f"Created {user.email} with role {user.role}.",
    )
    return user


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user_role(
    user_id: int,
    payload: UserRoleUpdateRequest,
    admin: Annotated[UserContext, Depends(require_permission("manage_users"))],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.role = payload.role.value
    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)

    record_audit_event(
        db=db,
        user_email=admin.email,
        user_role=admin.role.value,
        action="auth:update_user",
        status="success",
        details=f"Updated {user.email} -> role={user.role}, active={user.is_active}.",
    )
    return user