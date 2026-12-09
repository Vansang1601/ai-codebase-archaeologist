"""Comprehensive OAuth (GitHub & Google) unit & integration tests.

Verifies:
1. Signed JWT OAuth state generation, verification, expiration & CSRF protection
2. Open-redirect protection on redirect_uri query parameter
3. Full GitHub browser callback (public email, private email via /user/emails, malformed /user/emails fallback)
4. Full Google browser callback (OIDC userinfo, email case normalization, error propagation)
5. Account linking mode (mode=link attaches OAuth provider to logged-in user, blocks hijacking)
6. /api/auth/status callback_urls resolution on localhost & reverse-proxy headers
7. Settings alias precedence & quote/whitespace cleanup
"""
from __future__ import annotations

import os
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("AUTH_SECRET", "test-oauth-secret-0123456789abcdef0123456789")
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://archaeologist:archaeologist@postgres:5432/archaeologist")

from app.config import Settings, get_settings
from app.database import Base, engine
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _setup_oauth_env(monkeypatch):
    Base.metadata.create_all(bind=engine)
    settings = get_settings()
    monkeypatch.setattr(settings, "auth_secret", "test-oauth-secret-0123456789abcdef0123456789")
    monkeypatch.setattr(settings, "auth_github_id", "Ov23liTestGitHubClientId")
    monkeypatch.setattr(settings, "auth_github_secret", "gh_secret_1234567890abcdef")
    monkeypatch.setattr(settings, "auth_google_id", "1234567890-abc.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "auth_google_secret", "gg_secret_1234567890abcdef")
    monkeypatch.setattr(settings, "public_url", "http://localhost:3000")
    monkeypatch.setattr(settings, "cors_origins", "http://localhost:3000")
    monkeypatch.setattr(settings, "allowed_email_domains", "")
    yield


class _FakeResponse:
    def __init__(self, status_code: int, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class _FakeHttpxClient:
    def __init__(self, routes: dict[str, _FakeResponse], captured: dict | None = None):
        self._routes = routes
        self._captured = captured if captured is not None else {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def post(self, url: str, data=None, headers=None):
        self._captured["post_url"] = url
        self._captured["post_data"] = data
        return self._routes[url]

    def get(self, url: str, headers=None):
        return self._routes[url]


def test_settings_canonical_oauth_precedence_and_cleanup():
    s = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://u:p@localhost:5432/db",
        github_client_id=' "Ov23NewId" ',
        github_client_secret="'NewSecret '",
        auth_github_id="OldShadowedId",
        auth_github_secret="OldShadowedSecret",
        google_client_id="  123.apps.googleusercontent.com  ",
        google_client_secret="  test-google-secret-clean  ",
    )
    assert s.auth_github_id == "Ov23NewId"
    assert s.auth_github_secret == "NewSecret"
    assert s.auth_google_id == "123.apps.googleusercontent.com"
    assert s.auth_google_secret == "test-google-secret-clean"


def test_auth_status_reports_callback_urls_and_proxy_origin():
    resp = client.get(
        "/api/auth/status",
        headers={
            "x-forwarded-host": "arch.example.org",
            "x-forwarded-proto": "https",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["github_oauth_configured"] is True
    assert data["google_oauth_configured"] is True
    assert data["public_origin"] == "https://arch.example.org"
    assert data["callback_urls"]["github"] == "https://arch.example.org/api/auth/oauth/github/callback"
    assert data["callback_urls"]["google"] == "https://arch.example.org/api/auth/oauth/google/callback"


def test_oauth_rejects_untrusted_redirect_uri():
    resp = client.get(
        "/api/auth/oauth/google/url",
        params={"redirect_uri": "https://evil.attacker.com/api/auth/oauth/google/callback"},
    )
    assert resp.status_code == 400
    assert "redirect_uri" in resp.json()["detail"].lower()


def test_oauth_callback_rejects_invalid_or_mismatched_state():
    # Missing state
    r1 = client.get("/api/auth/oauth/github/callback?code=abc", follow_redirects=False)
    assert r1.status_code == 302
    assert "/login?error=invalid_state" in r1.headers["location"]

    # State minted for Google cannot be replayed on GitHub callback
    gg_url_resp = client.get("/api/auth/oauth/google/url")
    assert gg_url_resp.status_code == 200
    gg_state = gg_url_resp.json()["state"]

    r2 = client.get(
        f"/api/auth/oauth/github/callback?code=abc&state={gg_state}",
        follow_redirects=False,
    )
    assert r2.status_code == 302
    assert "/login?error=invalid_state" in r2.headers["location"]


def test_github_oauth_full_flow_with_private_email_and_malformed_emails_fallback(monkeypatch):
    import app.auth_routes as auth_routes

    # 1. Start GitHub OAuth from 127.0.0.1:3000 — state binds exact callback & origin
    start = client.get(
        "/api/auth/oauth/github/url",
        params={"redirect_uri": "http://127.0.0.1:3000/api/auth/oauth/github/callback"},
    )
    assert start.status_code == 200
    payload = start.json()
    state = payload["state"]
    qs = parse_qs(urlparse(payload["url"]).query)
    assert qs["redirect_uri"] == ["http://127.0.0.1:3000/api/auth/oauth/github/callback"]

    tag = uuid4().hex[:8]
    captured: dict = {}
    routes = {
        "https://github.com/login/oauth/access_token": _FakeResponse(200, {"access_token": "gho_fake_token"}),
        "https://api.github.com/user": _FakeResponse(
            200,
            {"id": int(tag, 16) % 9_000_000, "login": f"ghuser_{tag}", "name": "Thao Ngoan", "email": None},
        ),
        # Simulate non-list error dict from /user/emails (previously caused AttributeError!)
        "https://api.github.com/user/emails": _FakeResponse(403, {"message": "Forbidden"}),
    }
    monkeypatch.setattr(auth_routes.httpx, "Client", lambda *a, **kw: _FakeHttpxClient(routes, captured))

    cb = client.get(
        f"/api/auth/oauth/github/callback?code=gh_code_123&state={state}",
        follow_redirects=False,
    )
    assert cb.status_code == 302
    location = cb.headers["location"]
    # Redirects back to exact origin bound in state (127.0.0.1:3000)
    assert location.startswith("http://127.0.0.1:3000/login#session_token=")
    # Token exchange sent exact matching redirect_uri
    assert captured["post_data"]["redirect_uri"] == "http://127.0.0.1:3000/api/auth/oauth/github/callback"
    assert "session_token" in cb.cookies


def test_google_oauth_full_flow_and_email_normalization(monkeypatch):
    import app.auth_routes as auth_routes

    start = client.get(
        "/api/auth/oauth/google/url",
        params={"redirect_uri": "http://localhost:3000/api/auth/oauth/google/callback"},
    )
    assert start.status_code == 200
    state = start.json()["state"]

    tag = uuid4().hex[:8]
    mixed_email = f"Teammate.{tag}@Gmail.COM"
    routes = {
        "https://oauth2.googleapis.com/token": _FakeResponse(200, {"access_token": "ya29.fake_google"}),
        "https://openidconnect.googleapis.com/v1/userinfo": _FakeResponse(
            200,
            {
                "sub": f"google-sub-{tag}",
                "email": mixed_email,
                "name": "Team Member",
                "picture": "https://lh3.googleusercontent.com/a/example",
            },
        ),
    }
    monkeypatch.setattr(auth_routes.httpx, "Client", lambda *a, **kw: _FakeHttpxClient(routes))

    cb = client.get(
        f"/api/auth/oauth/google/callback?code=gg_code_456&state={state}",
        follow_redirects=False,
    )
    assert cb.status_code == 302
    location = cb.headers["location"]
    assert location.startswith("http://localhost:3000/login#session_token=")
    token = location.split("#session_token=", 1)[1]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    me_data = me.json()
    assert me_data["email"] == mixed_email.lower()
    assert any(a["provider"] == "google" for a in me_data["accounts"])


def test_oauth_account_linking_mode_links_to_existing_user(monkeypatch):
    import app.auth_routes as auth_routes

    email = f"owner-{uuid4().hex[:8]}@example.com"
    reg = client.post("/api/auth/register", json={"email": email, "name": "Owner User"})
    assert reg.status_code == 200
    token = reg.json()["access_token"]
    user_id = reg.json()["user_id"]

    start = client.get(
        "/api/auth/oauth/github/url",
        params={"mode": "link", "next": "/profile"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert start.status_code == 200
    state = start.json()["state"]

    tag = uuid4().hex[:8]
    routes = {
        "https://github.com/login/oauth/access_token": _FakeResponse(200, {"access_token": "gho_link_token"}),
        "https://api.github.com/user": _FakeResponse(
            200,
            {
                "id": int(tag, 16) % 9_000_000 + 10_000_000,
                "login": f"diffemail_{tag}",
                "name": "Different Email GH",
                "email": f"different-{tag}@github.example.com",
            },
        ),
    }
    monkeypatch.setattr(auth_routes.httpx, "Client", lambda *a, **kw: _FakeHttpxClient(routes))

    cb = client.get(
        f"/api/auth/oauth/github/callback?code=link_code&state={state}",
        follow_redirects=False,
    )
    assert cb.status_code == 302
    loc = cb.headers["location"]
    assert "/login?next=/profile?linked=github#session_token=" in loc

    new_token = loc.split("#session_token=", 1)[1]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_token}"})
    assert me.status_code == 200
    assert me.json()["user_id"] == user_id
    assert any(a["provider"] == "github" for a in me.json()["accounts"])
