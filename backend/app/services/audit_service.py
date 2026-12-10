"""Tamper-evident SHA-256 hash-chain audit logging and Ed25519 signed checkpoints."""

import json
import secrets
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.database import utcnow
from app.models.audit import AuditCheckpoint, AuditLog, AuditTamperSnapshot
from app.models.user import User
from app.services.cryptography_service import (
    b64e,
    get_audit_authority_keypair,
    sha256_hex,
    sign_ed25519_key,
    verify_ed25519,
)

GENESIS_HASH = "0" * 64


def _canonical_event_payload(
    event_uuid: str,
    actor_id: Optional[int],
    actor_email: Optional[str],
    actor_role: Optional[str],
    action: str,
    entity_type: str,
    entity_id: Optional[str],
    timestamp: datetime,
    metadata_json: Dict[str, Any],
) -> str:
    payload = {
        "event_uuid": event_uuid,
        "actor_id": actor_id,
        "actor_email": actor_email,
        "actor_role": actor_role,
        "action": action,
        "entity_type": entity_type,
        "entity_id": str(entity_id) if entity_id is not None else None,
        "timestamp": timestamp.replace(microsecond=0).isoformat() + "Z",
        "metadata": metadata_json or {},
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def compute_event_hash(prev_hash: str, log_entry: AuditLog) -> str:
    canonical = _canonical_event_payload(
        event_uuid=log_entry.event_uuid,
        actor_id=log_entry.actor_id,
        actor_email=log_entry.actor_email,
        actor_role=log_entry.actor_role,
        action=log_entry.action,
        entity_type=log_entry.entity_type,
        entity_id=log_entry.entity_id,
        timestamp=log_entry.timestamp,
        metadata_json=log_entry.metadata_json,
    )
    return sha256_hex(f"{prev_hash}|{canonical}".encode("utf-8"))


def record_audit_event(
    db: Session,
    actor: Optional[User],
    action: str,
    entity_type: str,
    entity_id: Optional[Any] = None,
    metadata: Optional[Dict[str, Any]] = None,
    create_checkpoint: bool = False,
) -> AuditLog:
    """Append an event to the SHA-256 hash chain and optionally seal a signed checkpoint."""
    last_log = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
    prev_hash = last_log.current_hash if last_log else GENESIS_HASH

    ts = utcnow().replace(microsecond=0)
    ev_uuid = str(uuid.uuid4())
    meta = metadata or {}

    log = AuditLog(
        event_uuid=ev_uuid,
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else "system",
        actor_role=actor.role if actor else "system",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        timestamp=ts,
        metadata_json=meta,
        prev_hash=prev_hash,
        current_hash="",
    )
    log.current_hash = compute_event_hash(prev_hash, log)
    db.add(log)
    db.flush()

    total_count = db.query(AuditLog).count()
    if create_checkpoint or total_count % 25 == 0:
        create_audit_checkpoint(db, latest_log=log, total_count=total_count)

    return log


def _checkpoint_message(
    last_log_id: int, last_event_hash: str, event_count: int, created_at: datetime
) -> bytes:
    ts_str = created_at.replace(microsecond=0).isoformat() + "Z"
    return f"{last_log_id}|{last_event_hash}|{event_count}|{ts_str}".encode("utf-8")


def create_audit_checkpoint(
    db: Session,
    latest_log: Optional[AuditLog] = None,
    total_count: Optional[int] = None,
) -> Optional[AuditCheckpoint]:
    if latest_log is None:
        latest_log = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
    if latest_log is None:
        return None
    if total_count is None:
        total_count = db.query(AuditLog).count()

    now = utcnow().replace(microsecond=0)
    priv_key, _ = get_audit_authority_keypair()
    msg = _checkpoint_message(
        latest_log.id, latest_log.current_hash, total_count, now
    )
    sig_b64 = b64e(sign_ed25519_key(priv_key, msg))

    cp = AuditCheckpoint(
        last_log_id=latest_log.id,
        last_event_hash=latest_log.current_hash,
        event_count=total_count,
        signature_b64=sig_b64,
        created_at=now,
    )
    db.add(cp)
    db.flush()
    return cp


def verify_audit_chain(db: Session) -> Dict[str, Any]:
    """Verify the entire SHA-256 audit hash chain and all signed Ed25519 checkpoints."""
    logs: List[AuditLog] = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
    checkpoints: List[AuditCheckpoint] = (
        db.query(AuditCheckpoint).order_by(AuditCheckpoint.id.asc()).all()
    )
    _, audit_pub_b64 = get_audit_authority_keypair()

    expected_prev = GENESIS_HASH
    first_failure_id: Optional[int] = None
    failure_reason: Optional[str] = None
    affected_events: List[Dict[str, Any]] = []
    log_by_id: Dict[int, AuditLog] = {}

    for log in logs:
        log_by_id[log.id] = log
        prev_mismatch = log.prev_hash != expected_prev
        recomputed = compute_event_hash(log.prev_hash, log)
        hash_mismatch = recomputed != log.current_hash

        if prev_mismatch or hash_mismatch:
            reason_parts = []
            if prev_mismatch:
                reason_parts.append("previous hash link mismatch")
            if hash_mismatch:
                reason_parts.append("stored event hash does not match recomputed SHA-256")
            reason = "; ".join(reason_parts)

            if first_failure_id is None:
                first_failure_id = log.id
                failure_reason = (
                    f"Integrity failure at AuditLog #{log.id} ({log.action}): {reason}"
                )
            affected_events.append(
                {
                    "id": log.id,
                    "event_uuid": log.event_uuid,
                    "action": log.action,
                    "entity_type": log.entity_type,
                    "entity_id": log.entity_id,
                    "reason": reason,
                    "expected_prev_hash": expected_prev,
                    "stored_prev_hash": log.prev_hash,
                    "recomputed_hash": recomputed,
                    "stored_hash": log.current_hash,
                }
            )
        elif first_failure_id is not None:
            # Downstream events remain linked to a compromised chain ancestor
            affected_events.append(
                {
                    "id": log.id,
                    "event_uuid": log.event_uuid,
                    "action": log.action,
                    "entity_type": log.entity_type,
                    "entity_id": log.entity_id,
                    "reason": "downstream of broken hash chain link",
                }
            )

        expected_prev = log.current_hash

    checkpoint_failures: List[Dict[str, Any]] = []
    for cp in checkpoints:
        msg = _checkpoint_message(
            cp.last_log_id, cp.last_event_hash, cp.event_count, cp.created_at
        )
        sig_ok = verify_ed25519(audit_pub_b64, msg, cp.signature_b64)
        target_log = log_by_id.get(cp.last_log_id)
        hash_matches_log = (
            target_log is not None and target_log.current_hash == cp.last_event_hash
        )
        if not sig_ok or not hash_matches_log:
            cp_reason = []
            if not sig_ok:
                cp_reason.append("invalid Ed25519 checkpoint signature")
            if not hash_matches_log:
                cp_reason.append(
                    "checkpoint hash does not match current AuditLog record"
                )
            checkpoint_failures.append(
                {
                    "checkpoint_id": cp.id,
                    "last_log_id": cp.last_log_id,
                    "reason": "; ".join(cp_reason),
                }
            )

    chain_valid = first_failure_id is None and len(checkpoint_failures) == 0
    if first_failure_id is None and checkpoint_failures:
        failure_reason = checkpoint_failures[0]["reason"]

    return {
        "valid": chain_valid,
        "total_logs": len(logs),
        "total_checkpoints": len(checkpoints),
        "audit_authority_public_key_b64": audit_pub_b64,
        "first_failure_log_id": first_failure_id,
        "failure_reason": failure_reason,
        "affected_events": affected_events[:50],
        "affected_count": len(affected_events),
        "checkpoint_failures": checkpoint_failures,
        "security_note": (
            "A SHA-256 hash chain detects localized row tampering, but a privileged DB "
            "attacker could recompute the entire chain unless independently stored or "
            "externalized Ed25519 signed checkpoints are verified."
        ),
    }


def _flip_hex_prefix(hex_str: str) -> str:
    prefix = "0000" if hex_str.startswith("ffff") else "ffff"
    return f"{prefix}{hex_str[4:]}"


def _select_by_strategy(items: List[Any], strategy: str) -> Any:
    if not items:
        return None
    if strategy == "earliest":
        return items[0]
    if strategy == "latest":
        return items[-1]
    if strategy == "middle":
        return items[len(items) // 2]
    return secrets.choice(items)


def _ensure_checkpoint_snapshot(db: Session, cp: AuditCheckpoint) -> None:
    existing = (
        db.query(AuditTamperSnapshot)
        .filter(
            AuditTamperSnapshot.target_type == "checkpoint",
            AuditTamperSnapshot.target_id == cp.id,
        )
        .first()
    )
    if existing is None:
        db.add(
            AuditTamperSnapshot(
                target_type="checkpoint",
                target_id=cp.id,
                original_signature_b64=cp.signature_b64,
            )
        )


def _ensure_log_snapshot(db: Session, log: AuditLog) -> None:
    existing = (
        db.query(AuditTamperSnapshot)
        .filter(
            AuditTamperSnapshot.target_type == "log",
            AuditTamperSnapshot.target_id == log.id,
        )
        .first()
    )
    if existing is None:
        db.add(
            AuditTamperSnapshot(
                target_type="log",
                target_id=log.id,
                original_action=log.action,
                original_metadata_json=dict(log.metadata_json or {}),
                original_prev_hash=log.prev_hash,
                original_current_hash=log.current_hash,
            )
        )


def simulate_tampering(
    db: Session,
    log_id: Optional[int] = None,
    target_type: str = "log",
    checkpoint_id: Optional[int] = None,
    strategy: str = "random",
    tamper_field: str = "metadata",
) -> Dict[str, Any]:
    """Demonstrate tamper detection by altering a chosen audit log or checkpoint."""
    if checkpoint_id is not None or target_type == "checkpoint":
        if checkpoint_id is not None:
            cp = (
                db.query(AuditCheckpoint)
                .filter(AuditCheckpoint.id == checkpoint_id)
                .first()
            )
            if not cp:
                raise ValueError(f"AuditCheckpoint #{checkpoint_id} not found")
        else:
            checkpoints = (
                db.query(AuditCheckpoint).order_by(AuditCheckpoint.id.asc()).all()
            )
            cp = _select_by_strategy(checkpoints, strategy)
            if not cp:
                raise ValueError("No audit checkpoint available to tamper with")

        _ensure_checkpoint_snapshot(db, cp)
        sig = cp.signature_b64 or ""
        corrupted_prefix = "BBBB" if sig.startswith("AAAA") else "AAAA"
        cp.signature_b64 = corrupted_prefix + sig[4:]
        db.commit()
        return {
            "target_type": "checkpoint",
            "tampered_log_id": None,
            "tampered_checkpoint_id": cp.id,
            "last_log_id": cp.last_log_id,
            "action": "checkpoint_signature",
            "tamper_field": "signature_b64",
            "message": (
                f"Simulated unauthorized modification on AuditCheckpoint #{cp.id} "
                "(Ed25519 signature corrupted). Run audit verification to detect the tampering."
            ),
        }

    if log_id is not None:
        target = db.query(AuditLog).filter(AuditLog.id == log_id).first()
        if not target:
            raise ValueError(f"AuditLog #{log_id} not found")
    else:
        logs = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
        if not logs:
            raise ValueError("No audit log entry available to tamper with")
        if strategy == "random":
            tampered_ids = {
                s.target_id
                for s in db.query(AuditTamperSnapshot)
                .filter(AuditTamperSnapshot.target_type == "log")
                .all()
            }
            non_seed = [
                l for l in logs if l.action != "system_seed" and l.id != logs[0].id
            ]
            pool = non_seed or logs
            untampered = [
                l
                for l in pool
                if l.id not in tampered_ids
                and "_tamper_demo" not in (l.metadata_json or {})
            ]
            target = _select_by_strategy(untampered or pool, "random")
        else:
            target = _select_by_strategy(logs, strategy)

    _ensure_log_snapshot(db, target)

    if tamper_field == "action":
        if target.action.endswith("_tampered") or target.action == "tampered_action":
            target.action = "tampered_event"
        else:
            target.action = f"{target.action}_tampered"[:64]
    elif tamper_field == "prev_hash":
        target.prev_hash = _flip_hex_prefix(target.prev_hash)
    elif tamper_field == "current_hash":
        target.current_hash = _flip_hex_prefix(target.current_hash)
    else:
        meta = dict(target.metadata_json or {})
        meta["_tamper_demo"] = f"altered_at_{utcnow().isoformat()}Z"
        target.metadata_json = meta

    db.commit()
    return {
        "target_type": "log",
        "tampered_log_id": target.id,
        "tampered_checkpoint_id": None,
        "action": target.action,
        "tamper_field": tamper_field,
        "message": (
            f"Simulated unauthorized modification ({tamper_field}) on AuditLog #{target.id}. "
            "Run audit verification to detect the broken hash chain."
        ),
    }


def get_tamper_status(db: Session) -> Dict[str, Any]:
    """Return active simulated tampering snapshots (and any legacy _tamper_demo markers)."""
    snapshots = (
        db.query(AuditTamperSnapshot).order_by(AuditTamperSnapshot.id.asc()).all()
    )
    snap_log_ids = {s.target_id for s in snapshots if s.target_type == "log"}
    legacy_logs = [
        l
        for l in db.query(AuditLog).all()
        if l.id not in snap_log_ids and "_tamper_demo" in (l.metadata_json or {})
    ]
    items = [
        {"target_type": s.target_type, "target_id": s.target_id} for s in snapshots
    ] + [{"target_type": "log", "target_id": l.id} for l in legacy_logs]
    return {
        "has_active_tampering": len(items) > 0,
        "active_count": len(items),
        "items": items,
    }


def revert_simulated_tampering(db: Session) -> Dict[str, Any]:
    """Restore all audit logs and checkpoints modified by simulate_tampering."""
    snapshots = (
        db.query(AuditTamperSnapshot).order_by(AuditTamperSnapshot.id.desc()).all()
    )
    reverted_logs: List[int] = []
    reverted_checkpoints: List[int] = []

    for snap in snapshots:
        if snap.target_type == "log":
            log = db.query(AuditLog).filter(AuditLog.id == snap.target_id).first()
            if log:
                if snap.original_action is not None:
                    log.action = snap.original_action
                if snap.original_metadata_json is not None:
                    log.metadata_json = dict(snap.original_metadata_json)
                if snap.original_prev_hash is not None:
                    log.prev_hash = snap.original_prev_hash
                if snap.original_current_hash is not None:
                    log.current_hash = snap.original_current_hash
                reverted_logs.append(log.id)
        elif snap.target_type == "checkpoint":
            cp = (
                db.query(AuditCheckpoint)
                .filter(AuditCheckpoint.id == snap.target_id)
                .first()
            )
            if cp and snap.original_signature_b64 is not None:
                cp.signature_b64 = snap.original_signature_b64
                reverted_checkpoints.append(cp.id)
        db.delete(snap)

    # Also clean up any legacy _tamper_demo metadata entries without a snapshot
    for log in db.query(AuditLog).all():
        meta = dict(log.metadata_json or {})
        if "_tamper_demo" in meta:
            meta.pop("_tamper_demo", None)
            log.metadata_json = meta
            if log.id not in reverted_logs:
                reverted_logs.append(log.id)

    db.commit()
    total_reverted = len(reverted_logs) + len(reverted_checkpoints)
    if total_reverted == 0:
        return {
            "reverted_count": 0,
            "reverted_logs": [],
            "reverted_checkpoints": [],
            "message": "No simulated tampering found to revert.",
        }

    return {
        "reverted_count": total_reverted,
        "reverted_logs": sorted(reverted_logs),
        "reverted_checkpoints": sorted(reverted_checkpoints),
        "message": (
            f"Reverted simulated tampering on {len(reverted_logs)} audit log(s) and "
            f"{len(reverted_checkpoints)} checkpoint(s)."
        ),
    }
