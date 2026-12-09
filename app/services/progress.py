from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LearningItem, Student, utcnow
from app.schemas import (
    LearningItemCreate,
    LearningItemOut,
    LearningItemUpdate,
    ProgressResponse,
    ProgressSummaryOut,
)
from app.services.skill_gap import evaluate_and_save_skill_gap, parse_student_skills


def compute_progress_summary(items: list[LearningItem]) -> ProgressSummaryOut:
    total = len(items)
    completed = sum(1 for item in items if item.status == "completed")
    in_progress = sum(1 for item in items if item.status == "in_progress")
    todo = sum(1 for item in items if item.status == "todo")
    total_hours = sum(item.estimated_hours for item in items)
    completed_hours = sum(item.estimated_hours for item in items if item.status == "completed")
    completion_percent = round((completed / total) * 100.0, 1) if total else 0.0

    return ProgressSummaryOut(
        total=total,
        completed=completed,
        in_progress=in_progress,
        todo=todo,
        completion_percent=completion_percent,
        total_hours=total_hours,
        completed_hours=completed_hours,
    )


def get_student_progress(
    db: Session, student_id: int, updated_readiness_score: float | None = None
) -> ProgressResponse:
    items = db.scalars(
        select(LearningItem)
        .where(LearningItem.student_id == student_id)
        .order_by(LearningItem.created_at.asc(), LearningItem.id.asc())
    ).all()
    return ProgressResponse(
        summary=compute_progress_summary(items),
        items=[LearningItemOut.model_validate(item) for item in items],
        updated_readiness_score=updated_readiness_score,
    )


def create_learning_item(
    db: Session, student: Student, payload: LearningItemCreate
) -> ProgressResponse:
    item = LearningItem(
        student_id=student.id,
        title=payload.title.strip(),
        category=payload.category,
        skill_tag=payload.skill_tag.strip(),
        phase=payload.phase.strip() or "Custom",
        status="todo",
        estimated_hours=payload.estimated_hours,
        notes=payload.notes.strip(),
        resource_url=payload.resource_url.strip(),
    )
    db.add(item)
    db.commit()
    return get_student_progress(db, student.id)


def _append_skill_if_missing(student: Student, skill_tag: str) -> bool:
    cleaned_tag = skill_tag.strip()
    if not cleaned_tag or cleaned_tag.lower() in {"interview prep", "portfolio"}:
        return False
    existing_tokens = parse_student_skills(student.skills)
    if cleaned_tag.lower() in existing_tokens:
        return False
    current_parts = [p.strip() for p in student.skills.split(",") if p.strip()]
    current_parts.append(cleaned_tag)
    student.skills = ", ".join(current_parts)
    return True


def update_learning_item(
    db: Session, student: Student, item_id: int, payload: LearningItemUpdate
) -> ProgressResponse:
    item = db.get(LearningItem, item_id)
    if not item or item.student_id != student.id:
        raise HTTPException(status_code=404, detail="Learning item not found")

    if payload.title is not None:
        item.title = payload.title.strip()
    if payload.notes is not None:
        item.notes = payload.notes.strip()
    if payload.estimated_hours is not None:
        item.estimated_hours = payload.estimated_hours

    updated_readiness: float | None = None
    if payload.status is not None:
        item.status = payload.status
        if payload.status == "completed":
            item.completed_at = utcnow()
            if payload.sync_skill and item.skill_tag:
                if _append_skill_if_missing(student, item.skill_tag):
                    db.commit()
                    assessment = evaluate_and_save_skill_gap(db, student)
                    updated_readiness = assessment.readiness_score
        else:
            item.completed_at = None

    db.commit()
    return get_student_progress(db, student.id, updated_readiness_score=updated_readiness)


def delete_learning_item(db: Session, student: Student, item_id: int) -> ProgressResponse:
    item = db.get(LearningItem, item_id)
    if not item or item.student_id != student.id:
        raise HTTPException(status_code=404, detail="Learning item not found")

    db.delete(item)
    db.commit()
    return get_student_progress(db, student.id)

