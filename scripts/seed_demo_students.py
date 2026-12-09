"""Seed realistic student profiles for UAT / testing with actual students."""

from sqlalchemy import select

from app.database import SessionLocal, ensure_schema_updates
from app.models import Student
from app.services.auth import hash_password
from app.services.roadmap import generate_and_save_roadmap
from app.services.skill_gap import evaluate_and_save_skill_gap

DEMO_STUDENTS = [
    {
        "full_name": "Aarav Sharma",
        "email": "aarav.student@example.com",
        "password": "Student@123",
        "education": "B.Tech",
        "branch": "Computer Engineering",
        "college": "Pune Institute of Computer Technology",
        "year_of_study": "Third year",
        "skills": "Python, SQL, Excel",
        "career_goal": "Data Analyst",
        "location": "Pune, India",
    },
    {
        "full_name": "Priya Nair",
        "email": "priya.student@example.com",
        "password": "Student@123",
        "education": "B.E.",
        "branch": "Information Technology",
        "college": "VIT Vellore",
        "year_of_study": "Final year",
        "skills": "HTML, CSS, JavaScript, React, Git",
        "career_goal": "Full Stack Developer",
        "location": "Bengaluru, India",
    },
    {
        "full_name": "Rohan Kulkarni",
        "email": "rohan.student@example.com",
        "password": "Student@123",
        "education": "B.Tech",
        "branch": "AI & Data Science",
        "college": "COEP Technological University",
        "year_of_study": "Second year",
        "skills": "Python, Pandas, Git",
        "career_goal": "AI Engineer",
        "location": "Mumbai, India",
    },
]


def seed() -> None:
    ensure_schema_updates()
    db = SessionLocal()
    try:
        for item in DEMO_STUDENTS:
            existing = db.scalar(select(Student).where(Student.email == item["email"]))
            if existing:
                print(f"Skipping existing student: {item['email']}")
                continue

            data = {k: v for k, v in item.items() if k != "password"}
            student = Student(password_hash=hash_password(item["password"]), **data)
            db.add(student)
            db.commit()
            db.refresh(student)

            gap = evaluate_and_save_skill_gap(db, student)
            roadmap = generate_and_save_roadmap(db, student, timeline_weeks=8, sync_to_tracker=True)
            print(
                f"Seeded {student.full_name} ({student.email}) | "
                f"Readiness: {gap.readiness_score}% | Roadmap #{roadmap.id}"
            )
    finally:
        db.close()


if __name__ == "__main__":
    seed()

