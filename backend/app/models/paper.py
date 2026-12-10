"""Paper, PaperQuestion, TrusteeShare, Assignment, ReleaseRequest, and Approval models."""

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
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import relationship

from app.database import Base, utcnow

LongText = Text().with_variant(LONGTEXT, "mysql")


class Paper(Base):
    __tablename__ = "papers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    paper_code = Column(String(64), unique=True, index=True, nullable=False)
    title = Column(String(200), nullable=False)
    status = Column(String(32), default="generated", nullable=False, index=True)
    question_count = Column(Integer, default=90, nullable=False)
    expected_score_minus_1 = Column(Float, nullable=False)
    expected_score_zero = Column(Float, nullable=False)
    expected_score_plus_1 = Column(Float, nullable=False)
    generation_metadata = Column(JSON, nullable=False)

    # AES-256-GCM encrypted paper payload
    encrypted_payload_b64 = Column(LongText, nullable=True)
    payload_nonce_b64 = Column(String(64), nullable=True)
    payload_sha256 = Column(String(64), nullable=True)
    # Time-release secret encrypted under the TimeReleaseService key
    time_release_secret_enc = Column(Text, nullable=True)
    master_secret_sha256 = Column(String(64), nullable=True)

    created_by_id = Column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DateTime, default=utcnow, nullable=False)

    created_by = relationship("User")
    paper_questions = relationship(
        "PaperQuestion",
        back_populates="paper",
        cascade="all, delete-orphan",
        order_by="PaperQuestion.position",
    )
    trustee_shares = relationship(
        "TrusteeShare", back_populates="paper", cascade="all, delete-orphan"
    )
    assignments = relationship("Assignment", back_populates="paper")


class PaperQuestion(Base):
    __tablename__ = "paper_questions"
    __table_args__ = (
        UniqueConstraint("paper_id", "question_id", name="uq_paper_question"),
        UniqueConstraint("paper_id", "position", name="uq_paper_position"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    paper_id = Column(
        Integer, ForeignKey("papers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question_id = Column(
        Integer, ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    position = Column(Integer, nullable=False)

    paper = relationship("Paper", back_populates="paper_questions")
    question = relationship("Question", back_populates="paper_links")


class TrusteeShare(Base):
    __tablename__ = "trustee_shares"
    __table_args__ = (
        UniqueConstraint("paper_id", "trustee_id", name="uq_paper_trustee_share"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    paper_id = Column(
        Integer, ForeignKey("papers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trustee_id = Column(
        Integer, ForeignKey("trustees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    share_index = Column(Integer, nullable=False)
    encrypted_share = Column(Text, nullable=False)
    share_commitment_sha256 = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    paper = relationship("Paper", back_populates="trustee_shares")
    trustee = relationship("Trustee", back_populates="shares")


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (
        UniqueConstraint("paper_id", "center_id", name="uq_assignment_paper_center"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    assignment_code = Column(String(64), unique=True, index=True, nullable=False)
    paper_id = Column(
        Integer, ForeignKey("papers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    center_id = Column(
        Integer,
        ForeignKey("examination_centers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assigned_by_id = Column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    assigned_at = Column(DateTime, default=utcnow, nullable=False)
    scheduled_release_at = Column(DateTime, nullable=False)
    status = Column(String(32), default="assigned", nullable=False, index=True)
    integrity_hash = Column(String(64), nullable=False)
    integrity_signature_b64 = Column(String(128), nullable=False)

    paper = relationship("Paper", back_populates="assignments")
    center = relationship("ExaminationCenter", back_populates="assignments")
    assigned_by = relationship("User")
    release_request = relationship(
        "ReleaseRequest",
        back_populates="assignment",
        uselist=False,
        cascade="all, delete-orphan",
    )


class ReleaseRequest(Base):
    __tablename__ = "release_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    request_code = Column(String(64), unique=True, index=True, nullable=False)
    assignment_id = Column(
        Integer,
        ForeignKey("assignments.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    paper_id = Column(
        Integer, ForeignKey("papers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    center_id = Column(
        Integer,
        ForeignKey("examination_centers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    scheduled_release_at = Column(DateTime, nullable=False)
    status = Column(String(32), default="pending", nullable=False, index=True)
    required_approvals = Column(Integer, default=3, nullable=False)
    reconstructed_secret_verified = Column(Boolean, default=False, nullable=False)
    time_release_unlocked = Column(Boolean, default=False, nullable=False)
    compact_token_b64 = Column(Text, nullable=True)
    compact_token_bytes = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    released_at = Column(DateTime, nullable=True)

    assignment = relationship("Assignment", back_populates="release_request")
    paper = relationship("Paper")
    center = relationship("ExaminationCenter")
    approvals = relationship(
        "Approval", back_populates="release_request", cascade="all, delete-orphan"
    )


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (
        UniqueConstraint(
            "release_request_id", "trustee_id", name="uq_approval_request_trustee"
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    release_request_id = Column(
        Integer,
        ForeignKey("release_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    paper_id = Column(
        Integer, ForeignKey("papers.id", ondelete="RESTRICT"), nullable=False
    )
    center_id = Column(
        Integer, ForeignKey("examination_centers.id", ondelete="RESTRICT"), nullable=False
    )
    trustee_id = Column(
        Integer, ForeignKey("trustees.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    decision = Column(String(16), nullable=False)  # approve | reject
    approved_at = Column(DateTime, default=utcnow, nullable=False)
    payload_message = Column(Text, nullable=False)
    signature_b64 = Column(String(128), nullable=False)
    signature_valid = Column(Boolean, default=True, nullable=False)

    release_request = relationship("ReleaseRequest", back_populates="approvals")
    trustee = relationship("Trustee", back_populates="approvals")


class ExamStartNotification(Base):
    __tablename__ = "exam_start_notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    release_request_id = Column(
        Integer,
        ForeignKey("release_requests.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    paper_id = Column(
        Integer, ForeignKey("papers.id", ondelete="CASCADE"), nullable=False
    )
    center_id = Column(
        Integer, ForeignKey("examination_centers.id", ondelete="CASCADE"), nullable=False
    )
    recipient_email = Column(String(190), nullable=False)
    notification_type = Column(String(32), nullable=False)  # authorized | unauthorized
    approvals_count = Column(Integer, nullable=False)
    required_approvals = Column(Integer, nullable=False)
    sent_at = Column(DateTime, default=utcnow, nullable=False)

    release_request = relationship("ReleaseRequest")
