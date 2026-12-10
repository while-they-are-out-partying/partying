"""Time-bound paper release status, authorization, and online retrieval routes."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db, utcnow
from app.models.paper import Assignment, ReleaseRequest
from app.models.user import ExaminationCenter, User, UserRole
from app.schemas.workflows import AuthorizeReleaseRequest, RetrievePaperRequest
from app.services.release_service import (
    ReleaseWorkflowError,
    authorize_paper_release,
    count_verified_approvals,
    retrieve_decrypted_paper,
)
from app.services.time_release_service import PrematureReleaseError, get_trust_assumptions
from app.utils.auth import get_current_user, require_roles

router = APIRouter(prefix="/api/release", tags=["Time-Bound Release"])


@router.get("/{paper_id}/status")
def get_release_status(
    paper_id: int,
    center_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(ReleaseRequest).filter(ReleaseRequest.paper_id == paper_id)
    if current_user.role == UserRole.EXAMINATION_CENTER and current_user.center_profile:
        q = q.filter(ReleaseRequest.center_id == current_user.center_profile.id)
    elif center_id is not None:
        q = q.filter(ReleaseRequest.center_id == center_id)

    reqs = q.all()
    if not reqs:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No release requests found for this paper.",
        )

    now = utcnow()
    items = []
    for req in reqs:
        valid_approvals, _ = count_verified_approvals(db, req)
        remaining_sec = max(
            0, int((req.scheduled_release_at - now).total_seconds())
        )
        items.append(
            {
                "release_request_id": req.id,
                "request_code": req.request_code,
                "paper_id": req.paper_id,
                "center_id": req.center_id,
                "center_code": req.center.center_code if req.center else None,
                "center_name": req.center.name if req.center else None,
                "status": req.status,
                "valid_approvals": len(valid_approvals),
                "required_approvals": req.required_approvals,
                "shamir_ready": len(valid_approvals) >= req.required_approvals,
                "scheduled_release_at": req.scheduled_release_at,
                "server_utc_now": now,
                "seconds_until_release": remaining_sec,
                "time_gate_open": remaining_sec == 0,
                "compact_token_b64u": req.compact_token_b64
                if (
                    req.status == "released"
                    and (
                        current_user.role == UserRole.ADMINISTRATOR
                        or (
                            current_user.center_profile
                            and current_user.center_profile.id == req.center_id
                        )
                    )
                )
                else None,
                "compact_token_bytes": req.compact_token_bytes,
            }
        )

    return {
        "paper_id": paper_id,
        "time_release_trust_assumptions": get_trust_assumptions(),
        "requests": items,
    }


@router.post("/{paper_id}/authorize")
def authorize_release(
    paper_id: int,
    payload: AuthorizeReleaseRequest,
    current_user: User = Depends(
        require_roles([UserRole.ADMINISTRATOR, UserRole.EXAMINATION_CENTER])
    ),
    db: Session = Depends(get_db),
):
    if current_user.role == UserRole.EXAMINATION_CENTER:
        if (
            not current_user.center_profile
            or current_user.center_profile.id != payload.center_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Examination centers can only request release for their own center ID.",
            )

    try:
        return authorize_paper_release(
            db=db,
            actor=current_user,
            paper_id=paper_id,
            center_id=payload.center_id,
        )
    except PrematureReleaseError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ReleaseWorkflowError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/{paper_id}/retrieve")
def retrieve_paper(
    paper_id: int,
    payload: RetrievePaperRequest = RetrievePaperRequest(),
    current_user: User = Depends(require_roles([UserRole.EXAMINATION_CENTER])),
    db: Session = Depends(get_db),
):
    center = current_user.center_profile
    if not center:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authenticated user is not linked to an examination center.",
        )
    if payload.center_id is not None and payload.center_id != center.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Center credentials do not match requested center ID.",
        )

    try:
        return retrieve_decrypted_paper(
            db=db,
            actor=current_user,
            paper_id=paper_id,
            center=center,
            compact_token_b64u=payload.compact_token_b64u,
        )
    except PrematureReleaseError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ReleaseWorkflowError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
