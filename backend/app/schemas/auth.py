"""Pydantic schemas for authentication and user/role profiles."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=190)
    password: str = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def validate_email_shape(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
            raise ValueError("Invalid email address format")
        return cleaned


class UserProfile(BaseModel):
    id: int
    name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime
    trustee_id: Optional[int] = None
    share_index: Optional[int] = None
    trustee_public_key_b64: Optional[str] = None
    center_id: Optional[int] = None
    center_code: Optional[str] = None
    center_name: Optional[str] = None
    center_location: Optional[str] = None

    model_config = {"from_attributes": True}


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile


class UserStatusUpdate(BaseModel):
    is_active: bool
