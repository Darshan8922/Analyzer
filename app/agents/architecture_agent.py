import json
import os
import re
from app.core.artifacts import write_artifact, read_artifact
from app.agents.utils import repo_root


def _safe_id(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", name)


def run(project_id, context=None):
    root = repo_root(project_id)
    if not os.path.isdir(root):
        return {"error": "Working directory not found"}

    report = {}
    try:
        report = json.loads(read_artifact(project_id, "scan_report.json"))
    except Exception:
        report = {}

    top_dirs = report.get("top_level_dirs") or []
    mermaid_lines = ["graph TD", "  Repo[Repository]"]
    for name in top_dirs:
        node_id = _safe_id(name)
        mermaid_lines.append(f"  Repo --> {node_id}[{name}]")

    mermaid_block = "\n".join(mermaid_lines)
    doc = "\n".join(
        [
            "# Architecture Overview",
            "",
            "```mermaid",
            mermaid_block,
            "```",
            "",
            "This diagram reflects the top-level directory structure discovered during scanning.",
        ]
    )
    write_artifact(project_id, "architecture.md", doc)
    if context and getattr(context, "emit", None):
        context.emit("Architecture diagram generated", stage="documentation")
    return {"status": "ok", "artifact": "architecture.md"}
