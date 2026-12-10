"""Question and QuestionImportBatch SQLAlchemy models."""

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database import Base, utcnow


class QuestionImportBatch(Base):
    __tablename__ = "question_import_batches"

    id = Column(Integer, primary_key=True, autoincrement=True)
    uploaded_by_id = Column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    filename = Column(String(255), nullable=False)
    column_mapping = Column(JSON, nullable=False)
    import_config = Column(JSON, nullable=False)
    total_rows = Column(Integer, nullable=False, default=0)
    imported_count = Column(Integer, nullable=False, default=0)
    failed_count = Column(Integer, nullable=False, default=0)
    duplicate_count = Column(Integer, nullable=False, default=0)
    errors_json = Column(JSON, nullable=False, default=list)
    status = Column(String(32), nullable=False, default="completed")
    created_at = Column(DateTime, default=utcnow, nullable=False)

    uploaded_by = relationship("User")
    questions = relationship("Question", back_populates="import_batch")


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    external_id = Column(String(100), nullable=True, index=True)
    question_text = Column(Text, nullable=False)
    normalized_hash = Column(String(64), nullable=False, index=True)
    option_a = Column(Text, nullable=False)
    option_b = Column(Text, nullable=False)
    option_c = Column(Text, nullable=False)
    option_d = Column(Text, nullable=False)
    question_type = Column(String(8), nullable=False, index=True)  # MCQ or MSQ
    correct_answers = Column(JSON, nullable=False)  # e.g. ["A"] or ["A", "C"]
    explanation = Column(Text, nullable=True)
    topic = Column(String(100), nullable=False, index=True)
    difficulty = Column(Float, nullable=False, index=True)  # 0.0 to 1.0
    setter_id = Column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    import_batch_id = Column(
        Integer,
        ForeignKey("question_import_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    setter = relationship("User", back_populates="questions")
    import_batch = relationship("QuestionImportBatch", back_populates="questions")
    paper_links = relationship("PaperQuestion", back_populates="question")
