from urllib.parse import urlparse

import requests

from app.config import settings


def _search_via_jsearch(skill: str, location: str) -> list[dict]:
    if not settings.rapidapi_key:
        raise RuntimeError("RAPIDAPI_KEY is not configured.")

    url = "https://jsearch.p.rapidapi.com/search"
    headers = {
        "x-rapidapi-key": settings.rapidapi_key,
        "x-rapidapi-host": "jsearch.p.rapidapi.com",
    }
    params = {
        "query": f"{skill} jobs in {location}",
        "page": "1",
        "num_pages": "1",
        "country": "in",
        "employment_types": "INTERN,FULLTIME",
        "job_requirements": "no_experience,under_3_years_experience",
    }

    response = requests.get(url, headers=headers, params=params, timeout=15)
    response.raise_for_status()
    payload = response.json()

    results = []
    for job in payload.get("data", []):
        results.append(
            {
                "title": job.get("job_title"),
                "company": job.get("employer_name"),
                "location": ", ".join(
                    part for part in [job.get("job_city"), job.get("job_country")] if part
                )
                or location,
                "apply_link": job.get("job_apply_link"),
                "source": "JSearch",
            }
        )
    return results


def _search_via_tavily(skill: str, location: str) -> list[dict]:
    if not settings.tavily_api_key:
        raise RuntimeError("TAVILY_API_KEY is not configured.")

    from langchain_tavily import TavilySearch

    tool = TavilySearch(
        max_results=6,
        search_depth="basic",
        tavily_api_key=settings.tavily_api_key,
    )
    query = f"{skill} internship or entry level job openings in {location}"
    raw = tool.invoke({"query": query})
    items = raw.get("results", []) if isinstance(raw, dict) else []

    results = []
    for item in items:
        url = item.get("url", "")
        domain = urlparse(url).netloc.replace("www.", "") if url else "Web listing"
        results.append(
            {
                "title": item.get("title") or f"{skill} opportunity",
                "company": domain,
                "location": location,
                "apply_link": url or None,
                "source": "Tavily Web Search",
            }
        )
    return results


def search_jobs_with_source(skill: str, location: str = "India") -> tuple[list[dict], str]:
    """Fetch live job/internship listings via RapidAPI JSearch with Tavily fallback."""
    jsearch_error = None
    if settings.rapidapi_key:
        try:
            jobs = _search_via_jsearch(skill, location)
            return jobs, "JSearch"
        except Exception as exc:
            jsearch_error = exc

    if settings.tavily_api_key:
        try:
            jobs = _search_via_tavily(skill, location)
            return jobs, "Tavily Web Search"
        except Exception as tavily_exc:
            raise RuntimeError(
                f"Job search failed (JSearch: {jsearch_error}; Tavily: {tavily_exc})"
            ) from tavily_exc

    if jsearch_error:
        raise RuntimeError(f"JSearch error: {jsearch_error}")
    raise RuntimeError("Add RAPIDAPI_KEY or TAVILY_API_KEY to .env to search live jobs.")


def search_jobs(skill: str, location: str = "India") -> list[dict]:
    """Fetch job and internship listings for a skill and location."""
    jobs, _source = search_jobs_with_source(skill, location)
    return jobs
