import json
import uuid
import copy
from typing import Any, Dict
from app.core.database import SessionLocal
from app.models.config import AnalysisConfig, ConfigTemplate
from app.models.context import ProjectContext
from app.models.checkpoint import JobCheckpoint


DEFAULT_CONFIG = {
    "depth": "standard",
    "verbosity": "medium",
    "features": {"web_research": True, "semantic_search": True, "diagrams": True},
    "diagram_prefs": {"include_er": True, "include_flow": True, "include_sequence": True, "include_state": True},
}


def _parse_json(text: str | None) -> dict:
    if not text:
        return {}
    try:
        return json.loads(text)
    except Exception:
        return {}


def get_config(project_id: str) -> Dict[str, Any]:
    db = SessionLocal()
    try:
        cfg = db.query(AnalysisConfig).filter(AnalysisConfig.project_id == project_id).first()
        if not cfg:
            return copy.deepcopy(DEFAULT_CONFIG)
        data = {
            "depth": cfg.depth or DEFAULT_CONFIG["depth"],
            "verbosity": cfg.verbosity or DEFAULT_CONFIG["verbosity"],
            "features": _parse_json(cfg.features_json) or DEFAULT_CONFIG["features"],
            "diagram_prefs": _parse_json(cfg.diagram_prefs_json) or DEFAULT_CONFIG["diagram_prefs"],
        }
        return data
    finally:
        db.close()


def upsert_config(project_id: str, config: Dict[str, Any]) -> Dict[str, Any]:
    db = SessionLocal()
    try:
        cfg = db.query(AnalysisConfig).filter(AnalysisConfig.project_id == project_id).first()
        if not cfg:
            cfg = AnalysisConfig(project_id=project_id)
            db.add(cfg)
        cfg.depth = config.get("depth") or DEFAULT_CONFIG["depth"]
        cfg.verbosity = config.get("verbosity") or DEFAULT_CONFIG["verbosity"]
        cfg.features_json = json.dumps(config.get("features") or DEFAULT_CONFIG["features"])
        cfg.diagram_prefs_json = json.dumps(config.get("diagram_prefs") or DEFAULT_CONFIG["diagram_prefs"])
        db.commit()
    finally:
        db.close()
    return get_config(project_id)


def save_config_template(owner_email: str, name: str, config: Dict[str, Any]) -> str:
    db = SessionLocal()
    try:
        template = ConfigTemplate(id=str(uuid.uuid4()), owner_email=owner_email, name=name, config_json=json.dumps(config))
        db.add(template)
        db.commit()
        return template.id
    finally:
        db.close()


def list_config_templates(owner_email: str) -> list[dict]:
    db = SessionLocal()
    try:
        rows = (
            db.query(ConfigTemplate)
            .filter(ConfigTemplate.owner_email == owner_email)
            .order_by(ConfigTemplate.created_at.desc())
            .all()
        )
        items = []
        for row in rows:
            items.append(
                {
                    "id": row.id,
                    "name": row.name,
                    "config": _parse_json(row.config_json),
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                }
            )
        return items
    finally:
        db.close()


def get_context(project_id: str) -> str:
    db = SessionLocal()
    try:
        ctx = db.query(ProjectContext).filter(ProjectContext.project_id == project_id).first()
        return ctx.notes if ctx and ctx.notes else ""
    finally:
        db.close()


def append_context(project_id: str, note: str) -> str:
    db = SessionLocal()
    try:
        ctx = db.query(ProjectContext).filter(ProjectContext.project_id == project_id).first()
        if not ctx:
            ctx = ProjectContext(project_id=project_id, notes=note)
            db.add(ctx)
        else:
            existing = ctx.notes or ""
            ctx.notes = (existing + "\n" + note).strip() if existing else note
        db.commit()
        return ctx.notes or ""
    finally:
        db.close()


def get_checkpoint(project_id: str) -> dict:
    db = SessionLocal()
    try:
        row = db.query(JobCheckpoint).filter(JobCheckpoint.project_id == project_id).first()
        if not row:
            return {"last_index": 0, "last_agent": None}
        state = _parse_json(row.state_json)
        return {"last_index": row.last_index or 0, "last_agent": row.last_agent, "state": state}
    finally:
        db.close()


def update_checkpoint(project_id: str, index: int, agent_name: str | None = None, state: dict | None = None) -> None:
    db = SessionLocal()
    try:
        row = db.query(JobCheckpoint).filter(JobCheckpoint.project_id == project_id).first()
        if not row:
            row = JobCheckpoint(project_id=project_id)
            db.add(row)
        row.last_index = index
        row.last_agent = agent_name
        if state is not None:
            row.state_json = json.dumps(state)
        db.commit()
    finally:
        db.close()
