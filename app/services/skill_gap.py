import json
import re
from dataclasses import dataclass

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import SkillGapAssessment, Student
from app.schemas import MatchedSkillOut, MissingSkillOut, SkillGapOut


@dataclass(frozen=True)
class BenchmarkSkill:
    label: str
    aliases: tuple[str, ...]
    category: str
    weight: float
    reason: str


ROLE_CATALOG: dict[str, list[BenchmarkSkill]] = {
    "Data Analyst": [
        BenchmarkSkill("SQL", ("sql", "mysql", "postgresql", "postgres", "sqlite", "tsql"), "Core", 2.0, "Essential for querying and joining business datasets."),
        BenchmarkSkill("Python", ("python", "py"), "Core", 2.0, "Used for data cleaning, automation, and analysis."),
        BenchmarkSkill("Excel", ("excel", "microsoft excel", "spreadsheets", "google sheets"), "Core", 1.5, "Standard tool for quick exploration and business reporting."),
        BenchmarkSkill("Power BI / Tableau", ("power bi", "powerbi", "tableau", "looker"), "Tools", 1.5, "Required to build interactive KPI dashboards for stakeholders."),
        BenchmarkSkill("Statistics & Probability", ("statistics", "stats", "probability", "hypothesis testing", "a/b testing"), "Core", 1.5, "Needed to interpret trends, variance, and experiments accurately."),
        BenchmarkSkill("Pandas & NumPy", ("pandas", "numpy", "data analysis"), "Libraries", 1.0, "Core Python libraries for tabular manipulation."),
        BenchmarkSkill("Data Visualization", ("data visualization", "matplotlib", "seaborn", "plotly", "visualization"), "Tools", 1.0, "Helps communicate insights clearly through charts."),
        BenchmarkSkill("Git & GitHub", ("git", "github"), "Workflow", 1.0, "Demonstrates version control and reproducible portfolio projects."),
    ],
    "ML Engineer": [
        BenchmarkSkill("Python", ("python", "py"), "Core", 2.0, "Primary language across ML training and serving pipelines."),
        BenchmarkSkill("Machine Learning", ("machine learning", "ml", "supervised learning", "regression", "classification"), "Core", 2.0, "Foundational modeling algorithms and evaluation metrics."),
        BenchmarkSkill("Statistics & Linear Algebra", ("statistics", "probability", "linear algebra", "math"), "Core", 1.5, "Underpins loss functions, optimization, and model diagnostics."),
        BenchmarkSkill("Scikit-learn", ("scikit-learn", "sklearn", "scikit learn"), "Libraries", 1.5, "Industry-standard library for classical ML workflows."),
        BenchmarkSkill("SQL", ("sql", "postgresql", "postgres", "mysql"), "Data", 1.5, "Needed to extract training datasets from production databases."),
        BenchmarkSkill("Deep Learning (PyTorch / TensorFlow)", ("deep learning", "pytorch", "tensorflow", "keras", "neural networks"), "Advanced", 1.5, "Required for vision, NLP, and modern neural architectures."),
        BenchmarkSkill("Pandas & NumPy", ("pandas", "numpy"), "Libraries", 1.0, "Essential for feature engineering and preprocessing."),
        BenchmarkSkill("FastAPI / Model Deployment", ("fastapi", "flask", "docker", "mlops", "deployment", "rest api"), "Engineering", 1.0, "Turns notebooks into production inference services."),
        BenchmarkSkill("Git & GitHub", ("git", "github"), "Workflow", 1.0, "Standard engineering workflow for team collaboration."),
    ],
    "AI Engineer": [
        BenchmarkSkill("Python", ("python", "py"), "Core", 2.0, "Primary language for LLM orchestration and AI backends."),
        BenchmarkSkill("LLMs & Prompt Engineering", ("llm", "llms", "prompt engineering", "gemini", "openai", "genai", "generative ai"), "Core", 2.0, "Core competency for building reliable AI applications."),
        BenchmarkSkill("LangChain / LangGraph", ("langchain", "langgraph", "ai agents", "agents"), "Frameworks", 1.5, "Used for stateful multi-step agentic workflows and tool use."),
        BenchmarkSkill("RAG & Vector Databases", ("rag", "retrieval augmented generation", "vector database", "pgvector", "pinecone", "chroma", "faiss", "embeddings"), "Architecture", 1.5, "Enables grounded answers over private documents and data."),
        BenchmarkSkill("FastAPI & REST APIs", ("fastapi", "rest api", "rest apis", "apis", "api", "backend"), "Engineering", 1.5, "Needed to expose AI workflows as responsive web services."),
        BenchmarkSkill("SQL & PostgreSQL", ("sql", "postgresql", "postgres", "databases"), "Data", 1.0, "Stores user profiles, chat history, and agent checkpoints."),
        BenchmarkSkill("Evaluation & Guardrails", ("evals", "evaluation", "testing", "pytest", "guardrails"), "Quality", 1.0, "Ensures AI outputs are accurate, safe, and regression-free."),
        BenchmarkSkill("Git & GitHub", ("git", "github"), "Workflow", 1.0, "Required for collaborative development and deployment."),
    ],
    "Backend Developer": [
        BenchmarkSkill("Python / Java / Node.js", ("python", "java", "node", "nodejs", "node.js", "go", "golang", "c#"), "Core", 2.0, "Primary server-side programming language."),
        BenchmarkSkill("SQL & Databases", ("sql", "postgresql", "postgres", "mysql", "mongodb", "databases", "dbms"), "Core", 2.0, "Essential for schema design, indexing, and reliable persistence."),
        BenchmarkSkill("REST APIs", ("rest", "rest api", "rest apis", "api", "apis", "graphql"), "Core", 2.0, "Core interface between clients, mobile apps, and microservices."),
        BenchmarkSkill("Backend Framework (FastAPI / Django / Express / Spring)", ("fastapi", "django", "flask", "express", "spring", "spring boot", "nestjs"), "Frameworks", 1.5, "Accelerates routing, validation, and dependency injection."),
        BenchmarkSkill("Authentication & Security", ("auth", "authentication", "jwt", "oauth", "security", "bcrypt"), "Engineering", 1.5, "Protects user accounts and API endpoints."),
        BenchmarkSkill("Git & GitHub", ("git", "github"), "Workflow", 1.5, "Required for branching, PR reviews, and CI workflows."),
        BenchmarkSkill("Docker & Deployment", ("docker", "kubernetes", "aws", "cloud", "linux", "ci/cd"), "DevOps", 1.0, "Standardizes builds and production hosting."),
        BenchmarkSkill("Automated Testing", ("pytest", "testing", "unit testing", "jest", "junit"), "Quality", 1.0, "Prevents regressions as backend APIs evolve."),
    ],
    "Full Stack Developer": [
        BenchmarkSkill("HTML & CSS", ("html", "html5", "css", "css3", "tailwind", "tailwindcss", "bootstrap"), "Frontend", 1.5, "Building blocks of accessible, responsive web layouts."),
        BenchmarkSkill("JavaScript / TypeScript", ("javascript", "js", "typescript", "ts"), "Core", 2.0, "Core language of browser interactivity and modern web stacks."),
        BenchmarkSkill("React / Next.js / Vue", ("react", "reactjs", "next.js", "nextjs", "vue", "angular"), "Frontend", 2.0, "Component framework expected across most full-stack roles."),
        BenchmarkSkill("Backend Language & APIs", ("node", "nodejs", "node.js", "express", "python", "fastapi", "django", "rest api", "rest apis"), "Backend", 2.0, "Powers business logic, auth, and server endpoints."),
        BenchmarkSkill("SQL / PostgreSQL", ("sql", "postgresql", "postgres", "mysql", "mongodb", "database"), "Data", 1.5, "Persists structured application and user data."),
        BenchmarkSkill("Authentication & State", ("jwt", "auth", "authentication", "oauth", "session"), "Engineering", 1.0, "Handles login flows and protected user routes."),
        BenchmarkSkill("Git & GitHub", ("git", "github"), "Workflow", 1.0, "Essential for source control and team collaboration."),
        BenchmarkSkill("Cloud Deployment", ("vercel", "render", "docker", "aws", "deployment", "linux"), "DevOps", 1.0, "Demonstrates ability to ship live applications."),
    ],
    "Frontend Developer": [
        BenchmarkSkill("HTML5 & Semantic Markup", ("html", "html5", "accessibility", "a11y"), "Core", 1.5, "Forms accessible, SEO-friendly page structures."),
        BenchmarkSkill("CSS3 & Responsive Design", ("css", "css3", "tailwind", "tailwindcss", "flexbox", "grid", "responsive design"), "Core", 1.5, "Ensures layouts adapt cleanly across mobile and desktop."),
        BenchmarkSkill("JavaScript (ES6+)", ("javascript", "js", "es6", "dom"), "Core", 2.0, "Drives client-side state, async fetching, and UI logic."),
        BenchmarkSkill("React", ("react", "reactjs", "next.js", "nextjs"), "Frameworks", 2.0, "Most widely requested UI library for frontend internships."),
        BenchmarkSkill("TypeScript", ("typescript", "ts"), "Core", 1.5, "Catches UI data bugs early in production codebases."),
        BenchmarkSkill("REST API Integration", ("fetch", "axios", "rest api", "rest apis", "api", "graphql"), "Integration", 1.0, "Connects frontend views cleanly to backend services."),
        BenchmarkSkill("Git & GitHub", ("git", "github"), "Workflow", 1.0, "Standard workflow for collaborating on frontend code."),
    ],
    "Cloud / DevOps Engineer": [
        BenchmarkSkill("Linux & Shell Scripting", ("linux", "bash", "shell", "ubuntu", "cli"), "Core", 2.0, "Foundation for managing cloud servers and containers."),
        BenchmarkSkill("Git & CI/CD", ("git", "github", "github actions", "jenkins", "ci/cd", "cicd"), "Core", 2.0, "Automates build, test, and deployment pipelines."),
        BenchmarkSkill("Docker & Containers", ("docker", "containers", "docker-compose"), "Core", 2.0, "Packages applications consistently across environments."),
        BenchmarkSkill("AWS / GCP / Azure", ("aws", "gcp", "azure", "cloud"), "Cloud", 2.0, "Core cloud provider skills for compute, storage, and IAM."),
        BenchmarkSkill("Networking & DNS", ("networking", "tcp/ip", "dns", "http", "nginx", "load balancing"), "Infrastructure", 1.5, "Essential for debugging connectivity, ports, and TLS."),
        BenchmarkSkill("Kubernetes", ("kubernetes", "k8s", "helm"), "Orchestration", 1.5, "Manages scalable container workloads in production."),
        BenchmarkSkill("Python / Go Scripting", ("python", "go", "golang", "automation"), "Automation", 1.0, "Useful for infrastructure tooling and APIs."),
    ],
    "Software Engineer": [
        BenchmarkSkill("Data Structures & Algorithms", ("dsa", "data structures", "algorithms", "data structures & algorithms", "leetcode", "competitive programming"), "Core", 2.0, "Primary filter in campus placements and technical interviews."),
        BenchmarkSkill("Programming Language (Python / Java / C++)", ("python", "java", "c++", "cpp", "c#", "go"), "Core", 2.0, "Fluency in at least one general-purpose backend language."),
        BenchmarkSkill("Object-Oriented Programming", ("oop", "oops", "object-oriented programming", "design patterns"), "Core", 1.5, "Needed for maintainable system design and LLD rounds."),
        BenchmarkSkill("SQL & DBMS", ("sql", "dbms", "postgresql", "mysql", "databases"), "Core", 1.5, "Commonly tested in interviews and backend projects."),
        BenchmarkSkill("Git & GitHub", ("git", "github"), "Workflow", 1.5, "Shows collaborative coding and project hygiene."),
        BenchmarkSkill("OS & Computer Networks", ("os", "operating systems", "computer networks", "networking"), "CS Fundamentals", 1.0, "Frequently asked in entry-level SDE interviews."),
        BenchmarkSkill("REST APIs & Web Basics", ("rest api", "rest apis", "fastapi", "flask", "spring", "node", "html"), "Applied", 1.0, "Helps turn fundamentals into real full-stack projects."),
    ],
    "Cybersecurity Analyst": [
        BenchmarkSkill("Networking & TCP/IP", ("networking", "tcp/ip", "wireshark", "osi", "dns"), "Core", 2.0, "Crucial for packet inspection and detecting anomalies."),
        BenchmarkSkill("Linux", ("linux", "kali", "bash", "ubuntu"), "Core", 2.0, "Primary OS for security tooling and server hardening."),
        BenchmarkSkill("Security & OWASP Top 10", ("cybersecurity", "security", "owasp", "web security", "cryptography"), "Core", 2.0, "Core concepts for securing applications and data."),
        BenchmarkSkill("Python Scripting", ("python", "scripting", "bash"), "Automation", 1.5, "Automates log parsing, scanning, and incident triage."),
        BenchmarkSkill("SIEM & Log Analysis", ("siem", "splunk", "wazuh", "log analysis", "soc"), "Operations", 1.5, "Core day-to-day SOC analyst capability."),
        BenchmarkSkill("Vulnerability Assessment", ("nmap", "burp suite", "metasploit", "penetration testing", "vulnerability assessment"), "Tools", 1.0, "Identifies misconfigurations before attackers do."),
    ],
}

