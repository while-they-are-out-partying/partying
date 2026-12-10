"""Paper generation, listing, inspection, assignment, and assignment verification routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.paper import Assignment, Paper
from app.models.user import User, UserRole
from app.schemas.workflows import PaperAssignRequest, PaperGenerateRequest
from app.services.paper_generator import PaperGenerationError, generate_balanced_papers
from app.services.release_service import (
    ReleaseWorkflowError,
    assign_paper_to_center,
    verify_assignment_integrity,
)
from app.utils.auth import require_roles

router = APIRouter(prefix="/api/papers", tags=["Papers & Assignments"])


def _paper_summary(p: Paper) -> dict:
    return {
        "id": p.id,
        "paper_code": p.paper_code,
        "title": p.title,
        "status": p.status,
        "question_count": p.question_count,
        "expected_scores": {
            "theta_minus_1": p.expected_score_minus_1,
            "theta_0": p.expected_score_zero,
            "theta_plus_1": p.expected_score_plus_1,
        },
        "generation_metadata": p.generation_metadata,
        "created_at": p.created_at,
    }


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_papers(
    payload: PaperGenerateRequest,
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR])),
    db: Session = Depends(get_db),
):
    try:
        result = generate_balanced_papers(
            db=db,
            actor=current_user,
            count=payload.count,
            title_prefix=payload.title_prefix,
            topics=payload.topics,
            balance_against_paper_ids=payload.balance_against_paper_ids,
            seed=payload.seed,
        )
    except PaperGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    return {
        "validation_passed": result["validation_passed"],
        "spreads": result["spreads"],
        "papers": [_paper_summary(p) for p in result["papers"]],
    }


@router.get("")
def list_papers(
    current_user: User = Depends(
        require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR, UserRole.TRUSTEE])
    ),
    db: Session = Depends(get_db),
):
    papers = db.query(Paper).order_by(Paper.id.desc()).all()
    return [_paper_summary(p) for p in papers]


@router.get("/assignments/all")
def list_all_assignments(
    current_user: User = Depends(
        require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR, UserRole.TRUSTEE])
    ),
    db: Session = Depends(get_db),
):
    assignments = db.query(Assignment).order_by(Assignment.id.desc()).all()
    output = []
    for a in assignments:
        integrity = verify_assignment_integrity(a)
        output.append(
            {
                "id": a.id,
                "assignment_code": a.assignment_code,
                "paper_id": a.paper_id,
                "paper_code": a.paper.paper_code if a.paper else None,
                "paper_title": a.paper.title if a.paper else None,
                "center_id": a.center_id,
                "center_code": a.center.center_code if a.center else None,
                "center_name": a.center.name if a.center else None,
                "assigned_at": a.assigned_at,
                "scheduled_release_at": a.scheduled_release_at,
                "status": a.status,
                "integrity_hash": a.integrity_hash,
                "integrity_valid": integrity["valid"],
                "release_request_id": a.release_request.id if a.release_request else None,
                "release_status": a.release_request.status if a.release_request else None,
            }
        )
    return output


@router.post("/assignments/{assignment_id}/verify")
def verify_assignment(
    assignment_id: int,
    current_user: User = Depends(
        require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])
    ),
    db: Session = Depends(get_db),
):
    asn = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not asn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")
    return verify_assignment_integrity(asn)


@router.get("/{paper_id}")
def get_paper_details(
    paper_id: int,
    current_user: User = Depends(
        require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR, UserRole.TRUSTEE])
    ),
    db: Session = Depends(get_db),
):
    paper = db.query(Paper).filter(Paper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found")

    data = _paper_summary(paper)
    # Trustees inspect metadata & distribution without full answer keys; Admin/Auditor see question breakdown
    if current_user.role in (UserRole.ADMINISTRATOR, UserRole.AUDITOR):
        data["questions"] = [
            {
                "position": pq.position,
                "question_id": pq.question.id,
                "topic": pq.question.topic,
                "question_type": pq.question.question_type,
                "difficulty": pq.question.difficulty,
                "setter_id": pq.question.setter_id,
                "question_text": pq.question.question_text,
            }
            for pq in paper.paper_questions
        ]
    data["assignments"] = [
        {
            "id": a.id,
            "assignment_code": a.assignment_code,
            "center_id": a.center_id,
            "center_code": a.center.center_code if a.center else None,
            "center_name": a.center.name if a.center else None,
            "scheduled_release_at": a.scheduled_release_at,
            "status": a.status,
        }
        for a in paper.assignments
    ]
    return data


@router.post("/{paper_id}/assign", status_code=status.HTTP_201_CREATED)
def assign_paper(
    paper_id: int,
    payload: PaperAssignRequest,
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR])),
    db: Session = Depends(get_db),
):
    try:
        asn = assign_paper_to_center(
            db=db,
            actor=current_user,
            paper_id=paper_id,
            center_id=payload.center_id,
            scheduled_release_at=payload.scheduled_release_at,
        )
    except ReleaseWorkflowError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return {
        "id": asn.id,
        "assignment_code": asn.assignment_code,
        "paper_id": asn.paper_id,
        "center_id": asn.center_id,
        "assigned_at": asn.assigned_at,
        "scheduled_release_at": asn.scheduled_release_at,
        "status": asn.status,
        "integrity_hash": asn.integrity_hash,
        "integrity_signature_b64": asn.integrity_signature_b64,
        "release_request_id": asn.release_request.id if asn.release_request else None,
    }
