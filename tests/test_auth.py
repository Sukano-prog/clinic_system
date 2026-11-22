"""Login + JWT claim tests. These protect the frontend's _p.role dependency."""
from app.utils.auth import create_access_token, verify_token


def test_token_roundtrip_carries_role():
    tok = create_access_token(data={"sub": "x@y.z", "role": "lab_technician"})
    payload = verify_token(tok)
    assert payload is not None
    assert payload["sub"] == "x@y.z"
    assert payload["role"] == "lab_technician"


def test_token_has_expiry():
    tok = create_access_token(data={"sub": "x@y.z", "role": "admin"})
    payload = verify_token(tok)
    assert "exp" in payload


def test_login_success_returns_token(client, admin_user):
    r = client.post("/api/v1/login", json={
        "email": "admin@test.local",
        "password": "AdminPass123!",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"

    # The token must carry role=admin (this is what the frontend decodes)
    payload = verify_token(body["access_token"])
    assert payload["role"] == "admin"
    assert payload["sub"] == "admin@test.local"


def test_login_wrong_password(client, admin_user):
    r = client.post("/api/v1/login", json={
        "email": "admin@test.local",
        "password": "wrong",
    })
    assert r.status_code == 401


def test_login_unknown_email(client):
    r = client.post("/api/v1/login", json={
        "email": "nobody@test.local",
        "password": "whatever",
    })
    assert r.status_code == 401
