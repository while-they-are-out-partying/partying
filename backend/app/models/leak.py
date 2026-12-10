"""LeakReport and LeakMatch SQLAlchemy models."""

from sqlalchemy import (
    JSON,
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


class LeakReport(Base):
    __tablename__ = "leak_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    report_code = Column(String(64), unique=True, index=True, nullable=False)
    title = Column(String(200), nullable=False)
    uploaded_by_id = Column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    source_type = Column(String(32), nullable=False)
    total_leaked_questions = Column(Integer, nullable=False)
    exact_matches = Column(Integer, nullable=False, default=0)
    modified_matches = Column(Integer, nullable=False, default=0)
    possible_matches = Column(Integer, nullable=False, default=0)
    unmatched_count = Column(Integer, nullable=False, default=0)
    summary_json = Column(JSON, nullable=False)
    thresholds_json = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    uploaded_by = relationship("User")
    matches = relationship(
        "LeakMatch",
        back_populates="report",
        cascade="all, delete-orphan",
        order_by="LeakMatch.leaked_index",
    )


class LeakMatch(Base):
    __tablename__ = "leak_matches"

    id = Column(Integer, primary_key=True, autoincrement=True)
    report_id = Column(
        Integer,
        ForeignKey("leak_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    leaked_index = Column(Integer, nullable=False)
    leaked_text = Column(Text, nullable=False)
    classification = Column(String(32), nullable=False, index=True)
    matched_question_id = Column(
        Integer, ForeignKey("questions.id", ondelete="SET NULL"), nullable=True
    )
    setter_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    topic = Column(String(100), nullable=True)
    rapidfuzz_score = Column(Float, nullable=False, default=0.0)
    tfidf_score = Column(Float, nullable=False, default=0.0)
    combined_confidence = Column(Float, nullable=False, default=0.0)
    paper_ids_json = Column(JSON, nullable=False, default=list)
    center_ids_json = Column(JSON, nullable=False, default=list)
    evidence_json = Column(JSON, nullable=False, default=dict)

    report = relationship("LeakReport", back_populates="matches")
    matched_question = relationship("Question")
    setter = relationship("User")
