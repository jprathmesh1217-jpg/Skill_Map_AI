from functools import lru_cache

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import settings
from app.services.job_search import search_jobs

_pg_pool: ConnectionPool | None = None
_checkpointer: PostgresSaver | InMemorySaver | None = None
_checkpointer_backend: str = "uninitialized"


def _libpq_url(database_url: str) -> str:
    return database_url.replace("postgresql+psycopg://", "postgresql://", 1)


def init_checkpointer() -> str:
    """Initialize a persistent LangGraph PostgresSaver checkpointer (or InMemorySaver for non-PG)."""
    global _pg_pool, _checkpointer, _checkpointer_backend

    if _checkpointer is not None:
        return _checkpointer_backend

    if settings.safe_database_url.startswith("postgresql"):
        conninfo = _libpq_url(settings.safe_database_url)
        pool = ConnectionPool(
            conninfo=conninfo,
            max_size=10,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
            open=False,
        )
        pool.open(wait=True, timeout=10)
        saver = PostgresSaver(pool)
        saver.setup()
        _pg_pool = pool
        _checkpointer = saver
        _checkpointer_backend = "postgres"
    else:
        _checkpointer = InMemorySaver()
        _checkpointer_backend = "memory"

    get_agent.cache_clear()
    return _checkpointer_backend


def close_checkpointer() -> None:
    """Close the checkpointer connection pool cleanly on shutdown."""
    global _pg_pool, _checkpointer, _checkpointer_backend
    if _pg_pool is not None:
        _pg_pool.close()
        _pg_pool = None
    _checkpointer = None
    _checkpointer_backend = "uninitialized"
    get_agent.cache_clear()


def get_checkpointer():
    if _checkpointer is None:
        init_checkpointer()
    return _checkpointer


def get_checkpointer_status() -> dict:
    return {
        "backend": _checkpointer_backend,
        "persistent": _checkpointer_backend == "postgres",
    }


def get_thread_checkpoint_info(thread_id: str) -> dict:
    """Inspect persisted LangGraph checkpoint metadata for a conversation thread."""
    saver = get_checkpointer()
    tup = saver.get_tuple({"configurable": {"thread_id": thread_id}})
    if not tup:
        return {
            "thread_id": thread_id,
            "checkpoint_persisted": False,
            "backend": _checkpointer_backend,
            "message_count": 0,
        }
    messages = tup.checkpoint.get("channel_values", {}).get("messages", [])
    return {
        "thread_id": thread_id,
        "checkpoint_persisted": True,
        "checkpoint_id": tup.checkpoint.get("id"),
        "backend": _checkpointer_backend,
        "message_count": len(messages),
    }


def reset_thread_checkpoints(thread_id: str) -> None:
    saver = get_checkpointer()
    if hasattr(saver, "delete_thread"):
        saver.delete_thread(thread_id)


@tool
def find_jobs(skill: str, location: str = "India") -> list[dict]:
    """Find current job and internship listings for a skill and location in India."""
    return search_jobs(skill, location)


@lru_cache(maxsize=1)
def get_agent():
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it to your .env file.")

    model = init_chat_model(
        model=f"google_genai:{settings.gemini_model}",
        api_key=settings.gemini_api_key,
    )

    tools = [find_jobs]
    if settings.tavily_api_key:
        from langchain_tavily import TavilySearch

        tools.append(
            TavilySearch(
                max_results=5,
                search_depth="advanced",
                tavily_api_key=settings.tavily_api_key,
            )
        )

    system_prompt = """
You are Skill Map AI, a helpful career assistant for college students in India.

Help students understand skill demand, career options, skill gaps, learning plans,
projects, internships and jobs. Use the available search tools when current market
information or live job listings are requested.

Be practical and beginner-friendly. Clearly distinguish verified job listing details
from general career advice. Never invent job openings, salaries, links, or statistics.
Ask a brief clarifying question if the student's target role or context is unclear.
Use the student's saved profile, skill-gap readiness score, and learning progress context when provided.
"""

    return create_agent(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        checkpointer=get_checkpointer(),
    )


def _extract_reply_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("text"):
                parts.append(block["text"])
        return "\n".join(parts) or str(content)
    return str(content)


def _fallback_career_reply(user_message: str, profile_context: str) -> str:
    """Provide helpful profile-aware career guidance when GEMINI_API_KEY is not configured."""
    lower = user_message.lower()
    if "project" in lower:
        advice = (
            "Start with a 1-to-2 week portfolio project directly tied to your target role:\n"
            "1. Pick a real Indian dataset or campus problem.\n"
            "2. Build an end-to-end solution (data cleaning/API + clean UI or dashboard).\n"
            "3. Publish it on GitHub with a clear README, screenshots, and measurable results."
        )
    elif "intern" in lower or "job" in lower:
        advice = (
            "To land internships faster:\n"
            "1. Close your top 2 High-priority gaps in the Skill-Gap Score tab.\n"
            "2. Add 2 deployed projects to a crisp 1-page resume.\n"
            "3. Use the Find Jobs tab to search Internshala, LinkedIn, and Naukri weekly."
        )
    else:
        advice = (
            "Focus on closing your highest-priority missing skills first, then complete the "
            "milestones in your Roadmap & Tracker tab so your readiness score climbs above 75%."
        )

    return (
        f"{advice}\n\n"
        f"(Context used: {profile_context or 'Student profile'})\n"
        "Note: Add GEMINI_API_KEY in your environment variables for live Gemini AI & web-search answers."
    )


def ask_agent(
    user_message: str,
    thread_id: str,
    profile_context: str = "",
) -> tuple[str, bool]:
    """Invoke the persistent LangGraph agent for a student's thread_id."""
    if not settings.gemini_api_key:
        return _fallback_career_reply(user_message, profile_context), False

    try:
        agent = get_agent()
        prompt_text = f"{user_message}\n\n{profile_context}".strip() if profile_context else user_message
        result = agent.invoke(
            {"messages": [{"role": "user", "content": prompt_text}]},
            config={"configurable": {"thread_id": thread_id}},
        )
        reply = _extract_reply_text(result["messages"][-1].content)
        persisted = get_thread_checkpoint_info(thread_id).get("checkpoint_persisted", False)
        return reply, persisted
    except Exception:
        return _fallback_career_reply(user_message, profile_context), False
