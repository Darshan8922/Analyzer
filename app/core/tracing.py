import json
from typing import Any, Dict
from datetime import datetime
from app.core.database import SessionLocal
from app.models.trace import AgentTrace


def start_trace(project_id: str, agent_name: str) -> int:
    db = SessionLocal()
    try:
        trace = AgentTrace(project_id=project_id, agent_name=agent_name, status="running")
        db.add(trace)
        db.commit()
        db.refresh(trace)
        return int(trace.id)
    finally:
        db.close()


def end_trace(trace_id: int, status: str, details: Dict[str, Any] | None = None) -> None:
    db = SessionLocal()
    try:
        trace = db.query(AgentTrace).filter(AgentTrace.id == trace_id).first()
        if not trace:
            return
        trace.status = status
        trace.ended_at = datetime.utcnow()
        if details:
            trace.details = json.dumps(details)
        db.commit()
    finally:
        db.close()
