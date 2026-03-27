import io
import zipfile
import os
from app.core.database import SessionLocal
from app.models.project import Project


def test_create_project_non_zip(client, auth_headers):
    files = {"file": ("test.txt", b"not-a-zip", "text/plain")}
    resp = client.post("/projects/create", files=files, headers=auth_headers)
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Only ZIP allowed"


def test_create_project_zip(client, tmp_path, auth_headers):
                                  
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, mode="w") as z:
        z.writestr("main.py", "print('hello')")
    bio.seek(0)

    files = {"file": ("project.zip", bio.read(), "application/zip")}
    resp = client.post("/projects/create", files=files, headers=auth_headers)
    assert resp.status_code == 200

    body = resp.json()
    assert "project_id" in body and body["status"] == "Analysis Started"
    project_id = body["project_id"]

                       
    file_path = f"storage/uploads/{project_id}.zip"
    assert os.path.exists(file_path)

                    
    db = SessionLocal()
    proj = db.query(Project).filter(Project.id == project_id).first()
    assert proj is not None

                   
    os.remove(file_path)