ROLE_SYNONYMS: dict[str, str] = {
    "data analyst": "Data Analyst",
    "business analyst": "Data Analyst",
    "bi analyst": "Data Analyst",
    "ml engineer": "ML Engineer",
    "machine learning": "ML Engineer",
    "data scientist": "ML Engineer",
    "ai engineer": "AI Engineer",
    "genai engineer": "AI Engineer",
    "llm engineer": "AI Engineer",
    "backend": "Backend Developer",
    "backend developer": "Backend Developer",
    "backend engineer": "Backend Developer",
    "full stack": "Full Stack Developer",
    "fullstack": "Full Stack Developer",
    "full stack developer": "Full Stack Developer",
    "web developer": "Full Stack Developer",
    "frontend": "Frontend Developer",
    "frontend developer": "Frontend Developer",
    "ui developer": "Frontend Developer",
    "devops": "Cloud / DevOps Engineer",
    "cloud": "Cloud / DevOps Engineer",
    "cloud engineer": "Cloud / DevOps Engineer",
    "sre": "Cloud / DevOps Engineer",
    "sde": "Software Engineer",
    "software engineer": "Software Engineer",
    "software developer": "Software Engineer",
    "cybersecurity": "Cybersecurity Analyst",
    "security analyst": "Cybersecurity Analyst",
    "soc analyst": "Cybersecurity Analyst",
}


