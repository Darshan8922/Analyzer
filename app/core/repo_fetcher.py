import os
import re
from typing import Tuple
import requests

GITHUB_RE = re.compile(r"^https?://(www\.)?github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$")


def parse_github_url(url: str) -> Tuple[str, str]:
    match = GITHUB_RE.match(url.strip())
    if not match:
        raise ValueError("Invalid GitHub URL")
    owner = match.group(2)
    repo = match.group(3)
    return owner, repo


def fetch_github_zip(repo_url: str, dest_zip: str, max_size: int) -> dict:
    owner, repo = parse_github_url(repo_url)
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    api_url = f"https://api.github.com/repos/{owner}/{repo}"
    try:
        resp = requests.get(api_url, headers=headers, timeout=15)
    except requests.RequestException:
        raise ValueError("Failed to reach GitHub")
    if resp.status_code == 404:
        raise ValueError("Repository not found or private")
    if resp.status_code in (401, 403):
        raise ValueError("Repository access denied")
    if not resp.ok:
        raise ValueError("Failed to reach GitHub")

    payload = resp.json()
    if payload.get("size") == 0:
        raise ValueError("Repository is empty")

    zip_url = payload.get("zipball_url")
    default_branch = payload.get("default_branch")
    if not zip_url:
        archive_url = payload.get("archive_url")
        if archive_url and default_branch:
            zip_url = archive_url.replace("{archive_format}{/ref}", f"zipball/{default_branch}")
    if not zip_url and default_branch:
        zip_url = f"https://api.github.com/repos/{owner}/{repo}/zipball/{default_branch}"
    if not zip_url:
        raise ValueError("Could not determine repository ZIP URL")

    try:
        with requests.get(zip_url, headers=headers, stream=True, timeout=30) as download:
            if not download.ok:
                raise ValueError("Failed to download repository ZIP")
            total = int(download.headers.get("Content-Length", "0") or 0)
            if total and total > max_size:
                raise ValueError("Repository ZIP too large (max 100MB)")

            size = 0
            first_chunk = None
            with open(dest_zip, "wb") as handle:
                for chunk in download.iter_content(chunk_size=1024 * 1024):
                    if not chunk:
                        continue
                    if first_chunk is None:
                        first_chunk = chunk
                        if len(first_chunk) < 2 or not first_chunk.startswith(b"PK"):
                            raise ValueError("Repository archive unavailable or not a ZIP file")
                    size += len(chunk)
                    if size > max_size:
                        raise ValueError("Repository ZIP too large (max 100MB)")
                    handle.write(chunk)
    except requests.RequestException:
        if os.path.exists(dest_zip):
            try:
                os.remove(dest_zip)
            except OSError:
                pass
        raise ValueError("Failed to download repository ZIP")
    except Exception:
        if os.path.exists(dest_zip):
            try:
                os.remove(dest_zip)
            except OSError:
                pass
        raise

    return {"owner": owner, "repo": repo, "default_branch": default_branch}


def fetch_github_metadata(repo_url: str) -> dict:
    owner, repo = parse_github_url(repo_url)
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    api_url = f"https://api.github.com/repos/{owner}/{repo}"
    try:
        resp = requests.get(api_url, headers=headers, timeout=10)
        if not resp.ok:
            return {}
        payload = resp.json()
    except requests.RequestException:
        return {}
    return {
        "owner": owner,
        "repo": repo,
        "description": payload.get("description"),
        "default_branch": payload.get("default_branch"),
        "updated_at": payload.get("updated_at"),
        "stars": payload.get("stargazers_count"),
        "forks": payload.get("forks_count"),
        "open_issues": payload.get("open_issues_count"),
        "topics": payload.get("topics") or [],
    }
