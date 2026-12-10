"""Trustee approval workflow, Ed25519 signature verification, and Shamir threshold status."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.paper import Approval, ReleaseRequest
from app.models.user import Trustee, User, UserRole
from app.schemas.workflows import TrusteeDecisionRequest
from app.services.cryptography_service import verify_ed25519
from app.services.release_service import (
    ReleaseWorkflowError,
    count_verified_approvals,
    submit_trustee_approval,
)
from app.utils.auth import require_roles

router = APIRouter(prefix="/api/trustees", tags=["Trustee Approvals"])


def _serialize_release_request(
    db: Session, req: ReleaseRequest, current_trustee: Optional[Trustee] = None
) -> dict:
    valid_approvals, reject_count = count_verified_approvals(db, req)
    my_decision = None
    if current_trustee:
        mine = (
            db.query(Approval)
            .filter(
                Approval.release_request_id == req.id,
                Approval.trustee_id == current_trustee.id,
            )
            .first()
        )
        if mine:
            my_decision = {
                "id": mine.id,
                "decision": mine.decision,
                "approved_at": mine.approved_at,
                "signature_valid": mine.signature_valid,
            }

    all_approvals = [
        {
            "id": a.id,
            "trustee_id": a.trustee_id,
            "trustee_name": a.trustee.user.name if a.trustee and a.trustee.user else None,
            "share_index": a.trustee.share_index if a.trustee else None,
            "decision": a.decision,
            "approved_at": a.approved_at,
            "signature_valid": a.signature_valid,
            "signature_b64": a.signature_b64,
            "payload_message": a.payload_message,
        }
        for a in req.approvals
    ]

    return {
        "id": req.id,
        "request_code": req.request_code,
        "assignment_id": req.assignment_id,
        "paper_id": req.paper_id,
        "paper_code": req.paper.paper_code if req.paper else None,
        "paper_title": req.paper.title if req.paper else None,
        "question_count": req.paper.question_count if req.paper else 90,
        "center_id": req.center_id,
        "center_code": req.center.center_code if req.center else None,
        "center_name": req.center.name if req.center else None,
        "center_location": req.center.location if req.center else None,
        "scheduled_release_at": req.scheduled_release_at,
        "status": req.status,
        "required_approvals": req.required_approvals,
        "valid_approvals_count": len(valid_approvals),
        "reject_count": reject_count,
        "reconstructed_secret_verified": req.reconstructed_secret_verified,
        "time_release_unlocked": req.time_release_unlocked,
        "my_decision": my_decision,
        "approvals": all_approvals,
        "created_at": req.created_at,
    }


@router.get("/approvals")
def list_approvals(
    current_user: User = Depends(
        require_roles([UserRole.TRUSTEE, UserRole.ADMINISTRATOR, UserRole.AUDITOR])
    ),
    db: Session = Depends(get_db),
):
    reqs = db.query(ReleaseRequest).order_by(ReleaseRequest.id.desc()).all()
    trustee = current_user.trustee_profile
    return [_serialize_release_request(db, r, trustee) for r in reqs]


@router.post("/approvals/{release_request_id}/approve")
def approve_release_request(
    release_request_id: int,
    payload: TrusteeDecisionRequest = TrusteeDecisionRequest(),
    current_user: User = Depends(require_roles([UserRole.TRUSTEE])),
    db: Session = Depends(get_db),
):
    try:
        return submit_trustee_approval(
            db=db,
            actor=current_user,
            release_request_id=release_request_id,
            decision="approve",
            custom_signature_b64=payload.custom_signature_b64,
            custom_timestamp_iso=payload.custom_timestamp_iso,
        )
    except ReleaseWorkflowError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/approvals/{release_request_id}/reject")
def reject_release_request(
    release_request_id: int,
    payload: TrusteeDecisionRequest = TrusteeDecisionRequest(),
    current_user: User = Depends(require_roles([UserRole.TRUSTEE])),
    db: Session = Depends(get_db),
):
    try:
        return submit_trustee_approval(
            db=db,
            actor=current_user,
            release_request_id=release_request_id,
            decision="reject",
            custom_signature_b64=payload.custom_signature_b64,
            custom_timestamp_iso=payload.custom_timestamp_iso,
        )
    except ReleaseWorkflowError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/approval-history")
def approval_history(
    current_user: User = Depends(
        require_roles([UserRole.TRUSTEE, UserRole.ADMINISTRATOR, UserRole.AUDITOR])
    ),
    db: Session = Depends(get_db),
):
    q = db.query(Approval)
    if current_user.role == UserRole.TRUSTEE and current_user.trustee_profile:
        q = q.filter(Approval.trustee_id == current_user.trustee_profile.id)

    items = q.order_by(Approval.approved_at.desc()).all()
    return [
        {
            "id": a.id,
            "release_request_id": a.release_request_id,
            "request_code": a.release_request.request_code if a.release_request else None,
            "paper_id": a.paper_id,
            "paper_code": a.release_request.paper.paper_code
            if a.release_request and a.release_request.paper
            else None,
            "center_id": a.center_id,
            "center_code": a.release_request.center.center_code
            if a.release_request and a.release_request.center
            else None,
            "trustee_id": a.trustee_id,
            "trustee_name": a.trustee.user.name if a.trustee and a.trustee.user else None,
            "decision": a.decision,
            "approved_at": a.approved_at,
            "payload_message": a.payload_message,
            "signature_b64": a.signature_b64,
            "signature_valid": verify_ed25519(
                a.trustee.public_key_b64,
                a.payload_message.encode("utf-8"),
                a.signature_b64,
            )
            if a.trustee
            else False,
        }
        for a in items
    ]


@router.post("/verify-signature/{approval_id}")
def verify_approval_signature(
    approval_id: int,
    current_user: User = Depends(
        require_roles([UserRole.TRUSTEE, UserRole.ADMINISTRATOR, UserRole.AUDITOR])
    ),
    db: Session = Depends(get_db),
):
    a = db.query(Approval).filter(Approval.id == approval_id).first()
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    if not a.trustee:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trustee not found")

    valid = verify_ed25519(
        a.trustee.public_key_b64,
        a.payload_message.encode("utf-8"),
        a.signature_b64,
    )
    return {
        "approval_id": a.id,
        "trustee_id": a.trustee_id,
        "public_key_b64": a.trustee.public_key_b64,
        "payload_message": a.payload_message,
        "signature_valid": valid,
    }
