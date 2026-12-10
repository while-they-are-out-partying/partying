"""Compact CBOR release token (<= 200 bytes), offline verification, and event sync."""

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import cbor2
from sqlalchemy.orm import Session

from app.database import utcnow
from app.models.audit import OfflineRetrievalEvent
from app.models.paper import Assignment, Paper, ReleaseRequest
from app.models.user import ExaminationCenter, User
from app.services.audit_service import record_audit_event
from app.services.cryptography_service import (
    b64u_d,
    b64u_e,
    decrypt_secret_at_rest,
    derive_center_wrap_mask,
    get_release_authority_keypair,
    sign_ed25519_key,
    verify_ed25519,
    verify_ed25519_raw,
    xor_bytes,
)

MAX_COMPACT_TOKEN_BYTES = 200
TOKEN_VERSION = 1
DEFAULT_TOKEN_VALIDITY_SECONDS = 6 * 3600


class CompactTokenError(Exception):
    """Raised when compact release token generation or verification fails."""


def build_compact_release_token(
    paper_id: int,
    center: ExaminationCenter,
    release_request_id: int,
    scheduled_release_at: datetime,
    paper_key: bytes,
    validity_seconds: int = DEFAULT_TOKEN_VALIDITY_SECONDS,
) -> Tuple[str, int]:
    """Create a CBOR-serialized, Ed25519-signed release token strictly <= 200 bytes.

    Wire format (CBOR array of 8 elements):
      [0] v   (int):    protocol version (1)
      [1] pid (int):    paper_id
      [2] cid (int):    center_id
      [3] rid (int):    release_request_id
      [4] nbf (int):    scheduled_release_at UTC epoch seconds
      [5] exp (int):    token expiry UTC epoch seconds
      [6] km  (bytes):  32-byte paper_key XOR center_wrap_mask
      [7] sig (bytes):  64-byte Ed25519 signature over CBOR(elements 0..6)

    Typical serialized size: ~117-122 bytes (well within the 200-byte limit).
    """
    if len(paper_key) != 32:
        raise CompactTokenError("Paper key must be exactly 32 bytes.")

    center_secret = decrypt_secret_at_rest(
        center.credential_secret_enc,
        f"center-cred:{center.user_id}".encode("utf-8"),
    )
    mask = derive_center_wrap_mask(
        center_secret, paper_id, center.id, release_request_id
    )
    wrapped_key = xor_bytes(paper_key, mask)

    nbf_epoch = int(scheduled_release_at.replace(tzinfo=None).timestamp())
    # Ensure UTC epoch conversion without local timezone shift
    from datetime import timezone

    nbf_epoch = int(scheduled_release_at.replace(tzinfo=timezone.utc).timestamp())
    exp_epoch = nbf_epoch + validity_seconds

    header_fields = [
        TOKEN_VERSION,
        paper_id,
        center.id,
        release_request_id,
        nbf_epoch,
        exp_epoch,
        wrapped_key,
    ]
    unsigned_bytes = cbor2.dumps(header_fields)

    release_priv, _ = get_release_authority_keypair()
    signature = sign_ed25519_key(release_priv, unsigned_bytes)

    full_cbor = cbor2.dumps(header_fields + [signature])
    token_len = len(full_cbor)
    if token_len > MAX_COMPACT_TOKEN_BYTES:
        raise CompactTokenError(
            f"Serialized compact release token is {token_len} bytes, exceeding {MAX_COMPACT_TOKEN_BYTES} bytes."
        )

    return b64u_e(full_cbor), token_len


