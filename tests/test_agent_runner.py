import io
import zipfile
import time


def make_zip_bytes(file_map: dict):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for name, content in file_map.items():
            z.writestr(name, content)
    b.seek(0)
    return b.read()


def test_agent_runner_and_langfuse(client, monkeypatch, auth_headers):
    calls = []

    def fake_log(project_id, step, details=None):
        calls.append((project_id, step, details))

    import app.workflows.langfuse_client as lf
    monkeypatch.setattr(lf, "log_event", fake_log)

    z = make_zip_bytes({"main.py": "print('hi')"})
    files = {"file": ("proj.zip", z, "application/zip")}
    resp = client.post("/projects/create", files=files, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    project_id = data["project_id"]

    # poll events for up to ~10 seconds to observe completion
    completed = False
    with client.stream("GET", f"/projects/{project_id}/events", headers=auth_headers) as stream:
        start = time.time()
        for chunk in stream.iter_lines():
            if not chunk:
                continue
            text = chunk.decode() if isinstance(chunk, bytes) else str(chunk)
            if "completed" in text:
                completed = True
                break
            if time.time() - start > 12:
                break

    assert completed, "Project did not complete in time"
    # ensure some langfuse log events were recorded
    assert any(p == project_id for p, _, _ in calls)
    assert len(calls) >= 1
