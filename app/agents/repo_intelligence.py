import json
import os
from app.agents.utils import (
    repo_root,
    detect_entry_points,
    detect_config_files,
    detect_dependencies,
    detect_frameworks,
    iter_repo_files,
)
from app.core.artifacts import write_artifact


def run(project_id, context=None):
    root = repo_root(project_id)
    if not os.path.isdir(root):
        return {"error": "Working directory not found"}

    dependencies = detect_dependencies(root)
    frameworks = detect_frameworks(root, dependencies)
    entry_points = detect_entry_points(root)
    configs = detect_config_files(root)

    total_files = len(iter_repo_files(root))
    report = {
        "project_id": project_id,
        "frameworks": frameworks,
        "entry_points": entry_points,
        "config_files": configs,
        "dependencies": dependencies,
        "total_files": total_files,
    }

    write_artifact(project_id, "repo_intelligence.json", json.dumps(report, indent=2))
    if context and getattr(context, "emit", None):
        context.emit("Repository intelligence collected", stage="preprocessing", payload=report)
    return report
