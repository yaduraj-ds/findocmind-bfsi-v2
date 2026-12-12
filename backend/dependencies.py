from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from core.auth import decode_access_token, has_permission, record_audit_event, to_user_context
from core.database import get_db
from core.models import User
from core.schemas import UserContext

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> UserContext:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token missing.",
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(str(payload.get("sub")))
    except (jwt.PyJWTError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or does not exist.",
        )

    return to_user_context(user)


def require_permission(permission: str) -> Callable[..., UserContext]:
    def _checker(
        current_user: Annotated[UserContext, Depends(get_current_user)],
        db: Annotated[Session, Depends(get_db)],
    ) -> UserContext:
        if not has_permission(current_user.role, permission):
            record_audit_event(
                db=db,
                user_email=current_user.email,
                user_role=current_user.role.value,
                action=f"permission:{permission}",
                status="denied",
                details="Insufficient role privileges.",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role.value}' lacks '{permission}' permission.",
            )
        return current_user

    return _checker