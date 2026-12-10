"""Audit logs, hash-chain verification, signed checkpoints, and tamper demonstration routes."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.audit import AuditCheckpoint, AuditLog
from app.models.user import User, UserRole
from app.schemas.workflows import SimulateTamperingRequest
from app.services.audit_service import (
    create_audit_checkpoint,
    get_tamper_status,
    record_audit_event,
    revert_simulated_tampering,
    simulate_tampering,
    verify_audit_chain,
)
from app.utils.auth import require_roles

router = APIRouter(prefix="/api/audit", tags=["Audit & Integrity"])


@router.get("/logs")
def list_audit_logs(
    action: Optional[str] = Query(default=None),
    entity_type: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action == action)
    if entity_type:
        q = q.filter(AuditLog.entity_type == entity_type)

    total = q.count()
    items = (
        q.order_by(AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": l.id,
                "event_uuid": l.event_uuid,
                "actor_id": l.actor_id,
                "actor_email": l.actor_email,
                "actor_role": l.actor_role,
                "action": l.action,
                "entity_type": l.entity_type,
                "entity_id": l.entity_id,
                "timestamp": l.timestamp,
                "metadata": l.metadata_json,
                "prev_hash": l.prev_hash,
                "current_hash": l.current_hash,
            }
            for l in items
        ],
    }


@router.get("/checkpoints")
def list_checkpoints(
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    cps = db.query(AuditCheckpoint).order_by(AuditCheckpoint.id.desc()).all()
    return [
        {
            "id": c.id,
            "last_log_id": c.last_log_id,
            "last_event_hash": c.last_event_hash,
            "event_count": c.event_count,
            "signature_b64": c.signature_b64,
            "created_at": c.created_at,
        }
        for c in cps
    ]


@router.post("/checkpoints")
def create_checkpoint_endpoint(
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    record_audit_event(
        db,
        actor=current_user,
        action="audit_checkpoint_manual",
        entity_type="audit_checkpoint",
        entity_id="manual",
    )
    cp = create_audit_checkpoint(db)
    db.commit()
    return {
        "id": cp.id,
        "last_log_id": cp.last_log_id,
        "last_event_hash": cp.last_event_hash,
        "event_count": cp.event_count,
        "signature_b64": cp.signature_b64,
        "created_at": cp.created_at,
    }


@router.post("/verify")
def verify_audit_endpoint(
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    result = verify_audit_chain(db)
    # Only record audit_verify event when chain is intact so verification of a tampered
    # chain does not append new broken-downstream rows unnecessarily during repeated checks.
    if result["valid"]:
        record_audit_event(
            db,
            actor=current_user,
            action="audit_verify",
            entity_type="audit_chain",
            entity_id="all",
            metadata={"valid": True, "total_logs": result["total_logs"]},
        )
        db.commit()
    return result


@router.post("/simulate-tampering")
def simulate_tampering_endpoint(
    payload: SimulateTamperingRequest = SimulateTamperingRequest(),
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    try:
        return simulate_tampering(
            db,
            log_id=payload.log_id,
            target_type=payload.target_type,
            checkpoint_id=payload.checkpoint_id,
            strategy=payload.strategy,
            tamper_field=payload.tamper_field,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/tamper-status")
def tamper_status_endpoint(
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    return get_tamper_status(db)


@router.post("/revert-tampering")
def revert_tampering_endpoint(
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    return revert_simulated_tampering(db)
