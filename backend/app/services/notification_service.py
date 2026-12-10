"""Exam-start email notification processing for authorized and unauthorized releases."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.database import utcnow
from app.models.paper import ExamStartNotification, ReleaseRequest
from app.services.audit_service import record_audit_event
from app.services.email_service import build_exam_start_email, send_email
from app.services.release_service import (
    ReleaseWorkflowError,
    authorize_paper_release,
    count_verified_approvals,
)
from app.services.time_release_service import PrematureReleaseError


def process_exam_start_notification(
    db: Session,
    release_request_id: int,
    authoritative_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Evaluate a release request at/after exam start time and email the exam center once."""
    req = (
        db.query(ReleaseRequest)
        .filter(ReleaseRequest.id == release_request_id)
        .first()
    )
    if not req:
        return {"status": "not_found", "release_request_id": release_request_id}

    now = authoritative_now if authoritative_now is not None else utcnow()
    if now.tzinfo is not None:
        now = now.replace(tzinfo=None)
    scheduled = req.scheduled_release_at
    if scheduled.tzinfo is not None:
        scheduled = scheduled.replace(tzinfo=None)

    if now < scheduled:
        return {
            "status": "not_due",
            "release_request_id": req.id,
            "scheduled_release_at": scheduled.isoformat() + "Z",
        }

    center = req.center
    center_user = center.user if center else None
    paper = req.paper
    assignment = req.assignment
    if not center or not center_user or not center_user.email or not paper:
        return {"status": "skipped_missing_recipient", "release_request_id": req.id}

    valid_approvals, _ = count_verified_approvals(db, req)
    approvals_count = len(valid_approvals)
    is_authorized = approvals_count >= req.required_approvals
    notif_type = "authorized" if is_authorized else "unauthorized"

    existing = (
        db.query(ExamStartNotification)
        .filter(ExamStartNotification.release_request_id == req.id)
        .first()
    )
    if existing:
        if existing.notification_type == "authorized":
            return {
                "status": "already_sent",
                "release_request_id": req.id,
                "notification_type": existing.notification_type,
                "recipient_email": existing.recipient_email,
            }
        if existing.notification_type == notif_type:
            return {
                "status": "already_sent",
                "release_request_id": req.id,
                "notification_type": existing.notification_type,
                "recipient_email": existing.recipient_email,
            }
        if assignment and assignment.status == "retrieved":
            return {
                "status": "already_retrieved",
                "release_request_id": req.id,
            }

    compact_token_b64u: Optional[str] = req.compact_token_b64
    compact_token_bytes: Optional[int] = req.compact_token_bytes
    token_error: Optional[str] = None

    if is_authorized and not compact_token_b64u:
        try:
            auth_res = authorize_paper_release(
                db=db,
                actor=None,
                paper_id=req.paper_id,
                center_id=req.center_id,
                authoritative_now=now,
            )
            compact_token_b64u = auth_res.get("compact_token_b64u")
            compact_token_bytes = auth_res.get("compact_token_bytes")
        except (ReleaseWorkflowError, PrematureReleaseError) as exc:
            token_error = str(exc)

    scheduled_iso = scheduled.replace(microsecond=0).isoformat() + "Z"
    recipient_email = center_user.email
    subject, body = build_exam_start_email(
        center_name=center.name,
        center_code=center.center_code,
        paper_code=paper.paper_code,
        paper_title=paper.title,
        assignment_code=assignment.assignment_code if assignment else None,
        request_code=req.request_code,
        scheduled_release_iso=scheduled_iso,
        approvals_count=approvals_count,
        required_approvals=req.required_approvals,
        authorized=is_authorized,
        compact_token_b64u=compact_token_b64u,
        compact_token_bytes=compact_token_bytes,
        token_error=token_error,
    )

    send_email(recipient_email, subject, body)

    sent_now = utcnow().replace(microsecond=0)
    if existing:
        existing.recipient_email = recipient_email
        existing.notification_type = notif_type
        existing.approvals_count = approvals_count
        existing.required_approvals = req.required_approvals
        existing.sent_at = sent_now
    else:
        db.add(
            ExamStartNotification(
                release_request_id=req.id,
                paper_id=paper.id,
                center_id=center.id,
                recipient_email=recipient_email,
                notification_type=notif_type,
                approvals_count=approvals_count,
                required_approvals=req.required_approvals,
                sent_at=sent_now,
            )
        )

    record_audit_event(
        db,
        actor=None,
        action="exam_start_email_sent",
        entity_type="release_request",
        entity_id=req.id,
        metadata={
            "paper_id": paper.id,
            "center_id": center.id,
            "recipient_email": recipient_email,
            "notification_type": notif_type,
            "approvals_count": approvals_count,
            "required_approvals": req.required_approvals,
        },
    )
    db.commit()

    return {
        "status": "sent",
        "release_request_id": req.id,
        "recipient_email": recipient_email,
        "notification_type": notif_type,
        "approvals_count": approvals_count,
        "required_approvals": req.required_approvals,
        "compact_token_b64u": compact_token_b64u if is_authorized else None,
    }


def process_due_exam_notifications(
    db: Session,
    authoritative_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Scan all due ReleaseRequests and send pending exam-start center emails."""
    now = authoritative_now if authoritative_now is not None else utcnow()
    if now.tzinfo is not None:
        now = now.replace(tzinfo=None)

    due_requests = (
        db.query(ReleaseRequest)
        .filter(ReleaseRequest.scheduled_release_at <= now)
        .order_by(ReleaseRequest.id.asc())
        .all()
    )

    results: List[Dict[str, Any]] = []
    sent_count = 0
    for req in due_requests:
        res = process_exam_start_notification(db, req.id, authoritative_now=now)
        results.append(res)
        if res.get("status") == "sent":
            sent_count += 1

    return {
        "checked": len(due_requests),
        "sent": sent_count,
        "results": results,
    }
