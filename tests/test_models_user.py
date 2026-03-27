from app.models.user import User
from sqlalchemy import Integer, String


def test_user_table_and_columns():
    assert User.__tablename__ == "users"
    cols = {c.name: c for c in User.__table__.columns}

    assert "id" in cols
    assert "email" in cols
    assert "password" in cols
    assert "role" in cols

    assert cols["id"].primary_key is True
    assert isinstance(cols["id"].type, Integer)
    assert isinstance(cols["email"].type, String)
    assert isinstance(cols["password"].type, String)
    assert isinstance(cols["role"].type, String)

                                               
    assert cols["email"].unique is True
    assert cols["email"].index is True

                            
    assert cols["role"].default is not None
    assert cols["role"].default.arg == "user"
