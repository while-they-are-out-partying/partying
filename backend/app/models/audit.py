"""AuditLog, AuditCheckpoint, and OfflineRetrievalEvent SQLAlchemy models."""

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.orm import relationship

from app.database import Base, utcnow


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_uuid = Column(String(36), unique=True, nullable=False)
    actor_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_email = Column(String(190), nullable=True)
    actor_role = Column(String(32), nullable=True)
    action = Column(String(64), nullable=False, index=True)
    entity_type = Column(String(64), nullable=False, index=True)
    entity_id = Column(String(64), nullable=True, index=True)
    timestamp = Column(DateTime, default=utcnow, nullable=False, index=True)
    metadata_json = Column(JSON, nullable=False, default=dict)
    prev_hash = Column(String(64), nullable=False)
    current_hash = Column(String(64), unique=True, nullable=False)

    actor = relationship("User")


class AuditCheckpoint(Base):
    __tablename__ = "audit_checkpoints"

    id = Column(Integer, primary_key=True, autoincrement=True)
    last_log_id = Column(
        Integer, ForeignKey("audit_logs.id", ondelete="CASCADE"), nullable=False
    )
    last_event_hash = Column(String(64), nullable=False)
    event_count = Column(Integer, nullable=False)
    signature_b64 = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    last_log = relationship("AuditLog")


class OfflineRetrievalEvent(Base):
    __tablename__ = "offline_retrieval_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_uuid = Column(String(64), unique=True, nullable=False)
    center_id = Column(
        Integer,
        ForeignKey("examination_centers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    paper_id = Column(
        Integer, ForeignKey("papers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    release_request_id = Column(
        Integer, ForeignKey("release_requests.id", ondelete="SET NULL"), nullable=True
    )
    event_type = Column(String(48), nullable=False)
    client_timestamp = Column(DateTime, nullable=False)
    synced_at = Column(DateTime, default=utcnow, nullable=False)
    signature_b64 = Column(String(128), nullable=False)
    signature_valid = Column(Boolean, nullable=False)
    metadata_json = Column(JSON, nullable=False, default=dict)

    center = relationship("ExaminationCenter")
    paper = relationship("Paper")


class AuditTamperSnapshot(Base):
    __tablename__ = "audit_tamper_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    target_type = Column(String(24), nullable=False)
    target_id = Column(Integer, nullable=False, index=True)
    original_action = Column(String(64), nullable=True)
    original_metadata_json = Column(JSON, nullable=True)
    original_prev_hash = Column(String(64), nullable=True)
    original_current_hash = Column(String(64), nullable=True)
    original_signature_b64 = Column(String(128), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
