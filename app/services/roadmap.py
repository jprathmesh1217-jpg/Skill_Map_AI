import json

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import CareerRoadmap, LearningItem, Student
from app.schemas import RoadmapMilestoneOut, RoadmapOut, RoadmapPhaseOut
from app.services.skill_gap import evaluate_and_save_skill_gap


class GeneratedMilestone(BaseModel):
    title: str
    category: str = Field(default="skill", description="One of: skill, project, course, interview")
    skill_tag: str = ""
    estimated_hours: int = Field(default=6, ge=1, le=60)
    resource_hint: str = ""
    resource_url: str = ""


class GeneratedPhase(BaseModel):
    phase: str
    weeks: str
    goal: str
    milestones: list[GeneratedMilestone]


class GeneratedRoadmapSpec(BaseModel):
    summary: str
    phases: list[GeneratedPhase]
    capstone_project: str
    interview_tips: list[str]


def _normalize_category(raw: str) -> str:
    cleaned = (raw or "").strip().lower()
    if cleaned in {"skill", "project", "course", "interview"}:
        return cleaned
    return "skill"


def _build_fallback_roadmap(
    student: Student,
    target_role: str,
    timeline_weeks: int,
    missing_skills: list[dict],
) -> GeneratedRoadmapSpec:
    """Create a structured, actionable roadmap when Gemini is unavailable."""
    p1_end = max(1, timeline_weeks // 3)
    p2_end = max(p1_end + 1, (2 * timeline_weeks) // 3)

    high_skills = [m["skill"] for m in missing_skills if m.get("priority") == "High"]
    other_skills = [m["skill"] for m in missing_skills if m.get("priority") != "High"]

    core_focus = high_skills or [m["skill"] for m in missing_skills[:2]] or [f"{target_role} Foundations"]
    secondary_focus = other_skills[:3] or ["Portfolio Project", "System & Tooling Practice"]

    phase1_milestones = [
        GeneratedMilestone(
            title=f"Master {skill} fundamentals & solve 15 practice exercises",
            category="skill",
            skill_tag=skill,
            estimated_hours=8,
            resource_hint="Official docs + hands-on mini exercises",
        )
        for skill in core_focus[:2]
    ]
    if not phase1_milestones:
        phase1_milestones.append(
            GeneratedMilestone(
                title=f"Strengthen core {target_role} fundamentals",
                category="course",
                skill_tag=target_role,
                estimated_hours=8,
                resource_hint="Structured beginner module",
            )
        )

    phase2_milestones = [
        GeneratedMilestone(
            title=f"Learn {skill} and apply it in a mini workflow",
            category="skill",
            skill_tag=skill,
            estimated_hours=6,
            resource_hint="Build a small repo on GitHub",
        )
        for skill in secondary_focus[:2]
    ]
    phase2_milestones.append(
        GeneratedMilestone(
            title=f"Build an end-to-end {target_role} portfolio project",
            category="project",
            skill_tag=core_focus[0],
            estimated_hours=12,
            resource_hint="Deploy live demo + write clear README with screenshots",
        )
    )

    phase3_milestones = [
        GeneratedMilestone(
            title=f"Prepare 20 role-specific interview questions for {target_role}",
            category="interview",
            skill_tag="Interview Prep",
            estimated_hours=6,
            resource_hint="Practice explaining project trade-offs aloud",
        ),
        GeneratedMilestone(
            title="Tailor resume, GitHub profile & apply to 10 internships",
            category="interview",
            skill_tag="Portfolio",
            estimated_hours=4,
            resource_hint="Use JSearch tab in Skill Map AI to find live openings",
        ),
    ]

    return GeneratedRoadmapSpec(
        summary=(
            f"A {timeline_weeks}-week action plan for {student.full_name} targeting {target_role}, "
            f"prioritizing missing core skills before portfolio projects and internship applications."
        ),
        phases=[
            GeneratedPhase(
                phase="Phase 1: Core Foundations",
                weeks=f"Weeks 1–{p1_end}",
                goal="Close high-priority technical gaps needed for screening.",
                milestones=phase1_milestones,
            ),
            GeneratedPhase(
                phase="Phase 2: Applied Tools & Portfolio",
                weeks=f"Weeks {p1_end + 1}–{p2_end}",
                goal="Combine supporting tools into real, demonstrable work.",
                milestones=phase2_milestones,
            ),
            GeneratedPhase(
                phase="Phase 3: Capstone & Placement Prep",
                weeks=f"Weeks {p2_end + 1}–{timeline_weeks}",
                goal="Polish projects, practice interviews, and apply consistently.",
                milestones=phase3_milestones,
            ),
        ],
        capstone_project=(
            f"Build and deploy a production-style {target_role} project solving an Indian student or "
            "campus problem, hosted on GitHub with clear metrics and documentation."
        ),
        interview_tips=[
            "Keep your resume to 1 page and lead with quantified project outcomes.",
            "Be ready to walk through architecture decisions and edge cases in your top project.",
            "Apply early and track follow-ups consistently each week.",
        ],
    )


def _generate_with_gemini(
    student: Student,
    target_role: str,
    timeline_weeks: int,
    readiness_score: float,
    matched_skills: list[dict],
    missing_skills: list[dict],
    focus_notes: str,
) -> tuple[GeneratedRoadmapSpec, str]:
    if not settings.gemini_api_key:
        return (
            _build_fallback_roadmap(student, target_role, timeline_weeks, missing_skills),
            "rule-based",
        )

    try:
        from langchain.chat_models import init_chat_model

        model = init_chat_model(
            model=f"google_genai:{settings.gemini_model}",
            api_key=settings.gemini_api_key,
        ).with_structured_output(GeneratedRoadmapSpec)

        prompt = f"""
Create a practical, beginner-friendly {timeline_weeks}-week career roadmap for an Indian college student.

Student Profile:
- Name: {student.full_name}
- Education: {student.education} ({student.branch}), Year: {student.year_of_study}
- Location: {student.location}
- Current Skills: {student.skills or 'None listed yet'}
- Target Role: {target_role}
- Current Readiness Score: {readiness_score}%
- Matched Skills: {[m['skill'] for m in matched_skills]}
- Missing Skills (prioritized): {missing_skills}
- Extra Focus Notes: {focus_notes or 'None'}

Requirements:
- Split into 3 or 4 clear phases covering Weeks 1 to {timeline_weeks}.
- Each phase should have 2 to 3 concrete milestones with category in ['skill', 'project', 'course', 'interview'].
- Set skill_tag to a concise single skill name (e.g., 'SQL', 'FastAPI', 'React') when learning a skill so it can be tracked.
- Only include verified real-world resource hints (do not invent fake URLs; leave resource_url empty unless citing a well-known official docs URL like https://docs.python.org).
- Include 1 realistic capstone_project and 3 concise interview_tips.
"""
        spec = model.invoke(prompt)
        if spec and spec.phases:
            return spec, "gemini"
    except Exception:
        pass

    return (
        _build_fallback_roadmap(student, target_role, timeline_weeks, missing_skills),
        "rule-based",
    )


def roadmap_to_schema(record: CareerRoadmap) -> RoadmapOut:
    data = json.loads(record.roadmap_json or "{}")
    phases = [RoadmapPhaseOut(**p) for p in data.get("phases", [])]
    return RoadmapOut(
        id=record.id,
        target_role=record.target_role,
        timeline_weeks=record.timeline_weeks,
        summary=record.summary,
        phases=phases,
        capstone_project=data.get("capstone_project", ""),
        interview_tips=data.get("interview_tips", []),
        source=record.source,
        created_at=record.created_at,
    )


def generate_and_save_roadmap(
    db: Session,
    student: Student,
    target_role: str | None = None,
    timeline_weeks: int = 8,
    focus_notes: str = "",
    sync_to_tracker: bool = True,
) -> RoadmapOut:
    """Generate a personalized career roadmap, persist it, and optionally populate tracker items."""
    assessment = evaluate_and_save_skill_gap(db, student, target_role=target_role)

    spec, source = _generate_with_gemini(
        student=student,
        target_role=assessment.target_role,
        timeline_weeks=timeline_weeks,
        readiness_score=assessment.readiness_score,
        matched_skills=[m.model_dump() for m in assessment.matched_skills],
        missing_skills=[m.model_dump() for m in assessment.missing_skills],
        focus_notes=focus_notes,
    )

    normalized_phases = []
    for phase in spec.phases:
        milestones = [
            {
                "title": m.title,
                "category": _normalize_category(m.category),
                "skill_tag": m.skill_tag.strip(),
                "estimated_hours": max(1, min(60, int(m.estimated_hours))),
                "resource_hint": m.resource_hint,
                "resource_url": m.resource_url,
            }
            for m in phase.milestones
        ]
        normalized_phases.append(
            {
                "phase": phase.phase,
                "weeks": phase.weeks,
                "goal": phase.goal,
                "milestones": milestones,
            }
        )

    payload = {
        "phases": normalized_phases,
        "capstone_project": spec.capstone_project,
        "interview_tips": spec.interview_tips,
    }

    record = CareerRoadmap(
        student_id=student.id,
        target_role=assessment.target_role,
        timeline_weeks=timeline_weeks,
        summary=spec.summary,
        roadmap_json=json.dumps(payload),
        source=source,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    if sync_to_tracker:
        for phase in normalized_phases:
            for item in phase["milestones"]:
                db.add(
                    LearningItem(
                        student_id=student.id,
                        roadmap_id=record.id,
                        title=item["title"][:220],
                        category=item["category"],
                        skill_tag=item["skill_tag"][:80],
                        phase=phase["phase"][:80],
                        status="todo",
                        estimated_hours=item["estimated_hours"],
                        notes=item["resource_hint"],
                        resource_url=item["resource_url"][:500],
                    )
                )
        db.commit()

    return roadmap_to_schema(record)


def list_roadmaps(db: Session, student_id: int, limit: int = 5) -> list[RoadmapOut]:
    rows = db.scalars(
        select(CareerRoadmap)
        .where(CareerRoadmap.student_id == student_id)
        .order_by(CareerRoadmap.created_at.desc(), CareerRoadmap.id.desc())
        .limit(limit)
    ).all()
    return [roadmap_to_schema(row) for row in rows]
