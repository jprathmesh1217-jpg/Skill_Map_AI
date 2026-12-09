from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Student(Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), default="")
    role: Mapped[str] = mapped_column(String(30), default="student")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    education: Mapped[str] = mapped_column(String(120), default="")
    branch: Mapped[str] = mapped_column(String(120), default="")
    college: Mapped[str] = mapped_column(String(180), default="")
    year_of_study: Mapped[str] = mapped_column(String(40), default="")
    skills: Mapped[str] = mapped_column(Text, default="")
    career_goal: Mapped[str] = mapped_column(String(180), default="")
    location: Mapped[str] = mapped_column(String(120), default="India")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="student", cascade="all, delete-orphan"
    )
    assessments: Mapped[list["SkillGapAssessment"]] = relationship(
        back_populates="student", cascade="all, delete-orphan"
    )
    roadmaps: Mapped[list["CareerRoadmap"]] = relationship(
        back_populates="student", cascade="all, delete-orphan"
    )
    learning_items: Mapped[list["LearningItem"]] = relationship(
        back_populates="student", cascade="all, delete-orphan"
    )
    feedbacks: Mapped[list["StudentFeedback"]] = relationship(
        back_populates="student", cascade="all, delete-orphan"
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    thread_id: Mapped[str] = mapped_column(String(120), default="")
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    student: Mapped["Student"] = relationship(back_populates="messages")


class SkillGapAssessment(Base):
    __tablename__ = "skill_gap_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    target_role: Mapped[str] = mapped_column(String(180))
    readiness_score: Mapped[float] = mapped_column(Float)
    matched_skills_json: Mapped[str] = mapped_column(Text, default="[]")
    missing_skills_json: Mapped[str] = mapped_column(Text, default="[]")
    current_skills_snapshot: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    student: Mapped["Student"] = relationship(back_populates="assessments")


class CareerRoadmap(Base):
    __tablename__ = "career_roadmaps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    target_role: Mapped[str] = mapped_column(String(180))
    timeline_weeks: Mapped[int] = mapped_column(Integer, default=8)
    summary: Mapped[str] = mapped_column(Text, default="")
    roadmap_json: Mapped[str] = mapped_column(Text, default="{}")
    source: Mapped[str] = mapped_column(String(40), default="gemini")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    student: Mapped["Student"] = relationship(back_populates="roadmaps")
    learning_items: Mapped[list["LearningItem"]] = relationship(
        back_populates="roadmap", cascade="all, delete-orphan"
    )


class LearningItem(Base):
    __tablename__ = "learning_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    roadmap_id: Mapped[int | None] = mapped_column(
        ForeignKey("career_roadmaps.id"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(220))
    category: Mapped[str] = mapped_column(String(40), default="skill")
    skill_tag: Mapped[str] = mapped_column(String(80), default="")
    phase: Mapped[str] = mapped_column(String(80), default="Phase 1")
    status: Mapped[str] = mapped_column(String(30), default="todo")
    estimated_hours: Mapped[int] = mapped_column(Integer, default=4)
    notes: Mapped[str] = mapped_column(Text, default="")
    resource_url: Mapped[str] = mapped_column(String(500), default="")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    student: Mapped["Student"] = relationship(back_populates="learning_items")
    roadmap: Mapped["CareerRoadmap | None"] = relationship(back_populates="learning_items")


class StudentFeedback(Base):
    __tablename__ = "student_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    rating: Mapped[int] = mapped_column(Integer)
    most_useful_feature: Mapped[str] = mapped_column(String(120), default="")
    comments: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    student: Mapped["Student"] = relationship(back_populates="feedbacks")