class GeneratedSkillSpec(BaseModel):
    skill: str
    category: str = "Core"
    weight: float = Field(default=1.5, ge=0.5, le=3.0)
    reason: str = "Important capability for this target role."


class GeneratedBenchmark(BaseModel):
    normalized_role: str
    skills: list[GeneratedSkillSpec]


def parse_student_skills(raw_skills: str) -> set[str]:
    """Split comma/newline/semicolon/slash-separated skills into normalized lowercase tokens."""
    if not raw_skills:
        return set()
    parts = re.split(r"[,;\n|/]+", raw_skills)
    return {part.strip().lower() for part in parts if part.strip()}


def resolve_catalog_role(target_role: str) -> str | None:
    """Resolve a free-text career goal to a curated benchmark role when possible."""
    cleaned = target_role.strip().lower()
    if not cleaned:
        return "Software Engineer"

    for role_name in ROLE_CATALOG:
        if role_name.lower() == cleaned:
            return role_name

    # Check multi-role input like "Data Analyst / ML Engineer" -> take first match
    segments = [seg.strip() for seg in re.split(r"[/,|]+", cleaned) if seg.strip()]
    for seg in segments:
        if seg in ROLE_SYNONYMS:
            return ROLE_SYNONYMS[seg]
        for key, canonical in ROLE_SYNONYMS.items():
            if key in seg:
                return canonical

    for key, canonical in ROLE_SYNONYMS.items():
        if key in cleaned:
            return canonical
    return None


