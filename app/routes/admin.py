from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr
from app.core.deps import get_db
from app.core.auth import require_admin
from app.core.security import hash_password
from app.models.user import User
from app.models.project import Project
from app.models.job import Job
from app.models.trace import AgentTrace
from app.models.llm_call import LLMCall
from app.core.events import fetch_events

router = APIRouter()


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    role: str = "user"


class UserUpdate(BaseModel):
    password: str | None = None
    role: str | None = None


class ProjectUpdate(BaseModel):
    status: str | None = None


@router.get("/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    users = db.query(User).order_by(User.id.asc()).all()
    return {"users": [{"id": u.id, "email": u.email, "role": u.role} for u in users]}


@router.post("/users")
def create_user(payload: UserCreate, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User already exists")
    user = User(email=payload.email, password=hash_password(payload.password), role=payload.role)
    db.add(user)
    db.commit()
    return {"id": user.id, "email": user.email, "role": user.role}


@router.put("/users/{user_id}")
def update_user(user_id: int, payload: UserUpdate, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if payload.password:
        user.password = hash_password(payload.password)
    if payload.role:
        user.role = payload.role
    db.commit()
    return {"id": user.id, "email": user.email, "role": user.role}


@router.delete("/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    db.delete(user)
    db.commit()
    return {"status": "deleted"}


@router.get("/projects")
def list_projects(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    projects = db.query(Project).order_by(Project.created_at.desc()).all()
    return {
        "projects": [
            {
                "id": p.id,
                "owner_email": p.owner_email,
                "status": p.status,
                "personas": p.personas,
                "repo_url": p.repo_url,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in projects
        ]
    }


@router.put("/projects/{project_id}")
def update_project(project_id: str, payload: ProjectUpdate, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if payload.status:
        project.status = payload.status
    db.commit()
    return {"id": project.id, "status": project.status}


@router.delete("/projects/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    db.delete(project)
    db.commit()
    return {"status": "deleted"}


@router.get("/metrics")
def admin_metrics(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    total_users = db.query(User).count()
    total_projects = db.query(Project).count()
    running = db.query(Job).filter(Job.status == "running").count()
    completed = db.query(Job).filter(Job.status == "completed").count()
    failed = db.query(Job).filter(Job.status == "failed").count()
    total_tokens = 0
    total_cost = 0.0
    for call in db.query(LLMCall).all():
        total_tokens += call.total_tokens or 0
        if call.cost:
            total_cost += call.cost
    return {
        "total_users": total_users,
        "total_projects": total_projects,
        "running_jobs": running,
        "completed_jobs": completed,
        "failed_jobs": failed,
        "total_tokens": total_tokens,
        "total_cost": round(total_cost, 6),
    }


@router.get("/projects/{project_id}/events")
def admin_project_events(project_id: str, _: User = Depends(require_admin)):
    return {"events": fetch_events(project_id)}


@router.get("/projects/{project_id}/traces")
def admin_project_traces(project_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    traces = db.query(AgentTrace).filter(AgentTrace.project_id == project_id).order_by(AgentTrace.id.desc()).all()
    return {
        "traces": [
            {
                "id": t.id,
                "agent": t.agent_name,
                "status": t.status,
                "started_at": t.started_at.isoformat() if t.started_at else None,
                "ended_at": t.ended_at.isoformat() if t.ended_at else None,
                "details": t.details,
            }
            for t in traces
        ]
    }


@router.get("/projects/{project_id}/llm")
def admin_project_llm_calls(project_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    calls = db.query(LLMCall).filter(LLMCall.project_id == project_id).order_by(LLMCall.id.desc()).all()
    return {
        "calls": [
            {
                "id": c.id,
                "model": c.model,
                "tokens": c.total_tokens,
                "latency_ms": c.latency_ms,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in calls
        ]
    }


@router.get("/projects/{project_id}/llm/summary")
def admin_project_llm_summary(project_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    calls = db.query(LLMCall).filter(LLMCall.project_id == project_id).all()
    total_tokens = 0
    total_cost = 0.0
    per_agent = {}
    for call in calls:
        total_tokens += call.total_tokens or 0
        if call.cost:
            total_cost += call.cost
        key = call.agent_name or "unknown"
        bucket = per_agent.setdefault(key, {"tokens": 0, "cost": 0.0, "count": 0})
        bucket["tokens"] += call.total_tokens or 0
        if call.cost:
            bucket["cost"] += call.cost
        bucket["count"] += 1
    return {"total_tokens": total_tokens, "total_cost": round(total_cost, 6), "by_agent": per_agent}
