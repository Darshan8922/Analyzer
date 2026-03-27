import json
import os
from app.core.artifacts import write_artifact, read_artifact
from app.agents.utils import repo_root
from app.core.analysis_state import get_context


def _format_routes(routes):
    if not routes:
        return "No API routes detected."
    lines = ["| Method | Path | File |", "| --- | --- | --- |"]
    for route in routes:
        lines.append(f"| {route.get('method')} | {route.get('path')} | {route.get('file')} |")
    return "\n".join(lines)


def _format_models(models):
    if not models:
        return "No ORM models detected."
    lines = ["| Model | File |", "| --- | --- |"]
    for model in models:
        lines.append(f"| {model.get('model')} | {model.get('file')} |")
    if any(model.get("columns") for model in models):
        lines.append("")
        lines.append("Columns (best-effort):")
        for model in models:
            cols = model.get("columns") or []
            if cols:
                lines.append(f"- {model.get('model')}: {', '.join(cols)}")
    return "\n".join(lines)


def _er_diagram(models):
    if not models:
        return ""
    lines = ["```mermaid", "erDiagram"]
    for model in models:
        cols = model.get("columns") or []
        if not cols:
            lines.append(f"  {model.get('model')}")
            continue
        lines.append(f"  {model.get('model')} {{")
        for col in cols:
            lines.append(f"    string {col}")
        lines.append("  }")
    lines.append("```")
    return "\n".join(lines)


def run(project_id, context=None):
    root = repo_root(project_id)
    if not os.path.isdir(root):
        return {"error": "Working directory not found"}

    report = {}
    try:
        report = json.loads(read_artifact(project_id, "scan_report.json"))
    except Exception:
        report = {}

    repo_intel = {}
    try:
        repo_intel = json.loads(read_artifact(project_id, "repo_intelligence.json"))
    except Exception:
        repo_intel = {}

    web_research = {}
    try:
        web_research = json.loads(read_artifact(project_id, "web_research.json"))
    except Exception:
        web_research = {}

    languages = report.get("languages", {})
    top_dirs = report.get("top_level_dirs", [])
    important_files = report.get("important_files", [])
    routes = report.get("api_routes", [])
    models = report.get("models", [])
    github_metadata = report.get("github_metadata") or {}
    dependencies = report.get("dependencies") or repo_intel.get("dependencies") or {}
    frameworks = report.get("frameworks") or repo_intel.get("frameworks") or []
    entry_points = report.get("entry_points") or repo_intel.get("entry_points") or []
    verbosity = "medium"
    if context and getattr(context, "config", None):
        verbosity = (context.config.get("verbosity") or "medium").lower()

    has_requirements = any(name.endswith("requirements.txt") for name in important_files)
    has_pyproject = any(name.endswith("pyproject.toml") for name in important_files)
    has_docker = any(os.path.basename(name) == "Dockerfile" for name in important_files)
    has_security = os.path.exists(os.path.join(root, "app", "core", "security.py"))

    metadata_lines = []
    if github_metadata:
        metadata_lines = [
            f"- Repo: {github_metadata.get('owner')}/{github_metadata.get('repo')}",
            f"- Description: {github_metadata.get('description') or 'n/a'}",
            f"- Default branch: {github_metadata.get('default_branch') or 'n/a'}",
            f"- Stars: {github_metadata.get('stars') or 0}",
            f"- Forks: {github_metadata.get('forks') or 0}",
            f"- Last updated: {github_metadata.get('updated_at') or 'n/a'}",
        ]

    er_block = _er_diagram(models)
    web_sources = web_research.get("sources") or []
    web_lines = [f"- {item.get('framework')}: {item.get('url')}" for item in web_sources if item.get("url")]
    user_context = get_context(project_id)
    context_lines = [line for line in (user_context or "").splitlines() if line.strip()]

    error_lines = [
        "- Review try/except blocks for consistent HTTP error responses.",
        "- Add structured logging (JSON) around agent execution for traceability.",
    ]
    perf_lines = [
        "- Large repositories should be processed in streaming batches.",
        "- Cache scan results to avoid reprocessing unchanged code.",
    ]
    security_lines = [
        "- JWT-based auth detected." if has_security else "- No explicit auth module detected.",
        "- Ensure secrets are injected via environment variables.",
    ]
    if verbosity == "low":
        error_lines = error_lines[:1]
        perf_lines = perf_lines[:1]
        security_lines = security_lines[:1]
    elif verbosity == "high":
        error_lines.append("- Consider centralized exception handlers for consistent error payloads.")
        perf_lines.append("- Parallelize independent agents when resource limits allow.")
        security_lines.append("- Add rate limiting and audit logs for sensitive endpoints.")

    doc = "\n".join(
        [
            "# SDE Documentation",
            "",
            "## Architecture Overview",
            f"- Languages detected: {', '.join(sorted(languages.keys())) or 'none'}",
            f"- Top-level modules: {', '.join(top_dirs) or 'none'}",
            f"- Entry points: {', '.join(entry_points) or 'none'}",
            f"- Frameworks: {', '.join(frameworks) or 'none'}",
            "",
            "## Repository Metadata",
            *(metadata_lines or ["- No external repository metadata available."]),
            "",
            "## API Reference",
            _format_routes(routes),
            "",
            "## Database Schema",
            _format_models(models),
            "",
            er_block or "No ER diagram generated.",
            "",
            "## Dependency Overview",
            f"- Python: {', '.join(dependencies.get('python') or []) or 'none'}",
            f"- Node: {', '.join(dependencies.get('node') or []) or 'none'}",
            "",
            "## Setup and Deployment",
            "- Install dependencies:",
            "  - `pip install -r requirements.txt`" if has_requirements else "  - `pip install -r requirements.txt` (not found in repo)",
            "  - `pip install -e .` (if using pyproject.toml)" if has_pyproject else "  - `pip install -e .` (pyproject.toml not found)",
            "- Run the API:",
            "  - `uvicorn app.main:app --reload`",
            "- Containerization:",
            "  - Dockerfile detected" if has_docker else "  - Dockerfile not found",
            "",
            "## Error Handling and Logging",
            *error_lines,
            "",
            "## Performance Considerations",
            *perf_lines,
            "",
            "## Security and Authentication",
            *security_lines,
            "",
            "## Web Research Sources",
            *(web_lines or ["- No web research sources collected."]),
            "",
            "## User-Provided Context",
            *(context_lines or ["- No additional context provided."]),
        ]
    )

    write_artifact(project_id, "sde_documentation.md", doc)
    if context and getattr(context, "emit", None):
        context.emit("SDE documentation generated", stage="documentation")
    return {"status": "ok", "artifact": "sde_documentation.md"}
