import os

UPLOAD_DIR = os.path.join("storage", "uploads")
WORK_DIR = os.path.join("storage", "working")
DOCS_DIRNAME = "docs"


def ensure_storage_dirs() -> None:
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    os.makedirs(WORK_DIR, exist_ok=True)


def project_work_dir(project_id: str) -> str:
    return os.path.join(WORK_DIR, project_id)


def project_docs_dir(project_id: str) -> str:
    return os.path.join(project_work_dir(project_id), DOCS_DIRNAME)
