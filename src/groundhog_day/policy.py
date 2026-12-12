"""Policy, path containment, and digest-bound ActionIntent enforcement."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import ActionIntent


class PolicyError(ValueError):
    """Raised when a path or mutating action violates safety policy."""


def canonical_json(data: Any) -> str:
    """Serialize data deterministically for hashing and JSON-LD export."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_payload_digest(action: str, target: str, payload: Any) -> str:
    """Compute SHA-256 digest binding action, target, and canonical payload."""
    body = canonical_json({"action": action, "target": target, "payload": payload})
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def resolve_safe_path(base_dir: Path, requested: str | Path) -> Path:
    """Resolve a path strictly within base_dir, rejecting traversal escapes."""
    base_resolved = base_dir.resolve()
    candidate = Path(requested)
    if not candidate.is_absolute():
        candidate = base_resolved / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(base_resolved)
    except ValueError as exc:
        raise PolicyError(
            f"Path escape blocked: '{resolved}' is outside workspace '{base_resolved}'."
        ) from exc
    return resolved


def create_action_intent(
    action: str,
    target: str,
    payload: Any,
    *,
    dry_run: bool = True,
    allow_write: bool = False,
) -> ActionIntent:
    """Create a digest-bound ActionIntent. Mutations require allow_write=True and dry_run=False."""
    digest = compute_payload_digest(action, target, payload)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if dry_run:
        return ActionIntent(
            action=action,
            target=target,
            payload_digest=digest,
            dry_run=True,
            approved=False,
            reason="Dry-run mode active: preview only, no state mutated.",
            created_at=timestamp,
        )
    if not allow_write:
        return ActionIntent(
            action=action,
            target=target,
            payload_digest=digest,
            dry_run=False,
            approved=False,
            reason="Read-only default: explicit write authorization required.",
            created_at=timestamp,
        )
    return ActionIntent(
        action=action,
        target=target,
        payload_digest=digest,
        dry_run=False,
        approved=True,
        reason="Authorized digest-bound mutation.",
        created_at=timestamp,
    )


def verify_action_intent(intent: ActionIntent, payload: Any) -> bool:
    """Verify that an ActionIntent matches its payload digest and is approved."""
    expected = compute_payload_digest(intent.action, intent.target, payload)
    return intent.approved and not intent.dry_run and intent.payload_digest == expected
