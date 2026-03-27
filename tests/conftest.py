import os
os.environ.setdefault("SECRET_KEY", "testsecret")
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.database import Base, engine
from app.workflows import orchestrator


@pytest.fixture(autouse=True)
def reset_db():
    orchestrator.reset_state()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth_headers(client):
    client.post("/auth/signup", json={"email": "user@example.com", "password": "password123"})
    resp = client.post("/auth/login", json={"email": "user@example.com", "password": "password123"})
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
