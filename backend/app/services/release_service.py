"""Paper assignment integrity, 3-of-5 trustee approvals, and time-bound paper release."""

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.database import utcnow
from app.models.paper import (
    Approval,
    Assignment,
    Paper,
    ReleaseRequest,
    TrusteeShare,
)
from app.models.user import ExaminationCenter, Trustee, User
from app.services.audit_service import record_audit_event
from app.services.cryptography_service import (
    aes_gcm_decrypt,
    b64e,
    decrypt_secret_at_rest,
    derive_paper_key,
    get_release_authority_keypair,
    sha256_hex,
    sign_ed25519,
    sign_ed25519_key,
    verify_ed25519,
)
from app.services.offline_service import (
    build_compact_release_token,
    verify_compact_release_token,
)
from app.services.shamir_service import reconstruct_secret, verify_share_commitment
from app.services.time_release_service import (
    PrematureReleaseError,
    release_time_secret,
)


class ReleaseWorkflowError(Exception):
    """Raised on invalid assignment, approval, or release state."""


def _assignment_canonical_bytes(
    assignment_code: str,
    paper_id: int,
    center_id: int,
    assigned_by_id: int,
    assigned_at: datetime,
    scheduled_release_at: datetime,
) -> bytes:
    payload = {
        "assignment_code": assignment_code,
        "paper_id": paper_id,
        "center_id": center_id,
        "assigned_by_id": assigned_by_id,
        "assigned_at": assigned_at.replace(microsecond=0).isoformat() + "Z",
        "scheduled_release_at": scheduled_release_at.replace(microsecond=0).isoformat() + "Z",
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def assign_paper_to_center(
    db: Session,
    actor: User,
    paper_id: int,
    center_id: int,
    scheduled_release_at: datetime,
) -> Assignment:
    """Assign a paper to an examination center with signed integrity metadata and release request."""
    paper = db.query(Paper).filter(Paper.id == paper_id).first()
    if not paper:
        raise ReleaseWorkflowError(f"Paper #{paper_id} not found.")
    center = (
        db.query(ExaminationCenter).filter(ExaminationCenter.id == center_id).first()
    )
    if not center:
        raise ReleaseWorkflowError(f"Examination center #{center_id} not found.")

    existing = (
        db.query(Assignment)
        .filter(Assignment.paper_id == paper_id, Assignment.center_id == center_id)
        .first()
    )
    if existing:
        raise ReleaseWorkflowError(
            f"Paper {paper.paper_code} is already assigned to center {center.center_code}."
        )

    if scheduled_release_at.tzinfo is not None:
        rel_dt = scheduled_release_at.astimezone(timezone.utc).replace(
            tzinfo=None, microsecond=0
        )
    else:
        rel_dt = scheduled_release_at.replace(microsecond=0)
    assigned_at = utcnow().replace(microsecond=0)
    assignment_code = f"ASN-{uuid.uuid4().hex[:8].upper()}"

    canonical = _assignment_canonical_bytes(
        assignment_code, paper.id, center.id, actor.id, assigned_at, rel_dt
    )
    integrity_hash = sha256_hex(canonical)
    auth_priv, _ = get_release_authority_keypair()
    integrity_sig = b64e(sign_ed25519_key(auth_priv, integrity_hash.encode("utf-8")))

    try:
        assignment = Assignment(
            assignment_code=assignment_code,
            paper_id=paper.id,
            center_id=center.id,
            assigned_by_id=actor.id,
            assigned_at=assigned_at,
            scheduled_release_at=rel_dt,
            status="pending_approval",
            integrity_hash=integrity_hash,
            integrity_signature_b64=integrity_sig,
        )
        db.add(assignment)
        db.flush()

        release_req = ReleaseRequest(
            request_code=f"REL-{uuid.uuid4().hex[:8].upper()}",
            assignment_id=assignment.id,
            paper_id=paper.id,
            center_id=center.id,
            scheduled_release_at=rel_dt,
            status="pending",
            required_approvals=3,
        )
        db.add(release_req)

        if paper.status == "generated":
            paper.status = "assigned"

        record_audit_event(
            db,
            actor=actor,
            action="paper_assign",
            entity_type="assignment",
            entity_id=assignment.id,
            metadata={
                "assignment_code": assignment_code,
                "paper_id": paper.id,
                "center_id": center.id,
                "scheduled_release_at": rel_dt.isoformat() + "Z",
            },
        )
        db.commit()
        db.refresh(assignment)
        from app.tasks.notifications import schedule_exam_start_notification

        schedule_exam_start_notification(release_req.id, rel_dt)
        return assignment
    except Exception as exc:
        db.rollback()
        raise ReleaseWorkflowError(f"Failed to assign paper: {exc}") from exc


def verify_assignment_integrity(assignment: Assignment) -> Dict[str, Any]:
    """Recompute canonical assignment hash and verify Ed25519 authority signature."""
    canonical = _assignment_canonical_bytes(
        assignment.assignment_code,
        assignment.paper_id,
        assignment.center_id,
        assignment.assigned_by_id,
        assignment.assigned_at,
        assignment.scheduled_release_at,
    )
    recomputed_hash = sha256_hex(canonical)
    hash_match = recomputed_hash == assignment.integrity_hash

    _, auth_pub_b64 = get_release_authority_keypair()
    sig_valid = verify_ed25519(
        auth_pub_b64,
        assignment.integrity_hash.encode("utf-8"),
        assignment.integrity_signature_b64,
    )
    return {
        "assignment_id": assignment.id,
        "assignment_code": assignment.assignment_code,
        "valid": hash_match and sig_valid,
        "hash_match": hash_match,
        "signature_valid": sig_valid,
        "stored_hash": assignment.integrity_hash,
        "recomputed_hash": recomputed_hash,
        "reason": (
            None
            if (hash_match and sig_valid)
            else "Assignment metadata modified or signature invalid"
        ),
    }


def build_approval_message(
    paper_id: int,
    center_id: int,
    release_request_id: int,
    trustee_id: int,
    decision: str,
    timestamp_iso: str,
) -> str:
    return f"{paper_id}|{center_id}|{release_request_id}|{trustee_id}|{decision}|{timestamp_iso}"


def submit_trustee_approval(
    db: Session,
    actor: User,
    release_request_id: int,
    decision: str,
    custom_signature_b64: Optional[str] = None,
    custom_timestamp_iso: Optional[str] = None,
    bind_paper_id: Optional[int] = None,
    bind_center_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Record and independently verify a trustee's Ed25519-signed approval/rejection."""
    if decision not in ("approve", "reject"):
        raise ReleaseWorkflowError("Decision must be 'approve' or 'reject'.")

    trustee = db.query(Trustee).filter(Trustee.user_id == actor.id).first()
    if not trustee:
        raise ReleaseWorkflowError("Authenticated user is not a registered trustee.")

    req = (
        db.query(ReleaseRequest)
        .filter(ReleaseRequest.id == release_request_id)
        .first()
    )
    if not req:
        raise ReleaseWorkflowError(f"Release request #{release_request_id} not found.")

    # Reject duplicate approval/decision by same trustee
    existing = (
        db.query(Approval)
        .filter(
            Approval.release_request_id == req.id,
            Approval.trustee_id == trustee.id,
        )
        .first()
    )
    if existing:
        raise ReleaseWorkflowError(
            "Trustee has already submitted a decision for this release request."
        )

    # Enforce binding to exact paper_id & center_id of this release request
    eff_paper_id = bind_paper_id if bind_paper_id is not None else req.paper_id
    eff_center_id = bind_center_id if bind_center_id is not None else req.center_id
    if eff_paper_id != req.paper_id or eff_center_id != req.center_id:
        raise ReleaseWorkflowError(
            "Approval binding mismatch: approval payload does not match target paper or center."
        )

    now_dt = utcnow().replace(microsecond=0)
    ts_iso = custom_timestamp_iso or (now_dt.isoformat() + "Z")
    payload_msg = build_approval_message(
        req.paper_id, req.center_id, req.id, trustee.id, decision, ts_iso
    )

    if custom_signature_b64 is not None:
        sig_b64 = custom_signature_b64
    else:
        priv_raw = decrypt_secret_at_rest(
            trustee.private_key_enc, f"trustee-key:{actor.id}".encode("utf-8")
        )
        sig_b64 = sign_ed25519(priv_raw, payload_msg.encode("utf-8"))

    # Independently verify signature against trustee's public key
    sig_ok = verify_ed25519(
        trustee.public_key_b64, payload_msg.encode("utf-8"), sig_b64
    )
    if not sig_ok:
        raise ReleaseWorkflowError(
            "Invalid Ed25519 trustee signature; approval rejected."
        )

    try:
        approval = Approval(
            release_request_id=req.id,
            paper_id=req.paper_id,
            center_id=req.center_id,
            trustee_id=trustee.id,
            decision=decision,
            approved_at=now_dt,
            payload_message=payload_msg,
            signature_b64=sig_b64,
            signature_valid=True,
        )
        db.add(approval)
        db.flush()

        # Recompute valid distinct approvals for this request
        valid_approvals, reject_count = count_verified_approvals(db, req)

        if len(valid_approvals) >= req.required_approvals:
            # Verify Shamir 3-of-5 reconstruction succeeds from approving trustees' shares
            _reconstruct_and_verify_shamir(db, req.paper_id, valid_approvals)
            req.reconstructed_secret_verified = True
            req.status = "approved"
            if req.assignment and req.assignment.status == "pending_approval":
                req.assignment.status = "authorized"
            paper = db.query(Paper).filter(Paper.id == req.paper_id).first()
            if paper and paper.status in ("generated", "assigned"):
                paper.status = "approved"
        elif reject_count >= 3:
            req.status = "rejected"

        record_audit_event(
            db,
            actor=actor,
            action=f"trustee_{decision}",
            entity_type="release_request",
            entity_id=req.id,
            metadata={
                "paper_id": req.paper_id,
                "center_id": req.center_id,
                "trustee_id": trustee.id,
                "valid_approvals_count": len(valid_approvals),
                "required_approvals": req.required_approvals,
            },
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        if isinstance(exc, ReleaseWorkflowError):
            raise
        raise ReleaseWorkflowError(f"Failed to record approval: {exc}") from exc

    if len(valid_approvals) >= req.required_approvals and utcnow() >= req.scheduled_release_at:
        from app.tasks.notifications import schedule_exam_start_notification

        schedule_exam_start_notification(req.id, req.scheduled_release_at)

    return {
        "approval_id": approval.id,
        "release_request_id": req.id,
        "decision": decision,
        "signature_valid": True,
        "valid_approvals_count": len(valid_approvals),
        "required_approvals": req.required_approvals,
        "request_status": req.status,
        "shamir_reconstructed": req.reconstructed_secret_verified,
    }


def count_verified_approvals(
    db: Session, req: ReleaseRequest
) -> Tuple[List[Approval], int]:
    """Independently verify every stored approval signature and binding for a ReleaseRequest."""
    approvals = (
        db.query(Approval).filter(Approval.release_request_id == req.id).all()
    )
    seen_trustees = set()
    valid_approve_list: List[Approval] = []
    reject_count = 0

    for app in approvals:
        if app.trustee_id in seen_trustees:
            continue
        trustee = db.query(Trustee).filter(Trustee.id == app.trustee_id).first()
        if not trustee:
            continue
        if app.paper_id != req.paper_id or app.center_id != req.center_id:
            continue
        # Ensure payload_message actually binds to this request/paper/center/trustee
        expected_prefix = (
            f"{req.paper_id}|{req.center_id}|{req.id}|{trustee.id}|{app.decision}|"
        )
        if not app.payload_message.startswith(expected_prefix):
            continue
        if not verify_ed25519(
            trustee.public_key_b64,
            app.payload_message.encode("utf-8"),
            app.signature_b64,
        ):
            continue

        seen_trustees.add(app.trustee_id)
        if app.decision == "approve":
            valid_approve_list.append(app)
        elif app.decision == "reject":
            reject_count += 1

    return valid_approve_list, reject_count


def _reconstruct_and_verify_shamir(
    db: Session, paper_id: int, valid_approvals: List[Approval]
) -> bytes:
    """Decrypt shares of approving trustees, verify commitments, and reconstruct Shamir secret."""
    if len(valid_approvals) < 3:
        raise ReleaseWorkflowError(
            f"Insufficient trustee approvals: {len(valid_approvals)}/3."
        )

    paper = db.query(Paper).filter(Paper.id == paper_id).first()
    if not paper:
        raise ReleaseWorkflowError(f"Paper #{paper_id} not found.")

    trustee_ids = [a.trustee_id for a in valid_approvals[:3]]
    db_shares = (
        db.query(TrusteeShare)
        .filter(
            TrusteeShare.paper_id == paper_id,
            TrusteeShare.trustee_id.in_(trustee_ids),
        )
        .all()
    )
    if len(db_shares) < 3:
        raise ReleaseWorkflowError("Missing Shamir shares for approving trustees.")

    raw_shares: List[Tuple[int, bytes]] = []
    for sh in db_shares:
        share_bytes = decrypt_secret_at_rest(
            sh.encrypted_share,
            f"trustee-share:{paper_id}:{sh.trustee_id}".encode("utf-8"),
        )
        if not verify_share_commitment(
            sh.share_index, share_bytes, sh.share_commitment_sha256
        ):
            raise ReleaseWorkflowError(
                f"Trustee share #{sh.share_index} failed integrity commitment check."
            )
        raw_shares.append((sh.share_index, share_bytes))

    reconstructed = reconstruct_secret(raw_shares)
    if sha256_hex(reconstructed) != paper.master_secret_sha256:
        raise ReleaseWorkflowError(
            "Reconstructed Shamir secret does not match paper master secret commitment."
        )
    return reconstructed


def authorize_paper_release(
    db: Session,
    actor: Optional[User],
    paper_id: int,
    center_id: int,
    authoritative_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Verify 3-of-5 trustee approvals + Time-Release gate, then issue <=200B compact token."""
    req = (
        db.query(ReleaseRequest)
        .filter(
            ReleaseRequest.paper_id == paper_id,
            ReleaseRequest.center_id == center_id,
        )
        .first()
    )
    if not req:
        raise ReleaseWorkflowError(
            f"No release request found for paper #{paper_id} and center #{center_id}."
        )

    assignment = req.assignment
    if assignment:
        integrity = verify_assignment_integrity(assignment)
        if not integrity["valid"]:
            raise ReleaseWorkflowError(
                "Assignment integrity verification failed; possible tampering detected."
            )

    valid_approvals, _ = count_verified_approvals(db, req)
    if len(valid_approvals) < req.required_approvals:
        raise ReleaseWorkflowError(
            f"Insufficient trustee approvals ({len(valid_approvals)}/{req.required_approvals})."
        )

    shamir_secret = _reconstruct_and_verify_shamir(db, paper_id, valid_approvals)

    paper = db.query(Paper).filter(Paper.id == paper_id).first()
    center = (
        db.query(ExaminationCenter).filter(ExaminationCenter.id == center_id).first()
    )
    if not paper or not center:
        raise ReleaseWorkflowError("Paper or examination center not found.")

    # Independent time-release gate (authoritative server UTC clock)
    time_secret = release_time_secret(
        paper_id=paper.id,
        scheduled_release_at=req.scheduled_release_at,
        sealed_secret=paper.time_release_secret_enc,
        authoritative_now=authoritative_now,
    )

    paper_key = derive_paper_key(shamir_secret, time_secret, paper.id)
    token_b64u, token_bytes = build_compact_release_token(
        paper_id=paper.id,
        center=center,
        release_request_id=req.id,
        scheduled_release_at=req.scheduled_release_at,
        paper_key=paper_key,
    )

    req.reconstructed_secret_verified = True
    req.time_release_unlocked = True
    req.compact_token_b64 = token_b64u
    req.compact_token_bytes = token_bytes
    req.status = "released"
    req.released_at = utcnow().replace(microsecond=0)

    if assignment:
        assignment.status = "released"
    paper.status = "released"

    record_audit_event(
        db,
        actor=actor,
        action="paper_release_authorized",
        entity_type="release_request",
        entity_id=req.id,
        metadata={
            "paper_id": paper.id,
            "center_id": center.id,
            "token_bytes": token_bytes,
            "approvals_verified": len(valid_approvals),
        },
    )
    db.commit()

    return {
        "release_request_id": req.id,
        "paper_id": paper.id,
        "center_id": center.id,
        "status": req.status,
        "compact_token_b64u": token_b64u,
        "compact_token_bytes": token_bytes,
        "scheduled_release_at": req.scheduled_release_at,
        "released_at": req.released_at,
    }


def retrieve_decrypted_paper(
    db: Session,
    actor: User,
    paper_id: int,
    center: ExaminationCenter,
    compact_token_b64u: Optional[str] = None,
    authoritative_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Verify release authorization & time gate, decrypt AES-256-GCM payload, and audit."""
    assignment = (
        db.query(Assignment)
        .filter(Assignment.paper_id == paper_id, Assignment.center_id == center.id)
        .first()
    )
    if not assignment:
        raise ReleaseWorkflowError(
            "This examination center is not assigned to the requested paper."
        )

    integrity = verify_assignment_integrity(assignment)
    if not integrity["valid"]:
        raise ReleaseWorkflowError("Assignment integrity check failed.")

    req = assignment.release_request
    if not req:
        raise ReleaseWorkflowError("Missing release request for assignment.")

    valid_approvals, _ = count_verified_approvals(db, req)
    if len(valid_approvals) < req.required_approvals:
        raise ReleaseWorkflowError(
            f"Cannot retrieve paper: only {len(valid_approvals)}/{req.required_approvals} trustee approvals."
        )

    # Check time-release gate independently
    shamir_secret = _reconstruct_and_verify_shamir(db, paper_id, valid_approvals)
    paper = db.query(Paper).filter(Paper.id == paper_id).first()
    time_secret = release_time_secret(
        paper_id=paper.id,
        scheduled_release_at=req.scheduled_release_at,
        sealed_secret=paper.time_release_secret_enc,
        authoritative_now=authoritative_now,
    )

    if compact_token_b64u:
        verify_compact_release_token(
            compact_token_b64u,
            expected_paper_id=paper.id,
            expected_center_id=center.id,
            expected_release_request_id=req.id,
            authoritative_now=authoritative_now,
        )

    paper_key = derive_paper_key(shamir_secret, time_secret, paper.id)
    plaintext_bytes = aes_gcm_decrypt(
        paper_key,
        paper.encrypted_payload_b64,
        paper.payload_nonce_b64,
        f"paper:{paper.id}".encode("utf-8"),
    )
    if sha256_hex(plaintext_bytes) != paper.payload_sha256:
        raise ReleaseWorkflowError("Decrypted payload integrity digest mismatch.")

    assignment.status = "retrieved"
    if req.status != "released":
        req.status = "released"
        req.released_at = utcnow().replace(microsecond=0)
    paper.status = "released"

    record_audit_event(
        db,
        actor=actor,
        action="paper_retrieved",
        entity_type="paper",
        entity_id=paper.id,
        metadata={"center_id": center.id, "assignment_code": assignment.assignment_code},
    )
    db.commit()

    return json.loads(plaintext_bytes.decode("utf-8"))
