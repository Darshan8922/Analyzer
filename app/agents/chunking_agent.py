import os
from typing import List, Dict
from app.agents.utils import repo_root, iter_repo_files, read_text
from app.core.vector_store import simple_embed, upsert_chunks
from app.core.artifacts import write_artifact
import json


CODE_EXTENSIONS = {".py", ".js", ".ts", ".java", ".go", ".rs", ".cpp", ".c", ".cs"}


def _chunk_by_lines(path: str, text: str, max_lines: int = 200, overlap: int = 30) -> List[Dict[str, object]]:
    chunks = []
    lines = text.splitlines()
    start = 0
    while start < len(lines):
        end = min(len(lines), start + max_lines)
        content = "\n".join(lines[start:end])
        chunks.append(
            {
                "file_path": path,
                "start_line": start + 1,
                "end_line": end,
                "chunk_type": "block",
                "content": content,
            }
        )
        if end == len(lines):
            break
        start = max(end - overlap, start + 1)
    return chunks


def _chunk_python(path: str, text: str) -> List[Dict[str, object]]:
    chunks = []
    lines = text.splitlines()
    current_start = None
    current_type = None
    for idx, raw in enumerate(lines, start=1):
        line = raw.strip()
        if line.startswith("def ") or line.startswith("class "):
            if current_start is not None:
                content = "\n".join(lines[current_start - 1 : idx - 1])
                chunks.append(
                    {
                        "file_path": path,
                        "start_line": current_start,
                        "end_line": idx - 1,
                        "chunk_type": current_type or "block",
                        "content": content,
                    }
                )
            current_start = idx
            current_type = "function" if line.startswith("def ") else "class"
    if current_start is not None:
        content = "\n".join(lines[current_start - 1 :])
        chunks.append(
            {
                "file_path": path,
                "start_line": current_start,
                "end_line": len(lines),
                "chunk_type": current_type or "block",
                "content": content,
            }
        )
    if not chunks:
        chunks = _chunk_by_lines(path, text)
    return chunks


def run(project_id, context=None):
    root = repo_root(project_id)
    if not os.path.isdir(root):
        return {"error": "Working directory not found"}

    chunks: List[Dict[str, object]] = []
    files = [path for path in iter_repo_files(root) if os.path.splitext(path)[1].lower() in CODE_EXTENSIONS]
    total = len(files) or 1
    for idx, path in enumerate(files, start=1):
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        if size > 400_000:
            if context and getattr(context, "emit", None):
                context.emit(
                    f"Skipped large file: {os.path.relpath(path, root)}",
                    stage="indexing",
                    level="warning",
                )
            continue
        text = read_text(path)
        if not text:
            if context and getattr(context, "emit", None):
                context.emit(
                    f"Skipped unreadable file: {os.path.relpath(path, root)}",
                    stage="indexing",
                    level="warning",
                )
            continue
        rel_path = os.path.relpath(path, root)
        if path.endswith(".py"):
            file_chunks = _chunk_python(rel_path, text)
        else:
            file_chunks = _chunk_by_lines(rel_path, text)
        for chunk in file_chunks:
            chunk["embedding"] = simple_embed(chunk["content"])
        chunks.extend(file_chunks)
        if context and getattr(context, "emit", None):
            context.emit(
                f"Chunked {rel_path} ({idx}/{total})",
                stage="indexing",
                payload={"file": rel_path, "progress": int((idx / total) * 100)},
            )

    upsert_chunks(project_id, chunks)
    write_artifact(project_id, "code_chunks.json", json.dumps({"count": len(chunks)}, indent=2))
    return {"chunks": len(chunks)}
