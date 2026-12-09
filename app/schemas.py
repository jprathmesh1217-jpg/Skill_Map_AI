from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StudentCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    education: str = ""
    branch: str = ""
    college: str = ""
    year_of_study: str = ""
    skills: str = ""
    career_goal: str = ""
    location: str = "India"


class StudentUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    education: str = ""
    branch: str = ""
    college: str = ""
    year_of_study: str = ""
    skills: str = ""
    career_goal: str = ""
    location: str = "India"


class RegisterRequest(StudentCreate):
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class StudentOut(StudentCreate):
    id: int
    role: str = "student"
    model_config = ConfigDict(from_attributes=True)


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    student: StudentOut


class ChatRequest(BaseModel):
    message: str
    thread_id: str | None = None


class ChatResponse(BaseModel):
    reply: str
    thread_id: str
    checkpoint_persisted: bool = False


class ChatMessageOut(BaseModel):
    id: int
    role: str
    content: str
    thread_id: str = ""
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class SkillGapRequest(BaseModel):
    target_role: str | None = None
    skills_override: str | None = None


class MatchedSkillOut(BaseModel):
    skill: str
    category: str
    weight: float


class MissingSkillOut(BaseModel):
    skill: str
    priority: str
    weight: float
    category: str
    reason: str


class SkillGapOut(BaseModel):
    id: int
    target_role: str
    readiness_score: float
    matched_skills: list[MatchedSkillOut]
    missing_skills: list[MissingSkillOut]
    summary: str
    created_at: datetime


class SkillGapHistoryResponse(BaseModel):
    latest: SkillGapOut | None = None
    history: list[SkillGapOut] = []


class RoadmapGenerateRequest(BaseModel):
    target_role: str | None = None
    timeline_weeks: int = Field(default=8, ge=2, le=52)
    focus_notes: str = ""
    sync_to_tracker: bool = True


class RoadmapMilestoneOut(BaseModel):
    title: str
    category: str = "skill"
    skill_tag: str = ""
    estimated_hours: int = 4
    resource_hint: str = ""
    resource_url: str = ""


class RoadmapPhaseOut(BaseModel):
    phase: str
    weeks: str
    goal: str
    milestones: list[RoadmapMilestoneOut]


class RoadmapOut(BaseModel):
    id: int
    target_role: str
    timeline_weeks: int
    summary: str
    phases: list[RoadmapPhaseOut]
    capstone_project: str = ""
    interview_tips: list[str] = []
    source: str = "gemini"
    created_at: datetime


class LearningItemCreate(BaseModel):
    title: str = Field(min_length=2, max_length=220)
    category: Literal["skill", "project", "course", "interview"] = "skill"
    skill_tag: str = ""
    phase: str = "Custom"
    estimated_hours: int = Field(default=4, ge=1, le=200)
    notes: str = ""
    resource_url: str = ""


class LearningItemUpdate(BaseModel):
    status: Literal["todo", "in_progress", "completed"] | None = None
    title: str | None = Field(default=None, min_length=2, max_length=220)
    notes: str | None = None
    estimated_hours: int | None = Field(default=None, ge=1, le=200)
    sync_skill: bool = True


class LearningItemOut(BaseModel):
    id: int
    roadmap_id: int | None = None
    title: str
    category: str
    skill_tag: str
    phase: str
    status: str
    estimated_hours: int
    notes: str
    resource_url: str
    completed_at: datetime | None = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ProgressSummaryOut(BaseModel):
    total: int
    completed: int
    in_progress: int
    todo: int
    completion_percent: float
    total_hours: int
    completed_hours: int


class ProgressResponse(BaseModel):
    summary: ProgressSummaryOut
    items: list[LearningItemOut]
    updated_readiness_score: float | None = None


class FeedbackCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    most_useful_feature: str = ""
    comments: str = ""


class FeedbackOut(BaseModel):
    id: int
    student_id: int
    rating: int
    most_useful_feature: str
    comments: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class JobOut(BaseModel):
    title: str | None = None
    company: str | None = None
    location: str | None = None
    apply_link: str | None = None
