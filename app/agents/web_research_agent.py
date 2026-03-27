import json
import os
import requests
from app.core.mcp_client import search_knowledge
from app.core.artifacts import write_artifact, read_artifact
from app.agents.utils import repo_root


FRAMEWORK_DOCS = {
    "FastAPI": "https://fastapi.tiangolo.com/",
    "Django": "https://docs.djangoproject.com/en/stable/",
    "Flask": "https://flask.palletsprojects.com/en/latest/",
    "SQLAlchemy": "https://docs.sqlalchemy.org/en/20/",
    "Streamlit": "https://docs.streamlit.io/",
    "LangGraph": "https://langchain-ai.github.io/langgraph/",
}
EXTRA_SOURCES = {
    "OWASP API Security Top 10": "https://owasp.org/API-Security/editions/2023/en/0x00-header/",
}


def _fetch_snippet(url: str) -> str:
    try:
        resp = requests.get(url, timeout=10)
        if not resp.ok:
            return ""
        text = resp.text
        return text[:1200]
    except Exception:
        return ""


def run(project_id, context=None):
    root = repo_root(project_id)
    if not os.path.isdir(root):
        return {"error": "Working directory not found"}

    frameworks = []
    try:
        report = json.loads(read_artifact(project_id, "repo_intelligence.json"))
        frameworks = report.get("frameworks") or []
    except Exception:
        frameworks = []

    sources = []
    notes = []
    for framework in frameworks:
        url = FRAMEWORK_DOCS.get(framework)
        if not url:
            continue
        snippet = _fetch_snippet(url)
        sources.append({"framework": framework, "url": url, "snippet": snippet[:400]})
        notes.append(f"- {framework}: {url}")
        if context and getattr(context, "emit", None):
            context.emit(f"Fetched {framework} docs", stage="web_research", payload={"url": url})

    if frameworks:
        for framework in frameworks:
            findings = search_knowledge(f"{framework} best practices")
            for item in findings:
                sources.append({"framework": framework, "url": "mcp://knowledge", "snippet": str(item)[:400]})
                notes.append(f"- {framework}: MCP knowledge base")

    if frameworks:
        for name, url in EXTRA_SOURCES.items():
            snippet = _fetch_snippet(url)
            sources.append({"framework": name, "url": url, "snippet": snippet[:400]})
            notes.append(f"- {name}: {url}")

    report = {"frameworks": frameworks, "sources": sources}
    write_artifact(project_id, "web_research.json", json.dumps(report, indent=2))
    doc = "\n".join(["# Web Research", "", "Sources:", *(notes or ["- No framework docs fetched."])])
    write_artifact(project_id, "web_research.md", doc)
    return {"sources": len(sources)}
