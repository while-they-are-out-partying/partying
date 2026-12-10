"""Leak investigation and multi-source attribution routes."""

import json
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.leak import LeakReport
from app.models.user import User, UserRole
from app.services.leak_detection_service import (
    analyze_leak_content,
    parse_leaked_csv_items,
    parse_leaked_text_items,
)
from app.utils.auth import require_roles

router = APIRouter(prefix="/api/leaks", tags=["Leak Investigation"])


@router.post("/upload/analyze", status_code=status.HTTP_201_CREATED)
async def analyze_leak(
    title: str = Form("Leak Investigation Report"),
    raw_text: Optional[str] = Form(default=None),
    question_column: Optional[str] = Form(default=None),
    thresholds_json: Optional[str] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    current_user: User = Depends(require_roles([UserRole.AUDITOR, UserRole.ADMINISTRATOR])),
    db: Session = Depends(get_db),
):
    thresholds = None
    if thresholds_json:
        try:
            thresholds = json.loads(thresholds_json)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid thresholds_json: {exc}",
            ) from exc

    leaked_items = []
    source_type = "text"

    if file is not None:
        raw_bytes = await file.read()
        fname = (file.filename or "").lower()
        if fname.endswith(".csv"):
            source_type = "csv"
            leaked_items = parse_leaked_csv_items(raw_bytes, question_column=question_column)
        else:
            source_type = "text"
            leaked_items = parse_leaked_text_items(
                raw_bytes.decode("utf-8-sig", errors="replace")
            )
    elif raw_text:
        source_type = "text"
        leaked_items = parse_leaked_text_items(raw_text)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either plain text leak content or a CSV/TXT file.",
        )

    if not leaked_items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No leaked questions could be extracted from the uploaded content.",
        )

    try:
        report = analyze_leak_content(
            db=db,
            actor=current_user,
            title=title,
            leaked_questions=leaked_items,
            source_type=source_type,
            thresholds=thresholds,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    return _serialize_report(report, include_matches=True)


@router.get("/reports")
def list_leak_reports(
    current_user: User = Depends(require_roles([UserRole.AUDITOR, UserRole.ADMINISTRATOR])),
    db: Session = Depends(get_db),
):
    reports = db.query(LeakReport).order_by(LeakReport.id.desc()).all()
    return [_serialize_report(r, include_matches=False) for r in reports]


@router.get("/reports/{report_id}")
def get_leak_report(
    report_id: int,
    current_user: User = Depends(require_roles([UserRole.AUDITOR, UserRole.ADMINISTRATOR])),
    db: Session = Depends(get_db),
):
    report = db.query(LeakReport).filter(LeakReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Leak report not found")
    return _serialize_report(report, include_matches=True)


def _serialize_report(r: LeakReport, include_matches: bool) -> dict:
    data = {
        "id": r.id,
        "report_code": r.report_code,
        "title": r.title,
        "uploaded_by_email": r.uploaded_by.email if r.uploaded_by else None,
        "source_type": r.source_type,
        "total_leaked_questions": r.total_leaked_questions,
        "exact_matches": r.exact_matches,
        "modified_matches": r.modified_matches,
        "possible_matches": r.possible_matches,
        "unmatched_count": r.unmatched_count,
        "summary": r.summary_json,
        "thresholds": r.thresholds_json,
        "created_at": r.created_at,
    }
    if include_matches:
        data["matches"] = [
            {
                "id": m.id,
                "leaked_index": m.leaked_index,
                "leaked_text": m.leaked_text,
                "classification": m.classification,
                "matched_question_id": m.matched_question_id,
                "setter_id": m.setter_id,
                "setter_name": m.setter.name if m.setter else None,
                "topic": m.topic,
                "rapidfuzz_score": m.rapidfuzz_score,
                "tfidf_score": m.tfidf_score,
                "combined_confidence": m.combined_confidence,
                "paper_ids": m.paper_ids_json,
                "center_ids": m.center_ids_json,
                "evidence": m.evidence_json,
            }
            for m in r.matches
        ]
    return data
