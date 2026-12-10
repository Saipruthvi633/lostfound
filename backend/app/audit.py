"""Immutable audit logging and idempotency persistence helpers."""

import json
import sqlite3
import uuid
from typing import Any

from app.db import utc_now_iso
from app.security import Actor, AppError


def record_audit(
    conn: sqlite3.Connection,
    actor: Actor,
    action: str,
    entity_type: str,
    entity_id: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> str:
    """Append an immutable audit event in the active DB transaction."""
    audit_id = f"aud_{uuid.uuid4().hex[:12]}"
    conn.execute(
        """
        INSERT INTO audit_events (
            id, actor_id, actor_role, action, entity_type, entity_id,
            before_json, after_json, occurred_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            audit_id,
            actor.id,
            actor.role,
            action,
            entity_type,
            entity_id,
            json.dumps(before, default=str) if before is not None else None,
            json.dumps(after, default=str) if after is not None else None,
            utc_now_iso(),
        ),
    )
    return audit_id


def check_idempotency(
    conn: sqlite3.Connection,
    key: str | None,
    endpoint: str,
    actor_id: str,
) -> tuple[int, Any] | None:
    """Return prior (status_code, response_body) for a repeated key, or raise 409 on mismatch."""
    if not key:
        return None
    row = conn.execute(
        "SELECT endpoint, actor_id, status_code, response_json FROM idempotency_keys WHERE idempotency_key = ?",
        (key,),
    ).fetchone()
    if not row:
        return None
    if row["endpoint"] != endpoint or row["actor_id"] != actor_id:
        raise AppError(
            status_code=409,
            code="IDEMPOTENCY_KEY_CONFLICT",
            message="Idempotency-Key already used for a different endpoint or actor.",
        )
    return int(row["status_code"]), json.loads(row["response_json"])


def save_idempotency(
    conn: sqlite3.Connection,
    key: str | None,
    endpoint: str,
    actor_id: str,
    status_code: int,
    payload: Any,
) -> None:
    """Persist idempotency outcome inside the same transaction."""
    if not key:
        return
    conn.execute(
        """
        INSERT INTO idempotency_keys (
            idempotency_key, endpoint, actor_id, status_code, response_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            key,
            endpoint,
            actor_id,
            status_code,
            json.dumps(payload, default=str),
            utc_now_iso(),
        ),
    )

