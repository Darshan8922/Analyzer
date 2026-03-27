def test_get_project_status_after_validation(client, auth_headers):
    # upload a small valid zip
    import io, zipfile
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("main.py", "print('ok')")
    b.seek(0)
    files = {"file": ("p.zip", b.read(), "application/zip")}
    resp = client.post("/projects/create", files=files, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    project_id = data["project_id"]

    r = client.get(f"/projects/{project_id}", headers=auth_headers)
    assert r.status_code == 200
    proj = r.json()
    assert proj["project_id"] == project_id
    assert proj["status"] in ("Analysis Started", "running", "completed")
    assert proj["validation_report"] is not None
