import io
import zipfile
import json


def make_zip_bytes(file_map: dict):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for name, content in file_map.items():
            z.writestr(name, content)
    b.seek(0)
    return b.read()


def test_valid_zip_upload(client, auth_headers):
    z = make_zip_bytes({"main.py": "print('hello')", "README.md": "# project"})

    files = {"file": ("proj.zip", z, "application/zip")}
    resp = client.post("/projects/create", files=files, data={"personas": "SDE,PM"}, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "Analysis Started"
    # ensure validation report contains python
    assert "validation" in data
    assert data["validation"]["languages"].get("python", 0) >= 1


def test_malicious_zip_path_traversal(client, auth_headers):
    # create a zip with a path traversal entry
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("../evil.txt", "pwned")
    b.seek(0)
    files = {"file": ("evil.zip", b.read(), "application/zip")}
    resp = client.post("/projects/create", files=files, headers=auth_headers)
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert "validation" in detail
    assert "Unsafe" in detail["validation"]["message"] or detail["validation"]["status"] == "validation_failed"


def test_empty_zip_fails(client, auth_headers):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        pass
    b.seek(0)
    files = {"file": ("empty.zip", b.read(), "application/zip")}
    resp = client.post("/projects/create", files=files, headers=auth_headers)
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["validation"]["message"] == "Empty repository"
