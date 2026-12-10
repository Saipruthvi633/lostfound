"""Server-side authentication, RBAC, organization scoping, and structured app errors."""

from dataclasses import dataclass
from typing import Iterable
import sqlite3
from fastapi import Depends, Header

from app.db import db_session


class AppError(Exception):
    """Domain error mapped to the unified API ErrorResponse envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, str | None]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or []


@dataclass(frozen=True)
class Actor:
    """Authenticated user context loaded from database."""

    id: str
    display_name: str
    role: str
    organization_id: str
    status: str


def _resolve_user_id(
    x_user_id: str | None,
    authorization: str | None,
) -> str:
    if x_user_id:
        return x_user_id.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    raise AppError(
        status_code=401,
        code="UNAUTHORIZED",
        message="Authentication required. Provide X-User-Id or Bearer token.",
    )


def load_actor(conn: sqlite3.Connection, user_id: str) -> Actor:
    row = conn.execute(
        "SELECT id, display_name, role, organization_id, status FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if not row:
        raise AppError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message=f"Unknown user identity '{user_id}'.",
        )
    if row["status"] != "active":
        raise AppError(
            status_code=403,
            code="USER_DISABLED",
            message="User account is disabled.",
        )
    return Actor(
        id=row["id"],
        display_name=row["display_name"],
        role=row["role"],
        organization_id=row["organization_id"],
        status=row["status"],
    )


def get_current_actor(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> Actor:
    """FastAPI dependency resolving the authenticated actor from DB."""
    user_id = _resolve_user_id(x_user_id, authorization)
    with db_session() as conn:
        return load_actor(conn, user_id)


def require_roles(actor: Actor, allowed_roles: Iterable[str], action_name: str) -> None:
    """Enforce server-side role permissions; raise 403 on unauthorized action."""
    if actor.role not in set(allowed_roles):
        raise AppError(
            status_code=403,
            code="FORBIDDEN",
            message=(
                f"Role '{actor.role}' is not permitted to perform '{action_name}'. "
                f"Allowed roles: {', '.join(sorted(allowed_roles))}."
            ),
        )

