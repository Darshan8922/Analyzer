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


def test_pause_resume_and_events(client, auth_headers):
    z = make_zip_bytes({"main.py": "print('hi')"})
    files = {"file": ("proj.zip", z, "application/zip")}
    resp = client.post("/projects/create", files=files, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    project_id = data["project_id"]

    # pause
    r = client.post(f"/projects/{project_id}/pause", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "paused"

    # resume
    r = client.post(f"/projects/{project_id}/resume", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "resumed"

    # events (stream). We will read a few events; eventually should see completed
    with client.stream("GET", f"/projects/{project_id}/events", headers=auth_headers) as stream:
        # read for up to ~10 seconds total (break early if completed)
        start = time.time()
        completed = False
        for chunk in stream.iter_lines():
            if not chunk:
                continue
            text = chunk.decode() if isinstance(chunk, bytes) else str(chunk)
            if "completed" in text:
                completed = True
                break
            if time.time() - start > 10:
                break
        assert completed
