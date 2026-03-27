import json
import os
from app.core.artifacts import write_artifact, read_artifact
from app.agents.utils import repo_root
from app.core.analysis_state import get_context


def _summarize_routes(routes):
    if not routes:
        return ["- No API routes detected."]
    return [f"- {route.get('method')} {route.get('path')}" for route in routes]


def run(project_id, context=None):
    root = repo_root(project_id)
    if not os.path.isdir(root):
        return {"error": "Working directory not found"}

    report = {}
    try:
        report = json.loads(read_artifact(project_id, "scan_report.json"))
    except Exception:
        report = {}

    routes = report.get("api_routes", [])
    github_metadata = report.get("github_metadata") or {}
    frameworks = report.get("frameworks") or []
    verbosity = "medium"
    if context and getattr(context, "config", None):
        verbosity = (context.config.get("verbosity") or "medium").lower()
    integrations = []
    if os.path.exists(os.path.join(root, "app", "workflows", "langfuse_client.py")):
        integrations.append("Langfuse")
    if any("repo_url" in (route.get("path") or "") for route in routes):
        integrations.append("GitHub")

    metadata_lines = []
    if github_metadata:
        metadata_lines = [
            f"- Repository: {github_metadata.get('owner')}/{github_metadata.get('repo')}",
            f"- Description: {github_metadata.get('description') or 'n/a'}",
            f"- Stars: {github_metadata.get('stars') or 0}",
            f"- Last updated: {github_metadata.get('updated_at') or 'n/a'}",
        ]

    limitations = [
        "- Documentation content is template-based without LLM enrichment.",
        "- Large repositories are processed sequentially in the worker queue.",
    ]
    roadmap = [
        "- Add semantic search and richer analytics once code indexing is available.",
        "- Expand persona-specific templates with product metadata.",
    ]
    if verbosity == "low":
        limitations = limitations[:1]
        roadmap = roadmap[:1]
    elif verbosity == "high":
        limitations.append("- Admin analytics are basic and can be expanded with cohort tracking.")
        roadmap.append("- Introduce persona-specific dashboards and export bundles.")

    user_context = get_context(project_id)
    context_lines = [line for line in (user_context or "").splitlines() if line.strip()]

    doc = "\n".join(
        [
            "# PM Documentation",
            "",
            "## Feature Inventory",
            "- Authentication (signup/login)",
            "- Project creation and analysis",
            "- Real-time progress updates",
            "- Pause/resume analysis",
            "- Persona-based documentation outputs",
            "",
            "## User Journeys",
            "1. Sign up or log in.",
            "2. Create a project via ZIP upload or GitHub URL.",
            "3. Track progress and review generated artifacts.",
            "",
            "## Feature Dependencies",
            "- Project creation depends on file validation and storage.",
            "- Progress visibility depends on background agent execution.",
            f"- Framework signals: {', '.join(frameworks) or 'none'}",
            "",
            "## Integration Points",
            f"- External services: {', '.join(integrations) or 'None detected'}",
            "",
            "## External Repository Signals",
            *(metadata_lines or ["- No external repository metadata available."]),
            "",
            "## Business Rules",
            "- Only authenticated users can create and access projects.",
            "- Users can access their own projects; admins can access all.",
            "",
            "## Data and Analytics",
            "- Captures project status, progress, and validation reports.",
            "- Stores analysis events and artifacts for traceability.",
            "",
            "## Limitations",
            *limitations,
            "",
            "## Roadmap Implications",
            *roadmap,
            "",
            "## User-Provided Context",
            *(context_lines or ["- No additional context provided."]),
            "",
            "## API Surface (for reference)",
            *(_summarize_routes(routes)),
        ]
    )

    write_artifact(project_id, "pm_documentation.md", doc)
    if context and getattr(context, "emit", None):
        context.emit("PM documentation generated", stage="documentation")
    return {"status": "ok", "artifact": "pm_documentation.md"}
