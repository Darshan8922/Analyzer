import asyncio
from fastapi import APIRouter, UploadFile, File, HTTPException, Form, Request, status, Depends, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse, PlainTextResponse
from sqlalchemy.orm import Session
from app.models.project import Project
from app.models.user import User
from app.core.deps import get_db
from app.core.auth import get_current_user
from app.core.security import decode_token
from app.core.database import SessionLocal
from app.core.paths import ensure_storage_dirs, UPLOAD_DIR, project_work_dir
from app.core.validation import validate_zip
from app.core.repo_fetcher import fetch_github_zip
from app.core.artifacts import list_artifacts, read_artifact
from app.core.analysis_state import upsert_config, append_context, get_context, list_config_templates, save_config_template
from app.core.qa import answer_question
from app.core.vector_store import search_chunks
from app.core.events import fetch_events
from app.core.exporter import export_project
from app.core.mcp_client import list_resources as mcp_list_resources, read_resource as mcp_read_resource
from app.workflows import orchestrator
import json
import uuid, os

router = APIRouter()

MAX_SIZE = 100 * 1024 * 1024  # 100MB
ALLOWED_PERSONAS = {"SDE", "PM"}


def _normalize_personas(raw) -> str:
    if raw is None:
        return "SDE"
    if isinstance(raw, list):
        items = raw
    else:
        items = str(raw).split(",")
    cleaned = [item.strip().upper() for item in items if str(item).strip()]
    if not cleaned:
        return "SDE"
    invalid = [item for item in cleaned if item not in ALLOWED_PERSONAS]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid personas: {', '.join(invalid)}",
        )
    return ",".join(cleaned)


def _project_response(project: Project) -> dict:
    data = {
        "project_id": project.id,
        "owner_email": project.owner_email,
        "personas": project.personas,
        "repo_url": project.repo_url,
        "status": project.status,
        "created_at": project.created_at.isoformat() if project.created_at else None,
        "validation_report": None,
    }
    if project.validation_report:
        try:
            data["validation_report"] = json.loads(project.validation_report)
        except Exception:
            data["validation_report"] = project.validation_report
    return data


def _build_config(config_raw, analysis_depth, verbosity, features, diagram_prefs) -> dict:
    config = {}
    if config_raw:
        if isinstance(config_raw, dict):
            config.update(config_raw)
        else:
            try:
                config.update(json.loads(config_raw))
            except Exception:
                pass
    if analysis_depth:
        config["depth"] = analysis_depth
    if verbosity:
        config["verbosity"] = verbosity
    if features:
        if isinstance(features, dict):
            config["features"] = features
        else:
            try:
                config["features"] = json.loads(features)
            except Exception:
                pass
    if diagram_prefs:
        if isinstance(diagram_prefs, dict):
            config["diagram_prefs"] = diagram_prefs
        else:
            try:
                config["diagram_prefs"] = json.loads(diagram_prefs)
            except Exception:
                pass
    return config


def _authorize_project(user: User, project: Project) -> None:
    if user.role != "admin" and project.owner_email != user.email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


