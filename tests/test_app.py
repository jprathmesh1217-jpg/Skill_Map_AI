from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.services import ai_agent


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_skill_map.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    ai_agent.close_checkpointer()

    # Force InMemorySaver for isolated SQLite test fixture; PG checkpointer is tested separately.
    with (
        patch("app.main.ensure_initialized", return_value=None),
        patch("app.services.ai_agent.settings.database_url", f"sqlite:///{db_file}"),
    ):
        ai_agent.init_checkpointer()
        with TestClient(app) as test_client:
            yield test_client

    app.dependency_overrides.clear()
    ai_agent.close_checkpointer()


def _register_student(
    client: TestClient,
    *,
    full_name: str = "Aarav Sharma",
    email: str = "aarav@college.edu",
    password: str = "pass1234",
    skills: str = "Python, SQL, Excel",
    career_goal: str = "Data Analyst",
):
    return client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "education": "B.Tech",
            "branch": "Computer Engineering",
            "college": "COEP",
            "year_of_study": "Third year",
            "skills": skills,
            "career_goal": career_goal,
            "location": "Pune, India",
        },
    )


def test_registration_login_and_auth_isolation(client: TestClient):
    # Unauthenticated access should fail with 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/progress").status_code == 401

    reg = _register_student(client)
    assert reg.status_code == 201
    data = reg.json()
    assert data["access_token"]
    assert data["student"]["email"] == "aarav@college.edu"
    student_id = data["student"]["id"]

    # Duplicate email rejected
    dup = _register_student(client)
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "aarav@college.edu", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # Valid login succeeds
    good_login = client.post(
        "/api/auth/login",
        json={"email": "aarav@college.edu", "password": "pass1234"},
    )
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["full_name"] == "Aarav Sharma"

    # Cross-student profile isolation
    other_reg = _register_student(
        client, full_name="Priya Nair", email="priya@college.edu", skills="HTML, CSS, JavaScript"
    )
    other_headers = {"Authorization": f"Bearer {other_reg.json()['access_token']}"}
    forbidden = client.get(f"/api/profile/{student_id}", headers=other_headers)
    assert forbidden.status_code == 403


