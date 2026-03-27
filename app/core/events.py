import json
from typing import Any, List, Dict
from app.core.database import SessionLocal
from app.models.event import AgentEvent


def log_event(
    project_id: str,
    message: str,
    stage: str | None = None,
    level: str = "info",
    payload: dict | None = None,
) -> int:
    db = SessionLocal()
    try:
        event = AgentEvent(
            project_id=project_id,
            message=message,
            stage=stage,
            level=level,
            payload=json.dumps(payload) if payload else None,
        )
        db.add(event)
        db.commit()
        db.refresh(event)
        return int(event.id)
    finally:
        db.close()


def fetch_events(project_id: str, after_id: int | None = None, limit: int = 200) -> List[Dict[str, Any]]:
    db = SessionLocal()
    try:
        query = db.query(AgentEvent).filter(AgentEvent.project_id == project_id)
        if after_id is not None:
            query = query.filter(AgentEvent.id > after_id)
        rows = query.order_by(AgentEvent.id.asc()).limit(limit).all()
        events = []
        for row in rows:
            payload = None
            if row.payload:
                try:
                    payload = json.loads(row.payload)
                except Exception:
                    payload = row.payload
            events.append(
                {
                    "id": row.id,
                    "project_id": row.project_id,
                    "level": row.level,
                    "stage": row.stage,
                    "message": row.message,
                    "payload": payload,
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                }
            )
        return events
    finally:
        db.close()
