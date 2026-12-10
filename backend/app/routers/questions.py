"""Question Bank CRUD endpoints with role-aware access control."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.paper import PaperQuestion
from app.models.question import Question
from app.models.user import User, UserRole
from app.schemas.question import QuestionCreate, QuestionOut, QuestionUpdate
from app.services.audit_service import record_audit_event
from app.utils.auth import get_current_user, require_roles
from app.utils.text_norm import normalized_question_hash

router = APIRouter(prefix="/api/questions", tags=["Questions"])


def _to_out(q: Question) -> QuestionOut:
    return QuestionOut(
        id=q.id,
        external_id=q.external_id,
        question_text=q.question_text,
        option_a=q.option_a,
        option_b=q.option_b,
        option_c=q.option_c,
        option_d=q.option_d,
        question_type=q.question_type,
        correct_answers=q.correct_answers,
        explanation=q.explanation,
        topic=q.topic,
        difficulty=q.difficulty,
        setter_id=q.setter_id,
        setter_name=q.setter.name if q.setter else None,
        import_batch_id=q.import_batch_id,
        is_active=q.is_active,
        created_at=q.created_at,
        updated_at=q.updated_at,
    )


@router.get("/topics")
def list_topics(
    current_user: User = Depends(
        require_roles(
            [
                UserRole.ADMINISTRATOR,
                UserRole.QUESTION_SETTER,
                UserRole.AUDITOR,
            ]
        )
    ),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Question.topic, func.count(Question.id))
        .filter(Question.is_active.is_(True))
        .group_by(Question.topic)
        .order_by(Question.topic.asc())
        .all()
    )
    return [{"topic": t, "count": c} for t, c in rows]


@router.get("")
def list_questions(
    search: Optional[str] = Query(default=None),
    topic: Optional[str] = Query(default=None),
    question_type: Optional[str] = Query(default=None),
    setter_id: Optional[int] = Query(default=None),
    difficulty_min: Optional[float] = Query(default=None, ge=0.0, le=1.0),
    difficulty_max: Optional[float] = Query(default=None, ge=0.0, le=1.0),
    is_active: Optional[bool] = Query(default=True),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(
        require_roles(
            [
                UserRole.ADMINISTRATOR,
                UserRole.QUESTION_SETTER,
                UserRole.AUDITOR,
            ]
        )
    ),
    db: Session = Depends(get_db),
):
    q = db.query(Question)
    # Question setters can only view their own questions
    if current_user.role == UserRole.QUESTION_SETTER:
        q = q.filter(Question.setter_id == current_user.id)
    elif setter_id is not None:
        q = q.filter(Question.setter_id == setter_id)

    if is_active is not None:
        q = q.filter(Question.is_active == is_active)
    if topic:
        q = q.filter(Question.topic == topic)
    if question_type in ("MCQ", "MSQ"):
        q = q.filter(Question.question_type == question_type)
    if difficulty_min is not None:
        q = q.filter(Question.difficulty >= difficulty_min)
    if difficulty_max is not None:
        q = q.filter(Question.difficulty <= difficulty_max)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (Question.question_text.ilike(like))
            | (Question.external_id.ilike(like))
            | (Question.topic.ilike(like))
        )

    total = q.count()
    items = (
        q.order_by(Question.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_to_out(item) for item in items],
    }


@router.post("", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
def create_question(
    payload: QuestionCreate,
    current_user: User = Depends(
        require_roles([UserRole.ADMINISTRATOR, UserRole.QUESTION_SETTER])
    ),
    db: Session = Depends(get_db),
):
    target_setter_id = (
        current_user.id
        if current_user.role == UserRole.QUESTION_SETTER
        else (payload.setter_id or current_user.id)
    )
    setter = db.query(User).filter(User.id == target_setter_id).first()
    if not setter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Target setter not found"
        )

    norm_hash = normalized_question_hash(payload.question_text)
    dup = (
        db.query(Question)
        .filter(Question.normalized_hash == norm_hash, Question.is_active.is_(True))
        .first()
    )
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A matching question already exists (Question #{dup.id}).",
        )

    q = Question(
        external_id=payload.external_id,
        question_text=payload.question_text.strip(),
        normalized_hash=norm_hash,
        option_a=payload.option_a.strip(),
        option_b=payload.option_b.strip(),
        option_c=payload.option_c.strip(),
        option_d=payload.option_d.strip(),
        question_type=payload.question_type,
        correct_answers=payload.correct_answers,
        explanation=payload.explanation.strip() if payload.explanation else None,
        topic=payload.topic.strip(),
        difficulty=payload.difficulty,
        setter_id=target_setter_id,
        is_active=True,
    )
    db.add(q)
    db.flush()

    record_audit_event(
        db,
        actor=current_user,
        action="question_create",
        entity_type="question",
        entity_id=q.id,
        metadata={"question_type": q.question_type, "topic": q.topic},
    )
    db.commit()
    db.refresh(q)
    return _to_out(q)


@router.get("/{question_id}", response_model=QuestionOut)
def get_question(
    question_id: int,
    current_user: User = Depends(
        require_roles(
            [UserRole.ADMINISTRATOR, UserRole.QUESTION_SETTER, UserRole.AUDITOR]
        )
    ),
    db: Session = Depends(get_db),
):
    q = db.query(Question).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    if current_user.role == UserRole.QUESTION_SETTER and q.setter_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Setters can only inspect their own questions",
        )
    return _to_out(q)


@router.put("/{question_id}", response_model=QuestionOut)
def update_question(
    question_id: int,
    payload: QuestionUpdate,
    current_user: User = Depends(
        require_roles([UserRole.ADMINISTRATOR, UserRole.QUESTION_SETTER])
    ),
    db: Session = Depends(get_db),
):
    q = db.query(Question).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    if current_user.role == UserRole.QUESTION_SETTER and q.setter_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Setters can only edit their own questions",
        )

    new_type = payload.question_type or q.question_type
    new_answers = (
        sorted(set(payload.correct_answers))
        if payload.correct_answers is not None
        else q.correct_answers
    )
    if new_type == "MCQ" and len(new_answers) != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="MCQ questions must have exactly 1 correct answer.",
        )
    if new_type == "MSQ" and len(new_answers) < 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="MSQ questions must have at least 1 correct answer.",
        )

    if payload.question_text is not None:
        q.question_text = payload.question_text.strip()
        q.normalized_hash = normalized_question_hash(q.question_text)
    if payload.option_a is not None:
        q.option_a = payload.option_a.strip()
    if payload.option_b is not None:
        q.option_b = payload.option_b.strip()
    if payload.option_c is not None:
        q.option_c = payload.option_c.strip()
    if payload.option_d is not None:
        q.option_d = payload.option_d.strip()
    q.question_type = new_type
    q.correct_answers = new_answers
    if payload.explanation is not None:
        q.explanation = payload.explanation.strip()
    if payload.topic is not None:
        q.topic = payload.topic.strip()
    if payload.difficulty is not None:
        q.difficulty = payload.difficulty
    if payload.is_active is not None and current_user.role == UserRole.ADMINISTRATOR:
        q.is_active = payload.is_active

    record_audit_event(
        db,
        actor=current_user,
        action="question_update",
        entity_type="question",
        entity_id=q.id,
        metadata={"question_type": q.question_type, "topic": q.topic},
    )
    db.commit()
    db.refresh(q)
    return _to_out(q)


@router.delete("/{question_id}")
def delete_question(
    question_id: int,
    current_user: User = Depends(
        require_roles([UserRole.ADMINISTRATOR, UserRole.QUESTION_SETTER])
    ),
    db: Session = Depends(get_db),
):
    q = db.query(Question).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    if current_user.role == UserRole.QUESTION_SETTER and q.setter_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Setters can only delete their own questions",
        )

    used_in_paper = (
        db.query(PaperQuestion).filter(PaperQuestion.question_id == q.id).first()
        is not None
    )
    if used_in_paper:
        q.is_active = False
        action = "question_deactivate"
        msg = "Question is referenced by an existing paper and was deactivated."
    else:
        db.delete(q)
        action = "question_delete"
        msg = "Question deleted."

    record_audit_event(
        db,
        actor=current_user,
        action=action,
        entity_type="question",
        entity_id=question_id,
    )
    db.commit()
    return {"message": msg, "deactivated": used_in_paper}
