"""Offline PWA preparation, CBOR compact release token verification, and event sync routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db, utcnow
from app.models.audit import OfflineRetrievalEvent
from app.models.paper import Assignment
from app.models.user import ExaminationCenter, User, UserRole
from app.schemas.workflows import SyncOfflineEventsRequest, VerifyCompactTokenRequest
from app.services.cryptography_service import (
    b64e,
    decrypt_secret_at_rest,
    get_release_authority_keypair,
)
from app.services.offline_service import (
    CompactTokenError,
    sync_offline_events,
    verify_compact_release_token,
)
from app.services.release_service import count_verified_approvals
from app.services.time_release_service import get_trust_assumptions
from app.utils.auth import require_roles

router = APIRouter(prefix="/api", tags=["Offline PWA Retrieval"])


@router.get("/centers/{center_id}/assigned-paper")
def get_center_assigned_papers(
    center_id: int,
    current_user: User = Depends(
        require_roles([UserRole.EXAMINATION_CENTER, UserRole.ADMINISTRATOR])
    ),
    db: Session = Depends(get_db),
):
    """Fetch assigned encrypted paper packages for IndexedDB offline pre-positioning.

    Never returns plaintext questions before release authorization.
    """
    center = (
        db.query(ExaminationCenter).filter(ExaminationCenter.id == center_id).first()
    )
    if not center:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Center not found")

    if current_user.role == UserRole.EXAMINATION_CENTER:
        if not current_user.center_profile or current_user.center_profile.id != center_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Examination centers can only access their own assigned papers.",
            )

    assignments = (
        db.query(Assignment)
        .filter(Assignment.center_id == center.id)
        .order_by(Assignment.id.desc())
        .all()
    )

    _, release_pub_b64 = get_release_authority_keypair()

    # Only provide center-specific key material to the authenticated center itself
    center_cred_b64 = None
    center_priv_b64 = None
    if current_user.role == UserRole.EXAMINATION_CENTER:
        cred_bytes = decrypt_secret_at_rest(
            center.credential_secret_enc,
            f"center-cred:{center.user_id}".encode("utf-8"),
        )
        priv_bytes = decrypt_secret_at_rest(
            center.private_key_enc,
            f"center-key:{center.user_id}".encode("utf-8"),
        )
        center_cred_b64 = b64e(cred_bytes)
        center_priv_b64 = b64e(priv_bytes)

    now = utcnow()
    packages = []
    for asn in assignments:
        paper = asn.paper
        req = asn.release_request
        valid_approvals = 0
        if req:
            valid_list, _ = count_verified_approvals(db, req)
            valid_approvals = len(valid_list)

        packages.append(
            {
                "assignment_id": asn.id,
                "assignment_code": asn.assignment_code,
                "assignment_status": asn.status,
                "integrity_hash": asn.integrity_hash,
                "integrity_signature_b64": asn.integrity_signature_b64,
                "paper_id": paper.id,
                "paper_code": paper.paper_code,
                "paper_title": paper.title,
                "question_count": paper.question_count,
                "scheduled_release_at": asn.scheduled_release_at,
                "server_utc_now": now,
                "encrypted_payload_b64": paper.encrypted_payload_b64,
                "payload_nonce_b64": paper.payload_nonce_b64,
                "payload_sha256": paper.payload_sha256,
                "release_request_id": req.id if req else None,
                "release_status": req.status if req else None,
                "valid_approvals": valid_approvals,
                "required_approvals": req.required_approvals if req else 3,
                "compact_token_b64u": req.compact_token_b64
                if (req and req.status == "released")
                else None,
                "compact_token_bytes": req.compact_token_bytes if req else None,
            }
        )

    return {
        "center": {
            "id": center.id,
            "center_code": center.center_code,
            "name": center.name,
            "location": center.location,
            "public_key_b64": center.public_key_b64,
            "is_offline_capable": center.is_offline_capable,
        },
        "release_authority_public_key_b64": release_pub_b64,
        "center_credential_secret_b64": center_cred_b64,
        "center_private_key_b64": center_priv_b64,
        "offline_limitations": get_trust_assumptions()["limitations"],
        "assignments": packages,
    }


@router.post("/offline/verify-token")
def verify_token_endpoint(
    payload: VerifyCompactTokenRequest,
    current_user: User = Depends(
        require_roles(
            [UserRole.EXAMINATION_CENTER, UserRole.ADMINISTRATOR, UserRole.AUDITOR]
        )
    ),
):
    try:
        res = verify_compact_release_token(
            token_b64u=payload.compact_token_b64u,
            expected_paper_id=payload.paper_id,
            expected_center_id=payload.center_id,
            expected_release_request_id=payload.release_request_id,
        )
    except CompactTokenError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return {
        "valid": res["valid"],
        "byte_size": res["byte_size"],
        "max_allowed_bytes": 200,
        "version": res["version"],
        "paper_id": res["paper_id"],
        "center_id": res["center_id"],
        "release_request_id": res["release_request_id"],
        "nbf": res["nbf"],
        "exp": res["exp"],
    }


@router.post("/offline/sync-events")
def sync_events_endpoint(
    payload: SyncOfflineEventsRequest,
    current_user: User = Depends(require_roles([UserRole.EXAMINATION_CENTER])),
    db: Session = Depends(get_db),
):
    center = current_user.center_profile
    if not center:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not linked to an examination center.",
        )
    if payload.center_id is not None and payload.center_id != center.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Center ID mismatch.",
        )

    events_dicts = [ev.model_dump() for ev in payload.events]
    return sync_offline_events(db, center, current_user, events_dicts)


@router.get("/offline/events")
def list_offline_events(
    current_user: User = Depends(
        require_roles(
            [UserRole.EXAMINATION_CENTER, UserRole.ADMINISTRATOR, UserRole.AUDITOR]
        )
    ),
    db: Session = Depends(get_db),
):
    q = db.query(OfflineRetrievalEvent)
    if current_user.role == UserRole.EXAMINATION_CENTER and current_user.center_profile:
        q = q.filter(
            OfflineRetrievalEvent.center_id == current_user.center_profile.id
        )
    events = q.order_by(OfflineRetrievalEvent.synced_at.desc()).limit(100).all()
    return [
        {
            "id": e.id,
            "event_uuid": e.event_uuid,
            "center_id": e.center_id,
            "center_code": e.center.center_code if e.center else None,
            "paper_id": e.paper_id,
            "paper_code": e.paper.paper_code if e.paper else None,
            "release_request_id": e.release_request_id,
            "event_type": e.event_type,
            "client_timestamp": e.client_timestamp,
            "synced_at": e.synced_at,
            "signature_valid": e.signature_valid,
            "metadata": e.metadata_json,
        }
        for e in events
    ]
