from dataclasses import dataclass
import asyncio
from typing import TypedDict
from langgraph.graph import StateGraph, END
try:
    from langgraph.checkpoint.sqlite import SqliteSaver
except Exception:
    SqliteSaver = None
from app.agents import (
    code_scanner,
    repo_intelligence,
    chunking_agent,
    web_research_agent,
    architecture_agent,
    diagrams_agent,
    sde_agent,
    pm_agent,
)
from app.core.database import SessionLocal
from app.core.paths import ensure_storage_dirs
from app.models.project import Project
from app.core.analysis_state import get_config
from app.core.events import log_event
from app.core.tracing import start_trace, end_trace
from app.agents.context import AgentContext


@dataclass
class AgentStep:
    name: str
    module: object
    stage: str
    persona: str | None = None


class GraphState(TypedDict):
    project_id: str
    config: dict
    last_steps: list[str]
    results: dict


def _step(name: str, module: object, stage: str, persona: str | None = None) -> AgentStep:
    return AgentStep(name=name, module=module, stage=stage, persona=persona)


async def build_plan(project_id: str) -> list[list[AgentStep]]:
    """Return the list of agent steps grouped for parallel execution."""
    db = SessionLocal()
    personas = {"SDE", "PM"}
    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if project and project.personas:
            raw = [p.strip().upper() for p in project.personas.split(",") if p.strip()]
            if raw:
                personas = set(raw)
    finally:
        db.close()

    config = get_config(project_id)
    depth = (config.get("depth") or "standard").lower()
    features = config.get("features") or {}

    steps: list[list[AgentStep]] = []
    steps.append([_step("code_scanner", code_scanner, "preprocessing")])
    steps.append([_step("repo_intelligence", repo_intelligence, "preprocessing")])

    if depth in ("standard", "deep") and features.get("semantic_search", True):
        steps.append([_step("chunking_agent", chunking_agent, "indexing")])

    if depth != "quick" and features.get("web_research", True):
        steps.append([_step("web_research_agent", web_research_agent, "web_research")])

    if features.get("diagrams", True):
        steps.append(
            [
                _step("architecture_agent", architecture_agent, "documentation"),
                _step("diagrams_agent", diagrams_agent, "documentation"),
            ]
        )

    if "SDE" in personas:
        steps.append([_step("sde_agent", sde_agent, "documentation", persona="SDE")])
    if "PM" in personas:
        steps.append([_step("pm_agent", pm_agent, "documentation", persona="PM")])

    await asyncio.sleep(0)
    return steps


def _make_group_node(group: list[AgentStep]):
    async def _node(state: GraphState) -> dict:
        project_id = state["project_id"]
        config = state.get("config") or {}

        async def _run(step: AgentStep):
            context = AgentContext(
                project_id=project_id,
                config=config,
                persona=step.persona,
                emit=lambda message, stage=None, level="info", payload=None: log_event(
                    project_id, message, stage=stage, level=level, payload=payload
                ),
            )
            trace_id = start_trace(project_id, step.name)
            try:
                log_event(project_id, f"Starting {step.name}", stage=step.stage)
                result = await asyncio.to_thread(step.module.run, project_id, context)
                end_trace(trace_id, "completed", {"result": result})
                return step.name, result
            except Exception as exc:
                end_trace(trace_id, "failed", {"error": str(exc)})
                raise

        tasks = [_run(step) for step in group]
        pairs = await asyncio.gather(*tasks)
        results = {name: res for name, res in pairs}
        return {"last_steps": [step.name for step in group], "results": results}

    return _node


def build_graph(steps: list[list[AgentStep]]):
    graph = StateGraph(GraphState)
    ordered_nodes = []
    for idx, group in enumerate(steps, start=1):
        node_name = f"group_{idx}"
        graph.add_node(node_name, _make_group_node(group))
        ordered_nodes.append((node_name, group))

    if not ordered_nodes:
        graph.add_node("empty", lambda state: {"last_steps": [], "results": {}})
        graph.set_entry_point("empty")
        graph.add_edge("empty", END)
        if SqliteSaver:
            ensure_storage_dirs()
            checkpointer = SqliteSaver("storage/langgraph_checkpoints.sqlite")
            return graph.compile(checkpointer=checkpointer), []
        return graph.compile(), []

    graph.set_entry_point(ordered_nodes[0][0])
    for idx in range(len(ordered_nodes) - 1):
        graph.add_edge(ordered_nodes[idx][0], ordered_nodes[idx + 1][0])
    graph.add_edge(ordered_nodes[-1][0], END)

    if SqliteSaver:
        ensure_storage_dirs()
        checkpointer = SqliteSaver("storage/langgraph_checkpoints.sqlite")
        return graph.compile(checkpointer=checkpointer), ordered_nodes
    return graph.compile(), ordered_nodes
