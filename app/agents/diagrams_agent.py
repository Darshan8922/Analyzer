import json
import os
from app.core.artifacts import write_artifact, read_artifact
from app.agents.utils import repo_root


def _safe_id(name: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in name)


def _topology_diagram(top_dirs):
    lines = ["graph LR", "  Repo[Repository]"]
    for name in top_dirs:
        node_id = _safe_id(name)
        lines.append(f"  Repo --> {node_id}[{name}]")
    return "\n".join(lines)


def _sequence_diagram():
    return "\n".join(
        [
            "sequenceDiagram",
            "  participant User",
            "  participant API",
            "  participant Orchestrator",
            "  participant Agents",
            "  User->>API: Create project",
            "  API->>Orchestrator: Enqueue analysis",
            "  Orchestrator->>Agents: Run agents",
            "  Agents-->>API: Artifacts",
            "  API-->>User: Documentation ready",
        ]
    )


def _state_diagram():
    return "\n".join(
        [
            "stateDiagram-v2",
            "  [*] --> queued",
            "  queued --> running",
            "  running --> paused",
            "  paused --> running",
            "  running --> completed",
            "  running --> failed",
        ]
    )


def _flow_diagram():
    return "\n".join(
        [
            "flowchart TD",
            "  Start([Start]) --> Upload[Upload repo/URL]",
            "  Upload --> Validate{Valid?}",
            "  Validate -->|No| Fail[Show error]",
            "  Validate -->|Yes| Analyze[Run agents]",
            "  Analyze --> Docs[Generate docs]",
            "  Docs --> Export[Export artifacts]",
        ]
    )


def _er_diagram(models):
    if not models:
        return "erDiagram\n  EMPTY"
    lines = ["erDiagram"]
    for model in models:
        cols = model.get("columns") or []
        if not cols:
            lines.append(f"  {model.get('model')}")
            continue
        lines.append(f"  {model.get('model')} {{")
        for col in cols:
            lines.append(f"    string {col}")
        lines.append("  }")
    return "\n".join(lines)


def run(project_id, context=None):
    root = repo_root(project_id)
    if not os.path.isdir(root):
        return {"error": "Working directory not found"}

    prefs = {}
    if context and getattr(context, "config", None):
        prefs = context.config.get("diagram_prefs") or {}

    include_er = prefs.get("include_er", True)
    include_flow = prefs.get("include_flow", True)
    include_sequence = prefs.get("include_sequence", True)
    include_state = prefs.get("include_state", True)

    report = {}
    try:
        report = json.loads(read_artifact(project_id, "scan_report.json"))
    except Exception:
        report = {}

    top_dirs = report.get("top_level_dirs") or []
    models = report.get("models") or []

    sections = [
        "# Visual Diagrams",
        "",
        "## Repository Topology",
        "```mermaid",
        _topology_diagram(top_dirs),
        "```",
        "",
    ]
    if include_flow:
        sections.extend(
            [
                "## User Journey Flow",
                "```mermaid",
                _flow_diagram(),
                "```",
                "",
            ]
        )
    if include_sequence:
        sections.extend(
            [
                "## Analysis Sequence",
                "```mermaid",
                _sequence_diagram(),
                "```",
                "",
            ]
        )
    if include_state:
        sections.extend(
            [
                "## Analysis State Machine",
                "```mermaid",
                _state_diagram(),
                "```",
                "",
            ]
        )
    if include_er:
        sections.extend(
            [
                "## Entity Relationship",
                "```mermaid",
                _er_diagram(models),
                "```",
            ]
        )
    doc = "\n".join(sections)
    write_artifact(project_id, "diagrams.md", doc)
    if context and getattr(context, "emit", None):
        context.emit("Generated Mermaid diagrams", stage="documentation")
    return {"status": "ok", "artifact": "diagrams.md"}
