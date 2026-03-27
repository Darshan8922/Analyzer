from app.models.project import Project
from sqlalchemy import String


def test_project_table_and_columns():
    assert Project.__tablename__ == "projects"
    cols = {c.name: c for c in Project.__table__.columns}

    assert "id" in cols
    assert "owner_email" in cols
    assert "status" in cols

    assert cols["id"].primary_key is True
    assert isinstance(cols["id"].type, String)
    assert isinstance(cols["owner_email"].type, String)
    assert isinstance(cols["status"].type, String)
