"""Flexible header-agnostic CSV question import routes."""

import json
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.question import QuestionImportBatch
from app.models.user import User, UserRole
from app.services.csv_import_service import (
    CSVImportError,
    commit_csv_import,
    generate_error_report_csv,
    generate_sample_csv,
    parse_csv_rows,
    preview_csv_import,
)
from app.utils.auth import require_roles

router = APIRouter(prefix="/api/questions/import", tags=["CSV Import"])


@router.get("/template")
def download_csv_template(
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR])),
):
    content = generate_sample_csv()
    return PlainTextResponse(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=ghostpaper_sample_questions.csv"},
    )


@router.post("/parse")
async def parse_uploaded_csv(
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR])),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a valid .csv file.",
        )
    raw = await file.read()
    try:
        parsed = parse_csv_rows(raw)
    except CSVImportError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return {
        "filename": file.filename,
        "headers": parsed["headers"],
        "total_rows": parsed["total_rows"],
        "preview_rows": parsed["preview_rows"],
        "encoding": parsed["encoding"],
        "suggested_mapping": parsed["suggested_mapping"],
        "app_fields": parsed["app_fields"],
    }


def _parse_json_param(raw_str: str, param_name: str) -> dict:
    try:
        val = json.loads(raw_str)
        if not isinstance(val, dict):
            raise ValueError("must be JSON object")
        return val
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid JSON for '{param_name}': {exc}",
        ) from exc


@router.post("/preview")
async def preview_import(
    file: UploadFile = File(...),
    mapping_json: str = Form(...),
    config_json: str = Form("{}"),
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR])),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    mapping = _parse_json_param(mapping_json, "mapping_json")
    config = _parse_json_param(config_json, "config_json")
    try:
        return preview_csv_import(db, raw, mapping, config)
    except CSVImportError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/commit")
async def commit_import(
    file: UploadFile = File(...),
    mapping_json: str = Form(...),
    config_json: str = Form("{}"),
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR])),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    mapping = _parse_json_param(mapping_json, "mapping_json")
    config = _parse_json_param(config_json, "config_json")
    try:
        return commit_csv_import(
            db=db,
            actor=current_user,
            filename=file.filename or "upload.csv",
            raw_bytes=raw,
            mapping=mapping,
            config=config,
        )
    except CSVImportError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/history")
def list_import_history(
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    batches = (
        db.query(QuestionImportBatch)
        .order_by(QuestionImportBatch.id.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": b.id,
            "filename": b.filename,
            "uploaded_by_email": b.uploaded_by.email if b.uploaded_by else None,
            "total_rows": b.total_rows,
            "imported_count": b.imported_count,
            "failed_count": b.failed_count,
            "duplicate_count": b.duplicate_count,
            "rejected_topics": (b.import_config or {}).get("rejected_topics", []),
            "status": b.status,
            "created_at": b.created_at,
        }
        for b in batches
    ]


@router.get("/history/{batch_id}")
def get_import_batch(
    batch_id: int,
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    b = (
        db.query(QuestionImportBatch)
        .filter(QuestionImportBatch.id == batch_id)
        .first()
    )
    if not b:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import batch not found")
    return {
        "id": b.id,
        "filename": b.filename,
        "uploaded_by_email": b.uploaded_by.email if b.uploaded_by else None,
        "column_mapping": b.column_mapping,
        "import_config": b.import_config,
        "total_rows": b.total_rows,
        "imported_count": b.imported_count,
        "failed_count": b.failed_count,
        "duplicate_count": b.duplicate_count,
        "rejected_topics": (b.import_config or {}).get("rejected_topics", []),
        "errors": b.errors_json,
        "status": b.status,
        "created_at": b.created_at,
    }


@router.get("/history/{batch_id}/errors-csv")
def download_import_error_report(
    batch_id: int,
    current_user: User = Depends(require_roles([UserRole.ADMINISTRATOR, UserRole.AUDITOR])),
    db: Session = Depends(get_db),
):
    b = (
        db.query(QuestionImportBatch)
        .filter(QuestionImportBatch.id == batch_id)
        .first()
    )
    if not b:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import batch not found")
    csv_text = generate_error_report_csv(b.errors_json or [])
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=import_errors_batch_{batch_id}.csv"
        },
    )