@router.post("/create")
async def create_project(
    request: Request,
    file: UploadFile | None = File(None),
    repo_url: str | None = Form(None),
    personas: str | None = Form(None),
    analysis_depth: str | None = Form(None),
    verbosity: str | None = Form(None),
    features: str | None = Form(None),
    diagram_prefs: str | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Create a project either via ZIP upload (multipart/form-data) or by providing a GitHub URL (JSON or form).

    - JSON body: {"repo_url": "https://github.com/...", "personas": ["SDE","PM"]}
    - Multipart: include `file` (ZIP) and optional `personas` form field (comma-separated)
    """
    ensure_storage_dirs()
    content_type = request.headers.get("content-type", "")
    personas_raw = personas

    config_payload = None
    # JSON flow (application/json)
    if content_type.startswith("application/json"):
        body = await request.json()
        repo_url = body.get("repo_url") or repo_url
        personas_raw = body.get("personas") or personas_raw
        config_payload = body.get("config")
        analysis_depth = body.get("analysis_depth") or analysis_depth
        verbosity = body.get("verbosity") or verbosity
        features = body.get("features") or features
        diagram_prefs = body.get("diagram_prefs") or diagram_prefs
        if not repo_url:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="repo_url is required in JSON body")

    if not file and not repo_url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Either file upload or repo_url required")

    personas_str = _normalize_personas(personas_raw)
    project_id = str(uuid.uuid4())
    file_path = os.path.join(UPLOAD_DIR, f"{project_id}.zip")
    repo_metadata = None

    if repo_url:
        try:
            repo_metadata = fetch_github_zip(repo_url, file_path, MAX_SIZE)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    else:
        content = await file.read()
        if len(content) > MAX_SIZE:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File too large (max 100MB)")
        if not file.filename.lower().endswith(".zip"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only ZIP allowed")
        with open(file_path, "wb") as handle:
            handle.write(content)

    project = Project(
        id=project_id,
        owner_email=user.email,
        personas=personas_str,
        repo_url=repo_url,
        status="validation_pending",
    )
    db.add(project)
    db.commit()

    config = _build_config(config_payload, analysis_depth, verbosity, features, diagram_prefs)
    if config:
        upsert_config(project_id, config)

    # validate the uploaded ZIP safely
    working_dir = project_work_dir(project_id)
    try:
        report = validate_zip(file_path, working_dir)
    except Exception as exc:
        report = {"status": "validation_failed", "message": str(exc)}

    project.validation_report = None
    try:
        project.validation_report = json.dumps(report)
    except Exception:
        project.validation_report = str(report)

    if report.get("status") == "ok":
        project.status = "Analysis Started"
        db.commit()
        try:
            orchestrator.enqueue_job(project_id)
        except Exception:
            pass
        response = {
            "project_id": project_id,
            "status": project.status,
            "personas": personas_str,
            "validation": report,
        }
        if repo_metadata:
            response["repo_metadata"] = repo_metadata
        return response
    else:
        project.status = "validation_failed"
        db.commit()
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except OSError:
            pass
        try:
            if os.path.isdir(working_dir):
                for root, dirs, files in os.walk(working_dir, topdown=False):
                    for name in files:
                        try:
                            os.remove(os.path.join(root, name))
                        except OSError:
                            pass
                    for name in dirs:
                        try:
                            os.rmdir(os.path.join(root, name))
                        except OSError:
                            pass
                os.rmdir(working_dir)
        except OSError:
            pass
        detail = {"message": report.get("message") or "Validation failed", "validation": report, "project_id": project_id}
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


@router.post("/{project_id}/pause")
def pause_project(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    ok = orchestrator.pause_job(project_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return {"project_id": project_id, "status": "paused"}


@router.post("/{project_id}/resume")
def resume_project(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    ok = orchestrator.resume_job(project_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return {"project_id": project_id, "status": "resumed"}


@router.get("/{project_id}/events")
def project_events(
    project_id: str,
    poll: bool = False,
    after_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    if poll:
        events = fetch_events(project_id, after_id=after_id)
        info = orchestrator.get_job_info(project_id)
        return {"status": info, "events": events}
    gen = orchestrator.event_generator(project_id)
    return StreamingResponse(gen, media_type="text/event-stream")


@router.get("/{project_id}")
def get_project(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    return _project_response(project)


@router.get("")
def list_projects(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(Project)
    if user.role != "admin":
        query = query.filter(Project.owner_email == user.email)
    projects = [_project_response(project) for project in query.order_by(Project.created_at.desc()).all()]
    return {"projects": projects}


@router.get("/{project_id}/artifacts")
def list_project_artifacts(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    return {"artifacts": list_artifacts(project_id)}


@router.get("/{project_id}/artifacts/{artifact_name}")
def get_project_artifact(
    project_id: str,
    artifact_name: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    try:
        content = read_artifact(project_id, artifact_name)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except FileNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact not found")
    return PlainTextResponse(content, media_type="text/plain")


@router.post("/{project_id}/context")
def add_context(
    project_id: str,
    note: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    updated = append_context(project_id, note)
    return {"project_id": project_id, "context": updated}


@router.get("/{project_id}/context")
def get_project_context(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    return {"project_id": project_id, "context": get_context(project_id)}


@router.post("/{project_id}/ask")
def ask_question(
    project_id: str,
    question: str = Form(...),
    persona: str | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    return answer_question(project_id, question, persona=persona)


@router.get("/{project_id}/search")
def search_code(
    project_id: str,
    query: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    return {"query": query, "results": search_chunks(project_id, query, top_k=5)}


@router.get("/{project_id}/mcp/resources")
def list_mcp_resources(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    return {"resources": mcp_list_resources()}


@router.post("/{project_id}/mcp/read")
def read_mcp_resource(
    project_id: str,
    uri: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    payload = mcp_read_resource(uri)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="MCP read failed")
    return {"resource": payload}


@router.get("/{project_id}/export")
def export_artifacts(
    project_id: str,
    format: str = "md",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _authorize_project(user, project)
    path = export_project(project_id, format=format)
    return {"project_id": project_id, "format": format, "path": path}


@router.post("/config/templates")
def create_config_template(
    name: str = Form(...),
    config: str = Form(...),
    user: User = Depends(get_current_user),
):
    if not name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Template name required")
    try:
        parsed = json.loads(config)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid config JSON")
    template_id = save_config_template(user.email, name, parsed)
    return {"id": template_id, "name": name}


@router.get("/config/templates")
def list_templates(user: User = Depends(get_current_user)):
    return {"templates": list_config_templates(user.email)}


@router.websocket("/{project_id}/ws")
async def project_events_ws(websocket: WebSocket, project_id: str, token: str | None = None):
    await websocket.accept()
    if not token:
        await websocket.close(code=1008)
        return
    db = SessionLocal()
    try:
        payload = decode_token(token)
        email = payload.get("sub")
        if not email:
            await websocket.close(code=1008)
            return
        user = db.query(User).filter(User.email == email).first()
        project = db.query(Project).filter(Project.id == project_id).first()
        if not user or not project:
            await websocket.close(code=1008)
            return
        if user.role != "admin" and project.owner_email != user.email:
            await websocket.close(code=1008)
            return

        last_id = 0
        while True:
            info = orchestrator.get_job_info(project_id)
            await websocket.send_json({"type": "status", **info})
            events = fetch_events(project_id, after_id=last_id)
            for event in events:
                last_id = max(last_id, event["id"])
                await websocket.send_json({"type": "event", **event})
            if info.get("status") in ("completed", "failed"):
                break
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass
    except Exception:
        try:
            await websocket.close(code=1011)
        except Exception:
            pass
    finally:
        db.close()
