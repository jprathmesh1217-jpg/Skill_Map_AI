from urllib.parse import quote_plus, urlparse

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


def _portal_links_fallback(skill: str, location: str) -> list[dict]:
    """Return direct search links on major Indian student job/internship portals."""
    q = quote_plus(f"{skill} {location}".strip())
    slug = quote_plus(skill.strip().lower().replace(" ", "-"))
    loc_q = quote_plus(location.strip() or "India")
    return [
        {
            "title": f"{skill} Internships on Internshala",
            "company": "Internshala",
            "location": location,
            "apply_link": f"https://internshala.com/internships/keywords-{slug}/",
            "source": "Job Portals",
        },
        {
            "title": f"{skill} Entry-Level Jobs on LinkedIn",
            "company": "LinkedIn Jobs",
            "location": location,
            "apply_link": f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(skill)}&location={loc_q}",
            "source": "Job Portals",
        },
        {
            "title": f"{skill} Jobs on Naukri",
            "company": "Naukri.com",
            "location": location,
            "apply_link": f"https://www.naukri.com/{slug}-jobs?k={q}",
            "source": "Job Portals",
        },
        {
            "title": f"{skill} Opportunities on Unstop",
            "company": "Unstop",
            "location": location,
            "apply_link": f"https://unstop.com/internships?searchTerm={quote_plus(skill)}",
            "source": "Job Portals",
        },
    ]


def search_jobs_with_source(skill: str, location: str = "India") -> tuple[list[dict], str]:
    """Fetch live job/internship listings via JSearch, Tavily, or direct portal links."""
    if settings.rapidapi_key:
        try:
            jobs = _search_via_jsearch(skill, location)
            return jobs, "JSearch"
        except Exception:
            pass

    if settings.tavily_api_key:
        try:
            jobs = _search_via_tavily(skill, location)
            return jobs, "Tavily Web Search"
        except Exception:
            pass

    return _portal_links_fallback(skill, location), "Direct Job Portals"


def search_jobs(skill: str, location: str = "India") -> list[dict]:
    """Fetch job and internship listings for a skill and location."""
    jobs, _source = search_jobs_with_source(skill, location)
    return jobs
