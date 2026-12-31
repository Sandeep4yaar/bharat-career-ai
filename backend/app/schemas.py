from datetime import date
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator
from urllib.parse import urlparse

SectorType = Literal[
    "Government",
    "PSU",
    "Private",
    "Apprenticeship",
    "Internship",
    "Research",
    "International",
]

CorrigendumChangeType = Literal[
    "Deadline Extended",
    "Vacancies Revised",
    "Eligibility Updated",
    "Cutoff Date Revised",
    "Exam Date Changed",
    "Notice Withdrawn",
    "Other Amendment",
]


def _validate_https_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Official source URLs must use https:// with a valid domain")
    return value


class CorrigendumOut(BaseModel):
    id: str
    vacancy_id: str
    version_number: int
    version_label: str
    change_type: CorrigendumChangeType
    issued_date: str
    previous_value: str
    revised_value: str
    summary: str
    source_ref: str
    source_url: str
    source_sha256: str
    diff_payload: dict[str, Any] = Field(default_factory=dict)


class CorrigendumCreate(BaseModel):
    change_type: CorrigendumChangeType
    issued_date: date
    previous_value: str = Field(..., min_length=2)
    revised_value: str = Field(..., min_length=2)
    summary: str = Field(..., min_length=5)
    source_ref: str = Field(..., min_length=2)
    source_url: str
    source_sha256: Optional[str] = None
    revised_closing_date: Optional[date] = None
    revised_vacancies_count: Optional[int] = Field(default=None, gt=0)

    @field_validator("source_url")
    @classmethod
    def check_https(cls, v: str) -> str:
        return _validate_https_url(v)


class VacancyCreate(BaseModel):
    slug: str = Field(..., min_length=3, max_length=120)
    title: str = Field(..., min_length=5)
    organization: str = Field(..., min_length=2)
    sector: SectorType
    sub_sector: str = Field(..., min_length=2)
    state: str = Field(..., min_length=2)
    qualification: str = Field(..., min_length=2)
    industry: str = Field(..., min_length=2)
    vacancies_count: int = Field(..., gt=0)
    salary_range: str = Field(..., min_length=2)
    published_date: date
    closing_date: date
    trending: bool = False
    featured: bool = False
    summary: str = Field(..., min_length=10)
    tags: list[str] = Field(default_factory=list)
    official_portal_name: str = Field(..., min_length=2)
    official_portal_domain: str = Field(..., min_length=3)
    notification_ref: str = Field(..., min_length=2)
    notification_url: str
    apply_url: str
    source_sha256: Optional[str] = None

    @field_validator("notification_url", "apply_url")
    @classmethod
    def check_urls(cls, v: str) -> str:
        return _validate_https_url(v)

    @field_validator("official_portal_domain")
    @classmethod
    def normalize_domain(cls, v: str) -> str:
        return v.strip().lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").strip("/")


class VacancyOut(BaseModel):
    id: str
    slug: str
    title: str
    organization: str
    sector: SectorType
    sub_sector: str
    state: str
    qualification: str
    industry: str
    vacancies_count: int
    salary_range: str
    published_date: str
    closing_date: str
    days_left: int
    trending: bool
    featured: bool
    summary: str
    tags: list[str]
    official_portal_name: str
    official_portal_domain: str
    notification_ref: str
    notification_url: str
    apply_url: str
    source_sha256: str
    verification_status: str
    last_verified_at: str
    current_version: int
    corrigenda: list[CorrigendumOut] = Field(default_factory=list)


class VacancyListResponse(BaseModel):
    total: int
    parsed_intent: dict[str, Any]
    items: list[VacancyOut]


class SmartAlertRuleCreate(BaseModel):
    target_state: str = Field(..., min_length=2)
    qualification: str = Field(default="ALL")
    allowed_sectors: list[SectorType] = Field(..., min_length=1)
    cadence: str = Field(default="Instant + Corrigenda")
    corrigendum_priority: bool = True
    delivery_email: Optional[str] = None


class SmartAlertRuleOut(BaseModel):
    id: str
    target_state: str
    qualification: str
    allowed_sectors: list[str]
    cadence: str
    corrigendum_priority: bool
    delivery_email: Optional[str]
    active: bool
    created_at: str


class SmartAlertPreviewResponse(BaseModel):
    match_count: int
    strict_private_excluded: bool
    isolation_summary: str
    matches: list[VacancyOut]


class RecommendationRequest(BaseModel):
    preferred_state: str = "Karnataka"
    qualification: str = "B.Tech / B.E."
    preferred_sector: SectorType = "Government"
    limit: int = Field(default=5, ge=1, le=20)


class RecommendationItem(BaseModel):
    match_score: int
    match_reasons: list[str]
    vacancy: VacancyOut


class EmploymentNewsOut(BaseModel):
    id: str
    issue_label: str
    reference_code: str
    title: str
    factual_summary: str
    official_portal_url: str
    vacancy_id: Optional[str]
    published_date: str
