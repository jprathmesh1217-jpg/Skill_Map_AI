# Skill Map AI – Version 2.0 (Complete Prototype)

Full-stack student career guidance web application built with **FastAPI**, **PostgreSQL**, **LangChain + LangGraph (`PostgresSaver`)**, **Google Gemini**, **Tavily**, **RapidAPI JSearch**, and a vanilla **HTML/CSS/JS** dashboard.

## Implemented Milestones (12 / 12)
1. VS Code project setup
2. Gemini AI integration (`gemini-2.5-flash`)
3. Tavily & JSearch integration
4. FastAPI backend
5. PostgreSQL connection & automatic schema updates
6. HTML/CSS/JS interactive dashboard
7. **Student registration & secure login** (`bcrypt` password hashing + `HS256` JWT auth)
8. **Skill-gap scoring engine** (weighted role benchmarks + priority gap breakdown + score history)
9. **AI career roadmap generator** (Gemini structured output with deterministic fallback + milestone sync)
10. **Learning progress tracker** (status workflow, hours tracking, automatic skill sync & readiness recalculation)
11. **Persistent LangGraph checkpointer** (`PostgresSaver` storing multi-turn agent state in PostgreSQL)
12. **Student pilot testing support** (`tests/test_app.py`, `scripts/seed_demo_students.py`, and in-app UAT feedback form)

## Requirements
- Python 3.11+ (tested on Python 3.14)
- PostgreSQL installed and running
- Gemini API key
- Tavily and RapidAPI keys (optional for initial startup; needed for web/job search features)

## 1. Create the database
Open pgAdmin or `psql`, connect to your local PostgreSQL server, and run:

```sql
CREATE DATABASE skill_map_db;
```

## 2. Configure environment
Copy `.env.example` to `.env` and add your real API keys, PostgreSQL password, and `JWT_SECRET_KEY`.
Do not share `.env` or upload it to GitHub.

## 3. Install dependencies
macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 4. Start the app
Run from the project root:

```bash
uvicorn app.main:app --reload
```

Open:
- Web app: http://127.0.0.1:8000
- API documentation: http://127.0.0.1:8000/docs
- Health check (includes LangGraph checkpointer status): http://127.0.0.1:8000/api/health

## 5. Automated Tests & Pilot Student Testing
Run the automated test suite:

```bash
python -m pytest -v
```

Seed 3 sample student accounts (Aarav, Priya, Rohan — password `Student@123`) for pilot demos and user testing:

```bash
python -m scripts.seed_demo_students
```

Real students can also register directly on the dashboard, run their skill-gap assessment, generate a personalized roadmap, track milestones, chat with persistent LangGraph memory, and submit pilot testing feedback via the **Student testing feedback** panel.

## 6. Deploy on Vercel (via GitHub)
This repository includes `vercel.json`, `api/index.py`, and `.vercelignore` for Vercel Python serverless deployment:

1. Push your changes to GitHub (`origin/main`).
2. In **Vercel Dashboard → Project Settings → Environment Variables**, add:
   - `GEMINI_API_KEY`
   - `TAVILY_API_KEY` (also powers live job search fallback)
   - `JWT_SECRET_KEY` (a strong random string)
   - `DATABASE_URL` *(recommended for persistent storage: a cloud PostgreSQL URL such as Neon or Supabase; if omitted on Vercel, the app falls back to temporary `/tmp` SQLite so the UI still loads).*
3. Trigger a redeploy in Vercel — Vercel automatically deploys on every push to `main`.
