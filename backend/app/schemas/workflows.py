"""Pydantic schemas for Papers, Assignments, Trustee Approvals, Release, Offline, Audit, Leaks."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class PaperGenerateRequest(BaseModel):
    count: int = Field(default=2, ge=1, le=10)
    title_prefix: str = Field(default="Enterprise Assessment Set", min_length=2, max_length=150)
    topics: Optional[List[str]] = None
    balance_against_paper_ids: Optional[List[int]] = None
    seed: Optional[int] = None


class PaperAssignRequest(BaseModel):
    center_id: int
    scheduled_release_at: datetime


class TrusteeDecisionRequest(BaseModel):
    custom_signature_b64: Optional[str] = None
    custom_timestamp_iso: Optional[str] = None


class AuthorizeReleaseRequest(BaseModel):
    center_id: int


class RetrievePaperRequest(BaseModel):
    center_id: Optional[int] = None
    compact_token_b64u: Optional[str] = None


class VerifyCompactTokenRequest(BaseModel):
    compact_token_b64u: str
    paper_id: Optional[int] = None
    center_id: Optional[int] = None
    release_request_id: Optional[int] = None


class OfflineEventItem(BaseModel):
    event_uuid: str
    paper_id: int
    release_request_id: Optional[int] = None
    event_type: Literal["offline_prepared", "offline_unlocked", "offline_viewed"]
    client_timestamp: str
    signature_b64: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class SyncOfflineEventsRequest(BaseModel):
    center_id: Optional[int] = None
    events: List[OfflineEventItem] = Field(min_length=1)


class SimulateTamperingRequest(BaseModel):
    log_id: Optional[int] = None
    target_type: Literal["log", "checkpoint"] = "log"
    checkpoint_id: Optional[int] = None
    strategy: Literal["random", "latest", "middle", "earliest"] = "random"
    tamper_field: Literal["metadata", "action", "prev_hash", "current_hash"] = "metadata"


class LeakThresholds(BaseModel):
    exact: float = Field(default=0.995, ge=0.5, le=1.0)
    modified: float = Field(default=0.75, ge=0.3, le=0.99)
    possible: float = Field(default=0.54, ge=0.2, le=0.95)
    decoy: float = Field(default=0.40, ge=0.1, le=0.90)
