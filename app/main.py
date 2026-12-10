from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import ensure_initialized, get_db
from app.models import ChatMessage, Student, StudentFeedback
from app.schemas import (
    AuthResponse,
    ChatMessageOut,
    ChatRequest,
    ChatResponse,
    FeedbackCreate,
    FeedbackOut,
    LearningItemCreate,
    LearningItemUpdate,
    LoginRequest,
    ProgressResponse,
    RegisterRequest,
    RoadmapGenerateRequest,
    RoadmapOut,
    SkillGapHistoryResponse,
    SkillGapOut,
    SkillGapRequest,
    StudentOut,
    StudentUpdate,
)
from app.services.ai_agent import (
    ask_agent,
    close_checkpointer,
    get_checkpointer_status,
    get_thread_checkpoint_info,
    init_checkpointer,
    reset_thread_checkpoints,
)
from app.services.auth import (
    create_access_token,
    get_current_student,
    hash_password,
    verify_password,
)
from app.services.job_search import search_jobs_with_source
from app.services.progress import (
    create_learning_item,
    delete_learning_item,
    get_student_progress,
    update_learning_item,
)
from app.services.roadmap import generate_and_save_roadmap, list_roadmaps
from app.services.skill_gap import (
    ROLE_CATALOG,
    evaluate_and_save_skill_gap,
    get_skill_gap_history,
)

BASE_DIR = Path(__file__).resolve().parent.parent


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        ensure_initialized()
    except Exception:
        pass
    try:
        init_checkpointer()
    except Exception:
        # Allows non-DB unit checks to inspect routes; DB-backed tests initialize checkpointer explicitly.
        pass
    yield
    close_checkpointer()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


def _default_thread_id(student_id: int) -> str:
    return f"student-{student_id}-main"


@app.get("/")
def home():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "app": settings.app_name,
        "checkpointer": get_checkpointer_status(),
    }


@app.post("/api/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    normalized_email = payload.email.strip().lower()
    existing = db.scalar(select(Student).where(Student.email == normalized_email))
    if existing and existing.password_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please log in.",
        )

    data = payload.model_dump(exclude={"password", "email"})
    password_hash = hash_password(payload.password)

    if existing:
        for key, value in data.items():
            setattr(existing, key, value)
        existing.password_hash = password_hash
        student = existing
    else:
        student = Student(email=normalized_email, password_hash=password_hash, **data)
        db.add(student)

    db.commit()
    db.refresh(student)
    token = create_access_token(student)
    return AuthResponse(access_token=token, student=StudentOut.model_validate(student))


@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    normalized_email = payload.email.strip().lower()
    student = db.scalar(select(Student).where(Student.email == normalized_email))
    if not student or not verify_password(payload.password, student.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not student.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This student account is inactive.",
        )

    token = create_access_token(student)
    return AuthResponse(access_token=token, student=StudentOut.model_validate(student))


@app.get("/api/auth/me", response_model=StudentOut)
def get_me(current_student: Student = Depends(get_current_student)):
    return current_student


@app.get("/api/profile", response_model=StudentOut)
def get_my_profile(current_student: Student = Depends(get_current_student)):
    return current_student


