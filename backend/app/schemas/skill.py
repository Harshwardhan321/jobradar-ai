from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SkillCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    category: str = Field(default="Other", min_length=1, max_length=100)
    proficiency: Optional[str] = Field(default=None, max_length=50)

    @field_validator("name", "category")
    @classmethod
    def clean_required(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned

    @field_validator("proficiency")
    @classmethod
    def clean_proficiency(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ProfileSkillResponse(BaseModel):
    skill_id: int
    name: str
    category: Optional[str] = None
    proficiency: Optional[str] = None


class CanonicalSkillResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    normalized_key: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    is_active: bool = True
    aliases: list[str] = Field(default_factory=list)


class CanonicalSkillListResponse(BaseModel):
    items: list[CanonicalSkillResponse]
    total: int
    limit: int
    offset: int


class SkillNormalizeRequest(BaseModel):
    skills: list[str] = Field(..., min_length=1, max_length=200)
    create_if_unknown: bool = False
