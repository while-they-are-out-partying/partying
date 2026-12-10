"""User, Trustee, and ExaminationCenter SQLAlchemy models."""

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base, utcnow


class UserRole:
    ADMINISTRATOR = "administrator"
    QUESTION_SETTER = "question_setter"
    TRUSTEE = "trustee"
    EXAMINATION_CENTER = "examination_center"
    AUDITOR = "auditor"

    ALL_ROLES = (
        ADMINISTRATOR,
        QUESTION_SETTER,
        TRUSTEE,
        EXAMINATION_CENTER,
        AUDITOR,
    )


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(120), nullable=False)
    email = Column(String(190), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), index=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    trustee_profile = relationship(
        "Trustee", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    center_profile = relationship(
        "ExaminationCenter",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    questions = relationship("Question", back_populates="setter")


class Trustee(Base):
    __tablename__ = "trustees"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    share_index = Column(Integer, unique=True, nullable=False)
    public_key_b64 = Column(String(128), nullable=False)
    # Ed25519 private key encrypted at rest under SERVER_MASTER_KEY (never exposed via API)
    private_key_enc = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    user = relationship("User", back_populates="trustee_profile")
    approvals = relationship("Approval", back_populates="trustee")
    shares = relationship("TrusteeShare", back_populates="trustee")


class ExaminationCenter(Base):
    __tablename__ = "examination_centers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    center_code = Column(String(32), unique=True, index=True, nullable=False)
    name = Column(String(160), nullable=False)
    location = Column(String(160), nullable=False)
    public_key_b64 = Column(String(128), nullable=False)
    # Private key encrypted at rest for server-assisted demo signing; center also receives credential secret
    private_key_enc = Column(Text, nullable=False)
    credential_secret_hash = Column(String(128), nullable=False)
    credential_secret_enc = Column(Text, nullable=False)
    is_offline_capable = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    user = relationship("User", back_populates="center_profile")
    assignments = relationship("Assignment", back_populates="center")
