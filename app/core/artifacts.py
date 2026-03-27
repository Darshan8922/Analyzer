import os
from typing import List, Dict
from app.core.paths import project_docs_dir


def write_artifact(project_id: str, filename: str, content: str) -> str:
    docs_dir = project_docs_dir(project_id)
    os.makedirs(docs_dir, exist_ok=True)
    path = os.path.join(docs_dir, filename)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
    return path


def list_artifacts(project_id: str) -> List[Dict[str, str]]:
    docs_dir = project_docs_dir(project_id)
    if not os.path.isdir(docs_dir):
        return []
    items = []
    for name in sorted(os.listdir(docs_dir)):
        path = os.path.join(docs_dir, name)
        if not os.path.isfile(path):
            continue
        items.append({"name": name})
    return items


def read_artifact(project_id: str, name: str) -> str:
    if "/" in name or "\\" in name:
        raise ValueError("Invalid artifact name")
    docs_dir = project_docs_dir(project_id)
    path = os.path.join(docs_dir, name)
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()
