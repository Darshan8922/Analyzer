import os
import zipfile
import json
from collections import defaultdict


def safe_extract_zip(zip_path: str, dest_dir: str) -> None:
    """Safely extract a zip file into dest_dir, preventing path traversal."""
    os.makedirs(dest_dir, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as z:
        for member in z.namelist():
            # Normalize and reject absolute or parent-traversal paths
            normalized = os.path.normpath(member)
            if normalized.startswith("..") or os.path.isabs(normalized):
                raise ValueError("Unsafe path in zip file")
            # Prevent extraction of files that would escape dest_dir
            target_path = os.path.join(dest_dir, normalized)
            if not os.path.commonprefix((os.path.abspath(dest_dir) + os.path.sep, os.path.abspath(target_path))) == os.path.abspath(dest_dir) + os.path.sep:
                raise ValueError("Unsafe path in zip file")
        z.extractall(dest_dir)


EXT_LANG_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".cpp": "cpp",
    ".c": "c",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
}


def detect_languages(root: str) -> dict:
    counts = defaultdict(int)
    total_size = 0
    total_files = 0
    for dirpath, _, filenames in os.walk(root):
        for fn in filenames:
            total_files += 1
            path = os.path.join(dirpath, fn)
            try:
                total_size += os.path.getsize(path)
            except OSError:
                continue
            _, ext = os.path.splitext(fn.lower())
            lang = EXT_LANG_MAP.get(ext)
            if lang:
                counts[lang] += 1
    return {"languages": dict(counts), "total_files": total_files, "total_size": total_size}


def validate_repo_dir(root: str) -> dict:
    """Validate an extracted repo directory and return a report."""
    report = detect_languages(root)
    report["warnings"] = []

    if report["total_files"] == 0:
        report["status"] = "validation_failed"
        report["message"] = "Empty repository"
        return report

    if not report["languages"]:
        report["status"] = "validation_failed"
        report["message"] = "No recognized code files found"
        return report

    report["status"] = "ok"
    report["message"] = "Validation passed"
    return report


def validate_zip(zip_path: str, dest_dir: str) -> dict:
    """Extract zip safely and validate its contents. Returns a validation report."""
    try:
        safe_extract_zip(zip_path, dest_dir)
    except (zipfile.BadZipFile, ValueError) as exc:
        return {"status": "validation_failed", "message": str(exc), "languages": {}, "total_files": 0}

    return validate_repo_dir(dest_dir)
