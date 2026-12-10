"""User, role directory, and dashboard overview metrics routes."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.audit import AuditCheckpoint, AuditLog
from app.models.leak import LeakReport
from app.models.paper import Approval, Assignment, Paper, ReleaseRequest
from app.models.question import Question
from app.models.user import ExaminationCenter, Trustee, User, UserRole
from app.routers.auth import build_user_profile
from app.schemas.auth import UserStatusUpdate
from app.services.audit_service import record_audit_event
from app.utils.auth import get_current_user, require_roles

router = APIRouter(prefix="/api", tags=["Users & Dashboard"])


@router.get("/users")
def list_users(
    role: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    q = db.query(User)
    if role:
        q = q.filter(User.role == role)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((User.name.ilike(like)) | (User.email.ilike(like)))
    total = q.count()
    users = (
        q.order_by(User.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [build_user_profile(u) for u in users],
    }


@router.get("/users/setters")
def list_setters(
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    setters = (
        db.query(User)
        .filter(User.role == UserRole.QUESTION_SETTER)
        .order_by(User.id.asc())
        .all()
    )
    counts = dict(
        db.query(Question.setter_id, func.count(Question.id))
        .group_by(Question.setter_id)
        .all()
    )
    return [
        {
            "id": s.id,
            "name": s.name,
            "email": s.email,
            "is_active": s.is_active,
            "question_count": counts.get(s.id, 0),
            "created_at": s.created_at,
        }
        for s in setters
    ]


@router.get("/users/trustees")
def list_trustees(
    current_user: User = Depends(
        require_roles([UserRole.ADMINISTRATOR, UserRole.TRUSTEE, UserRole.AUDITOR])
    ),
    db: Session = Depends(get_db),
):
    trustees = db.query(Trustee).order_by(Trustee.share_index.asc()).all()
    return [
        {
            "id": t.id,
            "user_id": t.user_id,
            "name": t.user.name,
            "email": t.user.email,
            "share_index": t.share_index,
            "public_key_b64": t.public_key_b64,
            "is_active": t.user.is_active,
            "created_at": t.created_at,
        }
        for t in trustees
    ]


@router.get("/users/centers")
def list_centers(
    current_user: User = Depends(
        require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR, UserRole.TRUSTEE])
    ),
    db: Session = Depends(get_db),
):
    centers = db.query(ExaminationCenter).order_by(ExaminationCenter.id.asc()).all()
    return [
        {
            "id": c.id,
            "user_id": c.user_id,
            "center_code": c.center_code,
            "name": c.name,
            "location": c.location,
            "email": c.user.email,
            "public_key_b64": c.public_key_b64,
            "is_offline_capable": c.is_offline_capable,
            "is_active": c.user.is_active,
            "created_at": c.created_at,
        }
        for c in centers
    ]


@router.patch("/users/{user_id}/status")
def update_user_status(
    user_id: int,
    payload: UserStatusUpdate,
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR])),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == current_user.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrator cannot deactivate their own account",
        )
    user.is_active = payload.is_active
    record_audit_event(
        db,
        actor=current_user,
        action="user_status_update",
        entity_type="user",
        entity_id=user.id,
        metadata={"is_active": payload.is_active},
    )
    db.commit()
    return build_user_profile(user)


@router.get("/dashboard/overview")
def dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Role-specific live MySQL overview metrics."""
    role = current_user.role

    if role == UserRole.ADMINISTRATOR:
        recent_logs = (
            db.query(AuditLog).order_by(AuditLog.id.desc()).limit(8).all()
        )
        return {
            "role": role,
            "metrics": {
                "total_questions": db.query(Question).filter(Question.is_active.is_(True)).count(),
                "total_setters": db.query(User)
                .filter(User.role == UserRole.QUESTION_SETTER)
                .count(),
                "total_centers": db.query(ExaminationCenter).count(),
                "total_papers": db.query(Paper).count(),
                "pending_approvals": db.query(ReleaseRequest)
                .filter(ReleaseRequest.status == "pending")
                .count(),
                "released_papers": db.query(ReleaseRequest)
                .filter(ReleaseRequest.status == "released")
                .count(),
            },
            "recent_audit_events": [
                {
                    "id": l.id,
                    "action": l.action,
                    "actor_email": l.actor_email,
                    "entity_type": l.entity_type,
                    "entity_id": l.entity_id,
                    "timestamp": l.timestamp,
                }
                for l in recent_logs
            ],
        }

    if role == UserRole.QUESTION_SETTER:
        my_q = db.query(Question).filter(Question.setter_id == current_user.id)
        topic_rows = (
            db.query(Question.topic, func.count(Question.id))
            .filter(Question.setter_id == current_user.id)
            .group_by(Question.topic)
            .all()
        )
        return {
            "role": role,
            "metrics": {
                "my_questions": my_q.count(),
                "active_questions": my_q.filter(Question.is_active.is_(True)).count(),
                "mcq_count": my_q.filter(Question.question_type == "MCQ").count(),
                "msq_count": my_q.filter(Question.question_type == "MSQ").count(),
            },
            "topics_breakdown": [{"topic": t, "count": c} for t, c in topic_rows],
        }

    if role == UserRole.TRUSTEE:
        trustee = current_user.trustee_profile
        my_approvals = (
            db.query(Approval).filter(Approval.trustee_id == trustee.id).count()
            if trustee
            else 0
        )
        pending_reqs = (
            db.query(ReleaseRequest)
            .filter(ReleaseRequest.status == "pending")
            .count()
        )
        return {
            "role": role,
            "metrics": {
                "pending_requests": pending_reqs,
                "my_submitted_decisions": my_approvals,
                "share_index": trustee.share_index if trustee else None,
                "threshold": "3 of 5",
            },
        }

    if role == UserRole.EXAMINATION_CENTER:
        center = current_user.center_profile
        assignments = (
            db.query(Assignment).filter(Assignment.center_id == center.id).all()
            if center
            else []
        )
        return {
            "role": role,
            "metrics": {
                "center_code": center.center_code if center else None,
                "assigned_papers": len(assignments),
                "released_papers": sum(1 for a in assignments if a.status in ("released", "retrieved")),
                "retrieved_papers": sum(1 for a in assignments if a.status == "retrieved"),
            },
        }

    # Auditor
    return {
        "role": role,
        "metrics": {
            "total_audit_logs": db.query(AuditLog).count(),
            "signed_checkpoints": db.query(AuditCheckpoint).count(),
            "total_assignments": db.query(Assignment).count(),
            "leak_reports": db.query(LeakReport).count(),
        },
    }