def _generate_custom_role_benchmark(target_role: str) -> tuple[str, list[BenchmarkSkill]]:
    """Use Gemini to generate benchmark skills for niche roles, with deterministic fallback."""
    if settings.gemini_api_key:
        try:
            from langchain.chat_models import init_chat_model

            model = init_chat_model(
                model=f"google_genai:{settings.gemini_model}",
                api_key=settings.gemini_api_key,
            ).with_structured_output(GeneratedBenchmark)
            prompt = (
                f"Define 7 to 8 core entry-level/internship benchmark skills for the career role "
                f"'{target_role}' for college students in India. Keep skill names concise (1-3 words), "
                f"assign weights between 1.0 and 2.0 (2.0 for critical skills), and give a 1-sentence reason."
            )
            result = model.invoke(prompt)
            if result and result.skills:
                specs = [
                    BenchmarkSkill(
                        label=item.skill,
                        aliases=(item.skill.lower(),),
                        category=item.category,
                        weight=float(item.weight),
                        reason=item.reason,
                    )
                    for item in result.skills
                ]
                return result.normalized_role or target_role, specs
        except Exception:
            pass

    return target_role, ROLE_CATALOG["Software Engineer"]


def _skill_matches(student_tokens: set[str], benchmark: BenchmarkSkill) -> bool:
    for token in student_tokens:
        if token in benchmark.aliases or token == benchmark.label.lower():
            return True
        for alias in benchmark.aliases:
            if len(alias) >= 3 and (alias in token or token in alias):
                return True
    return False


