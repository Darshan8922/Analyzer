import asyncio
import json
from typing import Dict, Any
from app.core.database import SessionLocal
from app.models.job import Job
from app.models.project import Project
from app.core.events import log_event
from app.core.analysis_state import get_config, get_checkpoint, update_checkpoint
from app.workflows import langgraph_flow

queue: asyncio.Queue = asyncio.Queue()
jobs: Dict[str, Dict[str, Any]] = {}
_worker_task: asyncio.Task | None = None


async def _worker_loop() -> None:
    from app.workflows import langfuse_client

    while True:
        project_id = await queue.get()
        jobs.setdefault(project_id, {"status": "running", "progress": 0, "paused": False})
        jobs[project_id]["status"] = "running"
        db = SessionLocal()
        job = None
        project = None
        try:
            job = db.query(Job).filter(Job.id == project_id).first()
            if not job:
                job = Job(id=project_id, project_id=project_id, status="running", progress=0, paused=False)
                db.add(job)
            else:
                job.status = "running"
                job.paused = False
                job.progress = 0
            db.commit()

            project = db.query(Project).filter(Project.id == project_id).first()
            if project:
                project.status = "running"
                db.commit()

            config = get_config(project_id)
            log_event(project_id, "Analysis started", stage="orchestration", payload={"config": config})

            checkpoint = get_checkpoint(project_id)
            last_index = checkpoint.get("last_index", 0) or 0
            full_plan = await langgraph_flow.build_plan(project_id)
            ordered_steps = []
            for group in full_plan:
                ordered_steps.extend(group)
            step_index_map = {step.name: idx + 1 for idx, step in enumerate(ordered_steps)}
            stage_map = {step.name: step.stage for step in ordered_steps}
            total = len(ordered_steps) or 1

            if last_index:
                progress = int((last_index / total) * 100)
                jobs[project_id]["progress"] = progress
                job.progress = progress
                db.commit()

            if last_index:
                filtered_plan = []
                idx = 0
                for group in full_plan:
                    remaining = []
                    for step in group:
                        idx += 1
                        if idx <= last_index:
                            continue
                        remaining.append(step)
                    if remaining:
                        filtered_plan.append(remaining)
                plan = filtered_plan
            else:
                plan = full_plan

            if not plan:
                job.status = "completed"
                job.progress = 100
                db.commit()
                jobs[project_id]["status"] = "completed"
                if project:
                    project.status = "completed"
                    db.commit()
                log_event(project_id, "Analysis completed", stage="orchestration")
                continue

            graph, ordered_nodes = langgraph_flow.build_graph(plan)

            initial_state = {"project_id": project_id, "config": config, "last_steps": [], "results": {}}
            stream_config = {"configurable": {"thread_id": project_id}}

            async def _iterate_events():
                if hasattr(graph, "astream"):
                    async for item in graph.astream(initial_state, config=stream_config):
                        yield item
                else:
                    items = await asyncio.to_thread(lambda: list(graph.stream(initial_state, config=stream_config)))
                    for item in items:
                        yield item

            async for event in _iterate_events():
                if jobs[project_id].get("paused"):
                    job.status = "paused"
                    db.commit()
                    log_event(project_id, "Analysis paused", stage="orchestration")
                    while jobs[project_id].get("paused"):
                        await asyncio.sleep(0.5)
                    job.status = "running"
                    db.commit()
                    log_event(project_id, "Analysis resumed", stage="orchestration")

                for node_name, output in event.items():
                    last_steps = output.get("last_steps") or []
                    results = output.get("results") or {}
                    for step_name in last_steps:
                        idx = step_index_map.get(step_name, last_index)
                        if idx <= last_index:
                            continue
                        last_index = idx
                        update_checkpoint(project_id, idx, step_name)
                        progress = int((idx / total) * 100)
                        jobs[project_id]["progress"] = progress
                        jobs[project_id]["current_agent"] = step_name
                        jobs[project_id]["current_stage"] = stage_map.get(step_name)
                        job.progress = progress
                        db.commit()
                        log_event(
                            project_id,
                            f"Completed {step_name}",
                            stage="orchestration",
                            payload={"progress": progress},
                        )
                    if results:
                        langfuse_client.log_event(project_id, node_name, {"result": results})

            job.status = "completed"
            job.progress = 100
            db.commit()
            jobs[project_id]["status"] = "completed"
            if project:
                project.status = "completed"
                db.commit()
            log_event(project_id, "Analysis completed", stage="orchestration")
        except Exception as exc:
            if job:
                job.status = "failed"
                db.commit()
            jobs[project_id]["status"] = "failed"
            if project:
                project.status = "failed"
                db.commit()
            log_event(project_id, "Analysis failed", stage="orchestration", level="error", payload={"error": str(exc)})
            langfuse_client.log_event(project_id, "analysis.failed", {"error": str(exc)})
        finally:
            db.close()
            queue.task_done()