@app.post("/api/profile", response_model=StudentOut)
@app.put("/api/profile", response_model=StudentOut)
def update_my_profile(
    payload: StudentUpdate,
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    for key, value in payload.model_dump().items():
        setattr(current_student, key, value)
    db.commit()
    db.refresh(current_student)
    return current_student


@app.get("/api/profile/{student_id}", response_model=StudentOut)
def get_profile(
    student_id: int,
    current_student: Student = Depends(get_current_student),
):
    if student_id != current_student.id:
        raise HTTPException(status_code=403, detail="Not authorized to access this profile")
    return current_student


@app.get("/api/skill-gap/roles")
def list_benchmark_roles():
    return {"roles": list(ROLE_CATALOG.keys())}


@app.post("/api/skill-gap/analyze", response_model=SkillGapOut)
def analyze_skill_gap(
    payload: SkillGapRequest,
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    return evaluate_and_save_skill_gap(
        db=db,
        student=current_student,
        target_role=payload.target_role,
        skills_override=payload.skills_override,
    )


@app.get("/api/skill-gap/latest", response_model=SkillGapHistoryResponse)
def get_skill_gap(
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    history = get_skill_gap_history(db, current_student.id)
    return SkillGapHistoryResponse(
        latest=history[0] if history else None,
        history=history,
    )


@app.post("/api/roadmap/generate", response_model=RoadmapOut)
def create_roadmap(
    payload: RoadmapGenerateRequest,
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    return generate_and_save_roadmap(
        db=db,
        student=current_student,
        target_role=payload.target_role,
        timeline_weeks=payload.timeline_weeks,
        focus_notes=payload.focus_notes,
        sync_to_tracker=payload.sync_to_tracker,
    )


@app.get("/api/roadmap", response_model=list[RoadmapOut])
def get_roadmaps(
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    return list_roadmaps(db, current_student.id)


@app.get("/api/progress", response_model=ProgressResponse)
def list_progress(
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    return get_student_progress(db, current_student.id)


@app.post("/api/progress", response_model=ProgressResponse, status_code=status.HTTP_201_CREATED)
def add_progress_item(
    payload: LearningItemCreate,
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    return create_learning_item(db, current_student, payload)


@app.patch("/api/progress/{item_id}", response_model=ProgressResponse)
def edit_progress_item(
    item_id: int,
    payload: LearningItemUpdate,
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    return update_learning_item(db, current_student, item_id, payload)


@app.delete("/api/progress/{item_id}", response_model=ProgressResponse)
def remove_progress_item(
    item_id: int,
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    return delete_learning_item(db, current_student, item_id)


@app.post("/api/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    if not payload.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    thread_id = (payload.thread_id or "").strip() or _default_thread_id(current_student.id)
    if not thread_id.startswith(f"student-{current_student.id}"):
        raise HTTPException(status_code=403, detail="Invalid conversation thread for student")

    gap_history = get_skill_gap_history(db, current_student.id, limit=1)
    latest_gap = gap_history[0] if gap_history else None
    progress = get_student_progress(db, current_student.id)

    gap_note = (
        f"readiness={latest_gap.readiness_score}% for {latest_gap.target_role}; "
        f"missing={[m.skill for m in latest_gap.missing_skills[:4]]}"
        if latest_gap
        else "not evaluated yet"
    )
    progress_note = (
        f"{progress.summary.completed}/{progress.summary.total} milestones completed "
        f"({progress.summary.completion_percent}%)"
    )

    profile_context = (
        f"[Student profile context: name={current_student.full_name}; "
        f"education={current_student.education}; branch={current_student.branch}; "
        f"college={current_student.college}; year={current_student.year_of_study}; "
        f"skills={current_student.skills}; career goal={current_student.career_goal}; "
        f"location={current_student.location}; skill-gap={gap_note}; "
        f"learning-progress={progress_note}. Use this context when relevant.]"
    )

    try:
        reply, persisted = ask_agent(
            user_message=payload.message.strip(),
            thread_id=thread_id,
            profile_context=profile_context,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI agent error: {exc}") from exc

    db.add(
        ChatMessage(
            student_id=current_student.id,
            thread_id=thread_id,
            role="user",
            content=payload.message.strip(),
        )
    )
    db.add(
        ChatMessage(
            student_id=current_student.id,
            thread_id=thread_id,
            role="assistant",
            content=reply,
        )
    )
    db.commit()

    return ChatResponse(reply=reply, thread_id=thread_id, checkpoint_persisted=persisted)


@app.get("/api/chat/history", response_model=list[ChatMessageOut])
def chat_history(
    thread_id: str | None = None,
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    resolved_thread = (thread_id or "").strip() or _default_thread_id(current_student.id)
    rows = db.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.student_id == current_student.id,
            ChatMessage.thread_id.in_([resolved_thread, ""]),
        )
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        .limit(50)
    ).all()
    return list(rows)


@app.get("/api/chat/state")
def chat_checkpoint_state(
    thread_id: str | None = None,
    current_student: Student = Depends(get_current_student),
):
    resolved_thread = (thread_id or "").strip() or _default_thread_id(current_student.id)
    if not resolved_thread.startswith(f"student-{current_student.id}"):
        raise HTTPException(status_code=403, detail="Invalid conversation thread for student")
    return get_thread_checkpoint_info(resolved_thread)


@app.post("/api/chat/reset")
def reset_chat_thread(
    thread_id: str | None = None,
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    resolved_thread = (thread_id or "").strip() or _default_thread_id(current_student.id)
    if not resolved_thread.startswith(f"student-{current_student.id}"):
        raise HTTPException(status_code=403, detail="Invalid conversation thread for student")
    reset_thread_checkpoints(resolved_thread)
    db.execute(
        delete(ChatMessage).where(
            ChatMessage.student_id == current_student.id,
            ChatMessage.thread_id.in_([resolved_thread, ""]),
        )
    )
    db.commit()
    return {"reset": True, "thread_id": resolved_thread}


@app.get("/api/jobs")
def jobs(skill: str, location: str = "India"):
    try:
        listings, source = search_jobs_with_source(skill, location)
        return {"jobs": listings, "source": source}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Job search error: {exc}") from exc


@app.post("/api/feedback", response_model=FeedbackOut, status_code=status.HTTP_201_CREATED)
def submit_feedback(
    payload: FeedbackCreate,
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    record = StudentFeedback(
        student_id=current_student.id,
        rating=payload.rating,
        most_useful_feature=payload.most_useful_feature.strip(),
        comments=payload.comments.strip(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@app.get("/api/feedback", response_model=list[FeedbackOut])
def list_my_feedback(
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(StudentFeedback)
            .where(StudentFeedback.student_id == current_student.id)
            .order_by(StudentFeedback.created_at.desc())
        ).all()
    )
