from threading import Lock

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


_db_url = settings.safe_database_url
_engine_kwargs: dict = {"pool_pre_ping": True}
if _db_url.startswith("sqlite"):
    _engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(_db_url, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

_init_lock = Lock()
_initialized = False


def ensure_schema_updates() -> None:
    """Apply idempotent column additions and seed demo student if database is empty."""
    from app import models  # noqa: F401 - register models with Base.metadata

    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "postgresql":
        statements = [
            "ALTER TABLE students ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255) DEFAULT ''",
            "ALTER TABLE students ADD COLUMN IF NOT EXISTS role VARCHAR(30) DEFAULT 'student'",
            "ALTER TABLE students ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE",
            "ALTER TABLE students ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
            "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS thread_id VARCHAR(120) DEFAULT ''",
        ]
        with engine.begin() as conn:
            for stmt in statements:
                conn.execute(text(stmt))

    # Ensure demo login works out-of-the-box on fresh/serverless databases.
    with SessionLocal() as db:
        existing_demo = db.scalar(
            select(models.Student).where(models.Student.email == "aarav.student@example.com")
        )
        if not existing_demo:
            from app.services.auth import hash_password

            demo = models.Student(
                full_name="Aarav Sharma",
                email="aarav.student@example.com",
                password_hash=hash_password("Student@123"),
                education="B.Tech",
                branch="Computer Engineering",
                college="Pune Institute of Computer Technology",
                year_of_study="Third year",
                skills="Python, SQL, Excel",
                career_goal="Data Analyst",
                location="Pune, India",
            )
            db.add(demo)
            db.commit()


def ensure_initialized() -> None:
    global _initialized
    if _initialized:
        return
    with _init_lock:
        if not _initialized:
            ensure_schema_updates()
            _initialized = True


def get_db():
    ensure_initialized()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