def start_worker(loop: asyncio.AbstractEventLoop | None = None) -> None:
    global _worker_task
    try:
        running_loop = asyncio.get_running_loop()
    except RuntimeError:
        running_loop = None
    task_loop = None
    if _worker_task is not None and hasattr(_worker_task, "get_loop"):
        try:
            task_loop = _worker_task.get_loop()
        except Exception:
            task_loop = None
    if _worker_task is None or _worker_task.done() or (running_loop and task_loop and task_loop is not running_loop):
        _worker_task = asyncio.create_task(_worker_loop())


def reset_state() -> None:
    global queue, jobs, _worker_task
    if _worker_task is not None:
        try:
            _worker_task.cancel()
        except Exception:
            pass
    _worker_task = None
    jobs = {}
    queue = asyncio.Queue()


def enqueue_job(project_id: str) -> str:
    jobs.setdefault(project_id, {"status": "queued", "progress": 0, "paused": False})
    asyncio.create_task(queue.put(project_id))
    log_event(project_id, "Job queued", stage="orchestration")
    return project_id


def pause_job(project_id: str) -> bool:
    info = jobs.get(project_id)
    if not info:
        return False
    info["paused"] = True
    info["status"] = "paused"
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.id == project_id).first()
        if job:
            job.paused = True
            job.status = "paused"
            db.commit()
        project = db.query(Project).filter(Project.id == project_id).first()
        if project:
            project.status = "paused"
            db.commit()
    finally:
        db.close()
    log_event(project_id, "Pause requested", stage="orchestration")
    return True


def resume_job(project_id: str) -> bool:
    info = jobs.get(project_id)
    if not info:
        # rehydrate if process restarted
        info = {"status": "running", "progress": 0, "paused": False}
        jobs[project_id] = info
        asyncio.create_task(queue.put(project_id))
    info["paused"] = False
    info["status"] = "running"
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.id == project_id).first()
        if job:
            job.paused = False
            job.status = "running"
            db.commit()
        project = db.query(Project).filter(Project.id == project_id).first()
        if project:
            project.status = "running"
            db.commit()
    finally:
        db.close()
    log_event(project_id, "Resume requested", stage="orchestration")
    return True


def get_job_info(project_id: str) -> Dict[str, Any]:
    info = jobs.get(project_id)
    if info:
        return {
            "project_id": project_id,
            "status": info.get("status"),
            "progress": info.get("progress", 0),
            "current_agent": info.get("current_agent"),
            "current_stage": info.get("current_stage"),
        }
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.id == project_id).first()
        if job:
            return {"project_id": project_id, "status": job.status, "progress": job.progress}
    finally:
        db.close()
    return {"project_id": project_id, "status": "unknown", "progress": 0}


async def event_generator(project_id: str):
    last_id = 0
    while True:
        info = get_job_info(project_id)
        payload = {"type": "status", **info}
        yield f"data: {json.dumps(payload)}\n\n"
        from app.core.events import fetch_events

        events = fetch_events(project_id, after_id=last_id)
        for event in events:
            last_id = max(last_id, event["id"])
            yield f"data: {json.dumps({'type': 'event', **event})}\n\n"
        if info.get("status") in ("completed", "failed"):
            break
        await asyncio.sleep(1)
