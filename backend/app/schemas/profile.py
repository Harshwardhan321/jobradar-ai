import re
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ProfileBase(BaseModel):
    profile_name: str = Field(..., min_length=1, max_length=150)
    full_name: str = Field(..., min_length=1, max_length=200)
    email: Optional[str] = Field(default=None, max_length=255)
    headline: Optional[str] = Field(default=None, max_length=300)
    summary: Optional[str] = None
    resume_text: Optional[str] = None
    education: list[dict[str, Any]] = Field(default_factory=list)
    work_experience: list[dict[str, Any]] = Field(default_factory=list)
    years_of_experience: Optional[int] = Field(default=None, ge=0, le=70)
    target_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    remote_preference: Optional[str] = Field(default=None, max_length=50)
    min_salary: Optional[int] = Field(default=None, ge=0)
    search_preferences: dict[str, Any] = Field(default_factory=dict)

    @field_validator("profile_name", "full_name")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address format")
        return cleaned


class ProfileCreate(ProfileBase):
    is_active: bool = False


class ProfileUpdate(BaseModel):
    profile_name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    email: Optional[str] = Field(default=None, max_length=255)
    headline: Optional[str] = Field(default=None, max_length=300)
    summary: Optional[str] = None
    resume_text: Optional[str] = None
    education: Optional[list[dict[str, Any]]] = None
    work_experience: Optional[list[dict[str, Any]]] = None
    years_of_experience: Optional[int] = Field(default=None, ge=0, le=70)
    target_roles: Optional[list[str]] = None
    preferred_locations: Optional[list[str]] = None
    remote_preference: Optional[str] = Field(default=None, max_length=50)
    min_salary: Optional[int] = Field(default=None, ge=0)
    search_preferences: Optional[dict[str, Any]] = None
    is_active: Optional[bool] = None

    @field_validator("profile_name", "full_name")
    @classmethod
    def strip_optional_required_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address format")
        return cleaned


class ProfileResponse(ProfileBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ResumeUploadResponse(BaseModel):
    profile_id: int
    status: str
    filename: str
    character_count: int
    preview: str
