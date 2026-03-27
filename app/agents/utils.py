import os
import re
from typing import Dict, List
from app.core.paths import project_work_dir, project_docs_dir
from app.core.validation import detect_languages

IGNORE_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "dist",
    "build",
    "docs",
}

API_ROUTE_RE = re.compile(r"@(?:router|app)\.(get|post|put|delete|patch)\(['\"]([^'\"]+)['\"]")

ENTRYPOINT_CANDIDATES = [
    "main.py",
    "app/main.py",
    "manage.py",
    "wsgi.py",
    "asgi.py",
    "index.js",
    "server.js",
    "app.js",
    "src/index.js",
    "src/main.ts",
    "src/index.ts",
]

CONFIG_FILES = {
    "pyproject.toml",
    "requirements.txt",
    "Pipfile",
    "package.json",
    "docker-compose.yml",
    "docker-compose.yaml",
    "Dockerfile",
    ".env",
    ".env.example",
    "Makefile",
}

DEPENDENCY_FILES = {
    "requirements.txt",
    "pyproject.toml",
    "Pipfile",
    "package.json",
}


def iter_repo_files(root: str) -> List[str]:
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for name in filenames:
            files.append(os.path.join(dirpath, name))
    return files


def read_text(path: str, max_bytes: int = 200_000) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as handle:
            return handle.read(max_bytes)
    except OSError:
        return ""


def detect_entry_points(root: str) -> List[str]:
    entries = []
    for candidate in ENTRYPOINT_CANDIDATES:
        path = os.path.join(root, candidate)
        if os.path.exists(path):
            entries.append(candidate)
    return entries


def detect_config_files(root: str) -> List[str]:
    found = []
    for path in iter_repo_files(root):
        name = os.path.basename(path)
        if name in CONFIG_FILES:
            found.append(os.path.relpath(path, root))
    return sorted(set(found))


def detect_dependencies(root: str) -> Dict[str, List[str]]:
    deps: Dict[str, List[str]] = {"python": [], "node": []}
    for path in iter_repo_files(root):
        name = os.path.basename(path)
        if name == "requirements.txt":
            text = read_text(path)
            items = []
            for line in text.splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                items.append(line.split(";")[0].strip())
            deps["python"].extend(items)
        elif name == "pyproject.toml":
            text = read_text(path)
            in_section = None
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("[") and line.endswith("]"):
                    in_section = line
                    continue
                if in_section in ("[project]", "[tool.poetry.dependencies]") and "=" in line:
                    name = line.split("=", 1)[0].strip().strip('"')
                    if name and name.lower() != "python":
                        deps["python"].append(name)
        elif name == "Pipfile":
            text = read_text(path)
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("[") or not line or line.startswith("#"):
                    continue
                if "=" in line:
                    deps["python"].append(line.split("=", 1)[0].strip().strip('"'))
        elif name == "package.json":
            text = read_text(path)
            try:
                import json as _json

                data = _json.loads(text)
                for key in ("dependencies", "devDependencies"):
                    items = data.get(key, {}) or {}
                    deps["node"].extend(sorted(items.keys()))
            except Exception:
                pass
    deps["python"] = sorted(set(deps["python"]))
    deps["node"] = sorted(set(deps["node"]))
    return deps


def detect_frameworks(root: str, dependencies: Dict[str, List[str]] | None = None) -> List[str]:
    deps = dependencies or {}
    dep_list = set((deps.get("python") or []) + (deps.get("node") or []))
    frameworks = set()
    for item in dep_list:
        name = item.lower()
        if "fastapi" in name:
            frameworks.add("FastAPI")
        if "django" in name:
            frameworks.add("Django")
        if "flask" in name:
            frameworks.add("Flask")
        if "sqlalchemy" in name:
            frameworks.add("SQLAlchemy")
        if "streamlit" in name:
            frameworks.add("Streamlit")
        if "langgraph" in name:
            frameworks.add("LangGraph")
        if "react" in name:
            frameworks.add("React")
    # Fallback to code scanning
    for path in iter_repo_files(root):
        if not path.endswith(".py"):
            continue
        text = read_text(path, max_bytes=50_000)
        if "fastapi" in text:
            frameworks.add("FastAPI")
        if "flask" in text:
            frameworks.add("Flask")
        if "django" in text:
            frameworks.add("Django")
        if "sqlalchemy" in text:
            frameworks.add("SQLAlchemy")
    return sorted(frameworks)


def scan_api_routes(root: str) -> List[Dict[str, str]]:
    routes = []
    for path in iter_repo_files(root):
        if not path.endswith(".py"):
            continue
        text = read_text(path)
        for match in API_ROUTE_RE.finditer(text):
            routes.append({"method": match.group(1).upper(), "path": match.group(2), "file": path})
    return routes


def scan_models(root: str) -> List[Dict[str, str]]:
    models = []
    models_dir = os.path.join(root, "app", "models")
    if not os.path.isdir(models_dir):
        return models
    for path in iter_repo_files(models_dir):
        if not path.endswith(".py"):
            continue
        text = read_text(path)
        current = None
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if line.startswith("class ") and "(" in line:
                name = line.split("class ", 1)[1].split("(", 1)[0].strip()
                current = {"model": name, "file": path, "columns": []}
                models.append(current)
                continue
            if current and raw_line.startswith("    ") and "Column(" in line:
                col_name = line.split("=", 1)[0].strip()
                if col_name and col_name not in current["columns"]:
                    current["columns"].append(col_name)
            if current and raw_line and not raw_line.startswith(" "):
                current = None
    return models


def detect_repo_languages(root: str) -> dict:
    return detect_languages(root)


def repo_root(project_id: str) -> str:
    root = project_work_dir(project_id)
    try:
        entries = [name for name in os.listdir(root) if not name.startswith(".")]
        if len(entries) == 1:
            candidate = os.path.join(root, entries[0])
            if os.path.isdir(candidate):
                return candidate
    except OSError:
        return root
    return root


def docs_root(project_id: str) -> str:
    return project_docs_dir(project_id)