def verify_compact_release_token(
    token_b64u: str,
    expected_paper_id: Optional[int] = None,
    expected_center_id: Optional[int] = None,
    expected_release_request_id: Optional[int] = None,
    authoritative_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Decode and cryptographically verify a CBOR compact release token."""
    try:
        raw_bytes = b64u_d(token_b64u.strip())
    except Exception as exc:
        raise CompactTokenError("Malformed base64url compact token.") from exc

    if len(raw_bytes) > MAX_COMPACT_TOKEN_BYTES:
        raise CompactTokenError(
            f"Token size {len(raw_bytes)} exceeds maximum {MAX_COMPACT_TOKEN_BYTES} bytes."
        )

    try:
        decoded = cbor2.loads(raw_bytes)
    except Exception as exc:
        raise CompactTokenError("Invalid CBOR structure in compact token.") from exc

    if not isinstance(decoded, list) or len(decoded) != 8:
        raise CompactTokenError("Compact token must be an 8-element CBOR array.")

    ver, pid, cid, rid, nbf, exp, km, sig = decoded
    if ver != TOKEN_VERSION:
        raise CompactTokenError(f"Unsupported token version: {ver}")
    if not isinstance(km, (bytes, bytearray)) or len(km) != 32:
        raise CompactTokenError("Invalid wrapped key material length.")
    if not isinstance(sig, (bytes, bytearray)) or len(sig) != 64:
        raise CompactTokenError("Invalid Ed25519 signature length.")

    unsigned_bytes = cbor2.dumps([ver, pid, cid, rid, nbf, exp, bytes(km)])
    _, release_pub_b64 = get_release_authority_keypair()
    if not verify_ed25519_raw(release_pub_b64, unsigned_bytes, bytes(sig)):
        raise CompactTokenError("Compact release token Ed25519 signature verification failed.")

    if expected_paper_id is not None and pid != expected_paper_id:
        raise CompactTokenError("Token paper_id does not match requested paper.")
    if expected_center_id is not None and cid != expected_center_id:
        raise CompactTokenError("Token center_id does not match requesting center.")
    if expected_release_request_id is not None and rid != expected_release_request_id:
        raise CompactTokenError("Token release_request_id does not match release request.")

    from datetime import timezone

    now_dt = authoritative_now if authoritative_now is not None else utcnow()
    if now_dt.tzinfo is None:
        now_epoch = int(now_dt.replace(tzinfo=timezone.utc).timestamp())
    else:
        now_epoch = int(now_dt.timestamp())

    if now_epoch < nbf:
        raise CompactTokenError(
            f"Token is not yet valid (nbf={nbf}, current_utc={now_epoch})."
        )
    if now_epoch > exp:
        raise CompactTokenError(
            f"Token has expired (exp={exp}, current_utc={now_epoch})."
        )

    return {
        "valid": True,
        "byte_size": len(raw_bytes),
        "version": ver,
        "paper_id": pid,
        "center_id": cid,
        "release_request_id": rid,
        "nbf": nbf,
        "exp": exp,
        "wrapped_key_bytes": bytes(km),
    }


def sync_offline_events(
    db: Session,
    center: ExaminationCenter,
    actor: User,
    events: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Synchronize queued offline retrieval events, verifying center signatures and duplicates."""
    accepted = 0
    duplicates = 0
    rejected = 0
    results: List[Dict[str, Any]] = []

    # Sort deterministically by client_timestamp to preserve ordering
    ordered = sorted(events, key=lambda e: str(e.get("client_timestamp", "")))

    for ev in ordered:
        ev_uuid = str(ev.get("event_uuid", "")).strip()
        paper_id = ev.get("paper_id")
        release_request_id = ev.get("release_request_id")
        event_type = str(ev.get("event_type", "")).strip()
        client_ts_raw = str(ev.get("client_timestamp", "")).strip()
        sig_b64 = str(ev.get("signature_b64", "")).strip()
        meta = ev.get("metadata") or {}

        if not ev_uuid or not paper_id or not event_type or not client_ts_raw:
            rejected += 1
            results.append({"event_uuid": ev_uuid, "status": "rejected", "reason": "Missing required fields"})
            continue

        existing = (
            db.query(OfflineRetrievalEvent)
            .filter(OfflineRetrievalEvent.event_uuid == ev_uuid)
            .first()
        )
        if existing:
            duplicates += 1
            results.append({"event_uuid": ev_uuid, "status": "duplicate", "reason": "Event already synced"})
            continue

        # Parse ISO timestamp
        try:
            parsed_ts = datetime.fromisoformat(client_ts_raw.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            rejected += 1
            results.append({"event_uuid": ev_uuid, "status": "rejected", "reason": "Invalid client_timestamp format"})
            continue

        # Verify assignment exists for this center & paper
        assignment = (
            db.query(Assignment)
            .filter(Assignment.paper_id == int(paper_id), Assignment.center_id == center.id)
            .first()
        )
        if not assignment:
            rejected += 1
            results.append({"event_uuid": ev_uuid, "status": "rejected", "reason": "Center not assigned to this paper"})
            continue

        # Canonical signed message: event_uuid|center_id|paper_id|event_type|client_timestamp_iso
        canonical_msg = (
            f"{ev_uuid}|{center.id}|{paper_id}|{event_type}|{client_ts_raw}".encode("utf-8")
        )
        sig_ok = verify_ed25519(center.public_key_b64, canonical_msg, sig_b64)
        if not sig_ok:
            rejected += 1
            results.append(
                {
                    "event_uuid": ev_uuid,
                    "status": "rejected",
                    "reason": "Invalid Ed25519 center event signature",
                }
            )
            continue

        record = OfflineRetrievalEvent(
            event_uuid=ev_uuid,
            center_id=center.id,
            paper_id=int(paper_id),
            release_request_id=int(release_request_id) if release_request_id else None,
            event_type=event_type,
            client_timestamp=parsed_ts,
            synced_at=utcnow(),
            signature_b64=sig_b64,
            signature_valid=True,
            metadata_json=meta,
        )
        db.add(record)

        if event_type == "offline_unlocked" and assignment.status != "retrieved":
            assignment.status = "retrieved"

        record_audit_event(
            db,
            actor=actor,
            action="offline_event_synced",
            entity_type="offline_retrieval_event",
            entity_id=ev_uuid,
            metadata={
                "center_id": center.id,
                "paper_id": paper_id,
                "event_type": event_type,
                "client_timestamp": client_ts_raw,
            },
        )
        accepted += 1
        results.append({"event_uuid": ev_uuid, "status": "accepted"})

    db.commit()
    return {
        "accepted": accepted,
        "duplicates": duplicates,
        "rejected": rejected,
        "results": results,
    }
