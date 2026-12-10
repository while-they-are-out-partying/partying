"""Pydantic schemas for Questions and flexible CSV import."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


class QuestionBase(BaseModel):
    question_text: str = Field(min_length=5)
    option_a: str = Field(min_length=1)
    option_b: str = Field(min_length=1)
    option_c: str = Field(min_length=1)
    option_d: str = Field(min_length=1)
    question_type: Literal["MCQ", "MSQ"]
    correct_answers: List[Literal["A", "B", "C", "D"]] = Field(min_length=1)
    explanation: Optional[str] = None
    topic: str = Field(min_length=2, max_length=100)
    difficulty: float = Field(ge=0.0, le=1.0)
    external_id: Optional[str] = Field(default=None, max_length=100)

    @field_validator("correct_answers")
    @classmethod
    def normalize_answers(cls, v: List[str]) -> List[str]:
        return sorted(set(v))

    @model_validator(mode="after")
    def validate_type_and_answers(self) -> "QuestionBase":
        if self.question_type == "MCQ" and len(self.correct_answers) != 1:
            raise ValueError("MCQ questions must have exactly 1 correct answer.")
        if self.question_type == "MSQ" and len(self.correct_answers) < 1:
            raise ValueError("MSQ questions must have at least 1 correct answer.")
        return self


class QuestionCreate(QuestionBase):
    setter_id: Optional[int] = None


class QuestionUpdate(BaseModel):
    question_text: Optional[str] = Field(default=None, min_length=5)
    option_a: Optional[str] = Field(default=None, min_length=1)
    option_b: Optional[str] = Field(default=None, min_length=1)
    option_c: Optional[str] = Field(default=None, min_length=1)
    option_d: Optional[str] = Field(default=None, min_length=1)
    question_type: Optional[Literal["MCQ", "MSQ"]] = None
    correct_answers: Optional[List[Literal["A", "B", "C", "D"]]] = None
    explanation: Optional[str] = None
    topic: Optional[str] = Field(default=None, min_length=2, max_length=100)
    difficulty: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    is_active: Optional[bool] = None


class QuestionOut(BaseModel):
    id: int
    external_id: Optional[str]
    question_text: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    question_type: str
    correct_answers: List[str]
    explanation: Optional[str]
    topic: str
    difficulty: float
    setter_id: int
    setter_name: Optional[str] = None
    import_batch_id: Optional[int] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CSVImportConfig(BaseModel):
    default_question_type: Optional[Literal["MCQ", "MSQ"]] = None
    default_difficulty: float = Field(default=0.5, ge=0.0, le=1.0)
    default_setter_id: Optional[int] = None
    answer_format: Literal["auto_delimited", "concatenated_letters", "numeric_1_to_4"] = (
        "auto_delimited"
    )