def _priority_for_weight(weight: float) -> str:
    if weight >= 2.0:
        return "High"
    if weight >= 1.5:
        return "Medium"
    return "Low"


def _build_summary(role: str, score: float, missing: list[MissingSkillOut]) -> str:
    if score >= 80:
        return (
            f"Strong readiness ({score}%) for {role}. Focus on building 1–2 portfolio projects, "
            "practicing interview problems, and applying to internships."
        )
    top_missing = ", ".join(item.skill for item in missing[:3])
    if score >= 45:
        return (
            f"Solid intermediate foundation ({score}%) for {role}. Closing high-impact gaps in "
            f"{top_missing or 'core tools'} will significantly boost shortlist chances."
        )
    return (
        f"Early-stage readiness ({score}%) for {role}. Start with structured foundations in "
        f"{top_missing or 'core role skills'} before targeting internships."
    )


def assessment_to_schema(record: SkillGapAssessment) -> SkillGapOut:
    matched = [MatchedSkillOut(**item) for item in json.loads(record.matched_skills_json or "[]")]
    missing = [MissingSkillOut(**item) for item in json.loads(record.missing_skills_json or "[]")]
    return SkillGapOut(
        id=record.id,
        target_role=record.target_role,
        readiness_score=record.readiness_score,
        matched_skills=matched,
        missing_skills=missing,
        summary=record.summary,
        created_at=record.created_at,
    )


def evaluate_and_save_skill_gap(
    db: Session,
    student: Student,
    target_role: str | None = None,
    skills_override: str | None = None,
) -> SkillGapOut:
    """Compute weighted skill-gap score against target role and persist to PostgreSQL."""
    raw_role = (target_role or student.career_goal or "Software Engineer").strip()
    catalog_key = resolve_catalog_role(raw_role)
    if catalog_key:
        normalized_role = catalog_key
        benchmarks = ROLE_CATALOG[catalog_key]
    else:
        normalized_role, benchmarks = _generate_custom_role_benchmark(raw_role)

    raw_skills = skills_override if skills_override is not None else student.skills
    student_tokens = parse_student_skills(raw_skills)

    matched: list[MatchedSkillOut] = []
    missing: list[MissingSkillOut] = []
    total_weight = sum(item.weight for item in benchmarks) or 1.0
    matched_weight = 0.0

    for item in benchmarks:
        if _skill_matches(student_tokens, item):
            matched_weight += item.weight
            matched.append(
                MatchedSkillOut(skill=item.label, category=item.category, weight=item.weight)
            )
        else:
            missing.append(
                MissingSkillOut(
                    skill=item.label,
                    priority=_priority_for_weight(item.weight),
                    weight=item.weight,
                    category=item.category,
                    reason=item.reason,
                )
            )

    missing.sort(key=lambda m: m.weight, reverse=True)
    score = round((matched_weight / total_weight) * 100.0, 1)
    summary = _build_summary(normalized_role, score, missing)

    record = SkillGapAssessment(
        student_id=student.id,
        target_role=normalized_role,
        readiness_score=score,
        matched_skills_json=json.dumps([m.model_dump() for m in matched]),
        missing_skills_json=json.dumps([m.model_dump() for m in missing]),
        current_skills_snapshot=raw_skills,
        summary=summary,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return assessment_to_schema(record)


def get_skill_gap_history(db: Session, student_id: int, limit: int = 10) -> list[SkillGapOut]:
    rows = db.scalars(
        select(SkillGapAssessment)
        .where(SkillGapAssessment.student_id == student_id)
        .order_by(SkillGapAssessment.created_at.desc(), SkillGapAssessment.id.desc())
        .limit(limit)
    ).all()
    return [assessment_to_schema(row) for row in rows]
