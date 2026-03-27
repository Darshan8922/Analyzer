from fastapi import FastAPI
from app.routes import auth, project, admin
from app.core.db_init import init_db

init_db()

app = FastAPI(title="Multi-Agent Code Documentation System")

from app.workflows import orchestrator


@app.on_event("startup")
async def start_orchestrator():
    try:
        orchestrator.start_worker()
    except Exception:
        pass

@app.get("/", tags=["health"])
def healthcheck():
    return {"status": "ok"}

app.include_router(auth.router, prefix="/auth")
app.include_router(project.router, prefix="/projects")
app.include_router(admin.router, prefix="/admin")

