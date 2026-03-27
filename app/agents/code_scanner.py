import json
import os
from app.core.artifacts import write_artifact
from app.core.database import SessionLocal
from app.core.repo_fetcher import fetch_github_metadata
from app.models.project import Project
from app.agents.utils import (
    repo_root,
    iter_repo_files,
    detect_repo_languages,
    scan_api_routes,
    scan_models,
    detect_entry_points,
    detect_config_files,
    detect_dependencies,
    detect_frameworks,
)
from app.core.mcp_client import list_resources

IMPORTANT_FILES = {
    "README.md",
    "README.txt",
    "requirements.txt",
    "pyproject.toml",
    "package.json",
    "Dockerfile",
    "docker-compose.yml",
    ".env.example",
}


def run(project_id, context=None):
    root = repo_root(project_id)
    if not os.path.isdir(root):
        return {"error": "Working directory not found"}

    files = iter_repo_files(root)
    rel_files = [os.path.relpath(path, root) for path in files]
    total = len(rel_files) or 1
    if context and getattr(context, "emit", None):
        context.emit("Scanning repository files", stage="preprocessing", payload={"total_files": total})
        for idx, rel_path in enumerate(rel_files, start=1):
            if idx == 1 or idx == total or idx % 25 == 0:
                context.emit(
                    f"Processing file {idx}/{total}: {rel_path}",
                    stage="preprocessing",
                    payload={"file": rel_path, "progress": int((idx / total) * 100)},
                )
    important = [path for path in rel_files if os.path.basename(path) in IMPORTANT_FILES]
    top_dirs = []
    try:
        for name in os.listdir(root):
            if os.path.isdir(os.path.join(root, name)):
                top_dirs.append(name)
    except OSError:
        top_dirs = []

    languages = detect_repo_languages(root)
    api_routes = scan_api_routes(root)
    models = scan_models(root)
    entry_points = detect_entry_points(root)
    config_files = detect_config_files(root)
    dependencies = detect_dependencies(root)
    frameworks = detect_frameworks(root, dependencies)

    github_metadata = {}
    db = SessionLocal()
    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if project and project.repo_url:
            github_metadata = fetch_github_metadata(project.repo_url)
    finally:
        db.close()

    mcp_resources = list_resources()

    report = {
        "project_id": project_id,
        "total_files": languages.get("total_files", 0),
        "total_size": languages.get("total_size", 0),
        "languages": languages.get("languages", {}),
        "top_level_dirs": sorted(top_dirs),
        "important_files": sorted(important),
        "api_routes": api_routes,
        "models": models,
        "entry_points": entry_points,
        "config_files": config_files,
        "dependencies": dependencies,
        "frameworks": frameworks,
        "mcp_resources": mcp_resources,
        "github_metadata": github_metadata,
    }

    write_artifact(project_id, "scan_report.json", json.dumps(report, indent=2))
    if context and getattr(context, "emit", None):
        context.emit("Repository scan completed", stage="preprocessing", payload={"summary": report})
    return report
