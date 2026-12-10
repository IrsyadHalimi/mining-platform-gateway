from fastapi.testclient import TestClient
from jose import jwt

from app.main import app

client = TestClient(app)


def test_oidc_discovery_and_jwks():
    disc = client.get("/.well-known/openid-configuration")
    assert disc.status_code == 200
    assert "RS256" in disc.json()["id_token_signing_alg_values_supported"]

    jwks = client.get("/.well-known/jwks.json")
    assert jwks.status_code == 200
    keys = jwks.json()["keys"]
    assert len(keys) == 1
    assert keys[0]["kty"] == "RSA"
    assert keys[0]["alg"] == "RS256"
    assert keys[0]["n"] and keys[0]["e"] and keys[0]["kid"]


def test_rs256_login_verify_via_jwks_and_refresh_rotation():
    res = client.post(
        "/api/v1/auth/login",
        json={"email": "hse.manager@mining.co.id", "password": "password123"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    token = body["access_token"]

    # Verify JWT header uses RS256 + kid matching JWKS
    hdr = jwt.get_unverified_header(token)
    assert hdr["alg"] == "RS256"
    jwks = client.get("/.well-known/jwks.json").json()
    assert hdr["kid"] == jwks["keys"][0]["kid"]

    # Verify cryptographic signature using ONLY the public JWKS endpoint!
    claims = jwt.decode(
        token,
        jwks,
        algorithms=["RS256"],
        audience="mining-operations-platform",
        issuer="http://127.0.0.1:8008",
    )
    assert claims["email"] == "hse.manager@mining.co.id"
    assert "ftw:view_all" in claims["permissions"]
    assert "card:approve" in claims["permissions"]

    # /me works with RS256 token
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["employee_code"] == "HSE-001"

    # Refresh token rotates cleanly
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]})
    assert ref.status_code == 200
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]})
    assert reused.status_code == 401
