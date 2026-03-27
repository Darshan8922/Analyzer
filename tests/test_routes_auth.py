def test_signup_and_login(client):
    resp = client.post("/auth/signup", json={"email": "a@b.com", "password": "password123"})
    assert resp.status_code == 200
    assert resp.json() == {"message": "User registered"}

    resp = client.post("/auth/login", json={"email": "a@b.com", "password": "password123"})
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body and body["token_type"] == "bearer"


def test_signup_duplicate(client):
    client.post("/auth/signup", json={"email": "dup@b.com", "password": "password123"})
    resp = client.post("/auth/signup", json={"email": "dup@b.com", "password": "password123"})
    assert resp.status_code == 400
    assert resp.json()["detail"] == "User already registered"


def test_login_invalid(client):
    resp = client.post("/auth/login", json={"email": "no@user.com", "password": "password123"})
    assert resp.status_code == 401


def test_me_requires_auth(client, auth_headers):
    resp = client.get("/auth/me")
    assert resp.status_code == 401
    resp = client.get("/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "email" in body and "role" in body
