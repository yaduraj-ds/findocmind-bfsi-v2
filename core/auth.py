from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.config import get_settings
from core.models import AuditLog, User
from core.schemas import AccessLevel, Role, UserContext

ROLE_ACCESS_LEVELS: dict[Role, set[AccessLevel]] = {
    Role.CUSTOMER_SUPPORT: {AccessLevel.PUBLIC},
    Role.UNDERWRITER_ANALYST: {AccessLevel.PUBLIC, AccessLevel.INTERNAL},
    Role.COMPLIANCE_AUDITOR: {
        AccessLevel.PUBLIC,
        AccessLevel.INTERNAL,
        AccessLevel.RESTRICTED,
    },
    Role.ADMIN: {
        AccessLevel.PUBLIC,
        AccessLevel.INTERNAL,
        AccessLevel.RESTRICTED,
        AccessLevel.CONFIDENTIAL,
    },
}

ROLE_PERMISSIONS: dict[Role, set[str]] = {
    Role.CUSTOMER_SUPPORT: {"query"},
    Role.UNDERWRITER_ANALYST: {"query", "view_docs", "run_eval"},
    Role.COMPLIANCE_AUDITOR: {"query", "view_docs", "run_eval", "view_audit"},
    Role.ADMIN: {
        "query",
        "view_docs",
        "run_eval",
        "view_audit",
        "manage_docs",
        "manage_users",
    },
}

DEFAULT_USERS: list[tuple[str, str, str, Role]] = [
    ("support@apexbfsi.local", "Riya Sharma", "Support@123", Role.CUSTOMER_SUPPORT),
    ("analyst@apexbfsi.local", "Arjun Mehta", "Analyst@123", Role.UNDERWRITER_ANALYST),
    ("auditor@apexbfsi.local", "Anand Kulkarni", "Auditor@123", Role.COMPLIANCE_AUDITOR),
    ("admin@apexbfsi.local", "System Admin", "Admin@123", Role.ADMIN),
]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_access_token(user: UserContext) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user.user_id),
        "email": user.email,
        "role": user.role.value,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, object]:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])


def has_permission(role: Role, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())


def allowed_roles_for_level(access_level: AccessLevel) -> list[str]:
    return [role.value for role, levels in ROLE_ACCESS_LEVELS.items() if access_level in levels]


def to_user_context(user: User) -> UserContext:
    return UserContext(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=Role(user.role),
        is_active=user.is_active,
    )


def authenticate_user(db: Session, email: str, password: str) -> UserContext | None:
    user = db.scalar(select(User).where(User.email == email.lower().strip()))
    if not user or not user.is_active:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return to_user_context(user)


def record_audit_event(
    db: Session,
    user_email: str,
    user_role: str,
    action: str,
    status: str,
    details: str = "",
) -> None:
    event = AuditLog(
        user_email=user_email,
        user_role=user_role,
        action=action,
        status=status,
        details=details,
    )
    db.add(event)
    db.commit()


def seed_default_users(db: Session) -> None:
    existing_emails = set(db.scalars(select(User.email)).all())
    added = False
    for email, full_name, password, role in DEFAULT_USERS:
        if email not in existing_emails:
            db.add(
                User(
                    email=email,
                    full_name=full_name,
                    hashed_password=hash_password(password),
                    role=role.value,
                    is_active=True,
                )
            )
            added = True
    if added:
        db.commit()