def test_skill_gap_scoring_engine(client: TestClient):
    reg = _register_student(
        client,
        skills="Python, SQL, Excel",
        career_goal="Data Analyst",
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    res = client.post("/api/skill-gap/analyze", json={}, headers=headers)
    assert res.status_code == 200
    gap = res.json()
    assert gap["target_role"] == "Data Analyst"
    assert 40.0 <= gap["readiness_score"] <= 60.0
    matched_names = {m["skill"] for m in gap["matched_skills"]}
    missing_names = {m["skill"] for m in gap["missing_skills"]}
    assert {"SQL", "Python", "Excel"}.issubset(matched_names)
    assert "Power BI / Tableau" in missing_names

    latest = client.get("/api/skill-gap/latest", headers=headers)
    assert latest.status_code == 200
    assert latest.json()["latest"]["id"] == gap["id"]


def test_roadmap_generation_and_progress_tracker_sync(client: TestClient):
    reg = _register_student(
        client,
        skills="Python, SQL",
        career_goal="Data Analyst",
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Test deterministic fallback roadmap generation (no external network call needed)
    with patch("app.services.roadmap.settings.gemini_api_key", None):
        roadmap_res = client.post(
            "/api/roadmap/generate",
            json={"timeline_weeks": 6, "sync_to_tracker": True},
            headers=headers,
        )
    assert roadmap_res.status_code == 200
    roadmap = roadmap_res.json()
    assert roadmap["target_role"] == "Data Analyst"
    assert roadmap["timeline_weeks"] == 6
    assert len(roadmap["phases"]) >= 3

    # Progress tracker should now have synced milestones
    progress_res = client.get("/api/progress", headers=headers)
    assert progress_res.status_code == 200
    progress = progress_res.json()
    assert progress["summary"]["total"] >= 4
    assert progress["summary"]["completed"] == 0

    # Add a custom skill milestone for Excel and complete it -> should sync to skills and boost score
    add_res = client.post(
        "/api/progress",
        json={
            "title": "Learn Excel Pivot Tables & VLOOKUP",
            "category": "skill",
            "skill_tag": "Excel",
            "estimated_hours": 5,
        },
        headers=headers,
    )
    assert add_res.status_code == 201
    excel_item = next(
        item for item in add_res.json()["items"] if item["skill_tag"] == "Excel"
    )

    complete_res = client.patch(
        f"/api/progress/{excel_item['id']}",
        json={"status": "completed", "sync_skill": True},
        headers=headers,
    )
    assert complete_res.status_code == 200
    updated = complete_res.json()
    assert updated["summary"]["completed"] == 1
    assert updated["updated_readiness_score"] is not None

    me = client.get("/api/auth/me", headers=headers).json()
    assert "Excel" in me["skills"]


def test_chat_and_checkpointer_persistence_and_feedback(client: TestClient):
    from langchain.agents import create_agent
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage

    reg = _register_student(client)
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    fake_model = GenericFakeChatModel(
        messages=iter([
            AIMessage(content="Build a SQL + Power BI dashboard analyzing Indian e-commerce sales."),
            AIMessage(content="Next, deploy it with a clear README on GitHub."),
        ])
    )
    real_langgraph_agent = create_agent(
        model=fake_model,
        tools=[],
        system_prompt="You are Skill Map AI.",
        checkpointer=ai_agent.get_checkpointer(),
    )

    with patch("app.services.ai_agent.get_agent", return_value=real_langgraph_agent):
        chat_res = client.post(
            "/api/chat",
            json={"message": "What project should I build first?"},
            headers=headers,
        )
        assert chat_res.status_code == 200, chat_res.text
        body = chat_res.json()
        assert body["checkpoint_persisted"] is True
        assert "SQL + Power BI" in body["reply"]

        chat_res_2 = client.post(
            "/api/chat",
            json={"message": "What should I do after that?"},
            headers=headers,
        )
        assert chat_res_2.status_code == 200, chat_res_2.text

    state_res = client.get("/api/chat/state", headers=headers)
    assert state_res.status_code == 200
    assert state_res.json()["checkpoint_persisted"] is True
    assert state_res.json()["message_count"] >= 4

    history_res = client.get("/api/chat/history", headers=headers)
    assert history_res.status_code == 200
    assert len(history_res.json()) == 4

    # Submit student pilot testing feedback
    fb_res = client.post(
        "/api/feedback",
        json={
            "rating": 5,
            "most_useful_feature": "Skill-gap scoring",
            "comments": "Clear breakdown of missing skills for internships.",
        },
        headers=headers,
    )
    assert fb_res.status_code == 201
    assert fb_res.json()["rating"] == 5


def test_jobs_endpoint_falls_back_to_tavily(client: TestClient):
    tavily_jobs = [
        {
            "title": "Python Intern - Bengaluru",
            "company": "internshala.com",
            "location": "India",
            "apply_link": "https://internshala.com/example",
            "source": "Tavily Web Search",
        }
    ]
    with (
        patch("app.services.job_search._search_via_jsearch", side_effect=RuntimeError("404")),
        patch("app.services.job_search._search_via_tavily", return_value=tavily_jobs),
        patch("app.services.job_search.settings.rapidapi_key", "dummy"),
        patch("app.services.job_search.settings.tavily_api_key", "dummy"),
    ):
        res = client.get("/api/jobs?skill=Python&location=India")
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "Tavily Web Search"
    assert len(body["jobs"]) == 1
    assert body["jobs"][0]["title"] == "Python Intern - Bengaluru"


def test_vercel_entrypoint_imports_and_url_normalization():
    from api.index import app as vercel_app
    from app.config import normalize_database_url

    assert vercel_app.title == "Skill Map AI"
    assert normalize_database_url("postgres://user:pass@host.neon.tech/db?sslmode=require") == (
        "postgresql+psycopg://user:pass@host.neon.tech/db?sslmode=require"
    )
    with patch.dict("os.environ", {"VERCEL": "1"}):
        assert normalize_database_url("") == "sqlite:////tmp/skill_map_ai.db"
        assert (
            normalize_database_url("postgresql+psycopg://postgres:pw@localhost:5432/skill_map_db")
            == "sqlite:////tmp/skill_map_ai.db"
        )


def test_chat_and_jobs_fallback_without_api_keys(client: TestClient):
    reg = _register_student(client)
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    with patch("app.services.ai_agent.settings.gemini_api_key", None):
        chat_res = client.post(
            "/api/chat",
            json={"message": "What project should I build?"},
            headers=headers,
        )
    assert chat_res.status_code == 200
    assert "portfolio project" in chat_res.json()["reply"].lower()

    with (
        patch("app.services.job_search.settings.rapidapi_key", None),
        patch("app.services.job_search.settings.tavily_api_key", None),
    ):
        jobs_res = client.get("/api/jobs?skill=Python&location=India")
    assert jobs_res.status_code == 200
    assert jobs_res.json()["source"] == "Direct Job Portals"
    assert len(jobs_res.json()["jobs"]) >= 3
