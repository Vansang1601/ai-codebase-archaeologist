"""Auth API endpoints for M2.

Provides:
- GET  /api/auth/status               — config & health check
- GET  /api/auth/oauth/{provider}/url — initiate OAuth (GitHub / Google)
- POST /api/auth/oauth/{provider}/callback — API-mode OAuth code exchange
- GET  /api/auth/oauth/{provider}/callback — browser redirect from provider
- POST /api/auth/magic-link           — generate magic link token
- GET  /api/auth/magic-link/verify    — verify magic link, issue session
- POST /api/auth/register             — dev-only workspace registration
- POST /api/auth/login                — dev-only workspace login
- POST /api/auth/logout               — revoke current session
- GET  /api/auth/me                   — current user profile + accounts
- PATCH /api/auth/me                  — update display name / locale
- GET  /api/auth/sessions             — list all active sessions for user
- DELETE /api/auth/sessions/{session_id} — revoke a specific session
- GET  /api/auth/github/installations — GitHub App installations
- POST /api/auth/github/installations — register GitHub App installation
- GET  /api/auth/github/repositories  — repos accessible via GitHub App

Security features:
- Rate limiting: 5 req/min on login/OAuth/magic-link endpoints
- JWT jti claim: each token is uniquely identified
- Server-side session table: tokens can be revoked on logout
- Audit log: every auth event is recorded in auth_audit_log
- OAuth state parameter: prevents CSRF on OAuth callbacks
- SameSite=Lax cookie with Secure flag in production
"""
from __future__ import annotations

import datetime as _dt
import os
import secrets
import time
from pathlib import Path
from urllib.parse import quote, urlencode, urlparse

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import (
    ALGORITHM,
    check_rate_limit,
    create_access_token,
    create_magic_link_token,
    get_current_user,
    get_current_user_optional,
    get_user_tenant_id,
    log_auth_event,
    revoke_session_by_jti,
    verify_magic_link_token,
)
from .auth_models import (
    AuthAuditLog,
    AuthSession,
    GitHubInstallation,
    Tenant,
    TenantMember,
    User,
    AuthAccount,
)
from .config import get_settings
from .database import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class RegisterRequest(BaseModel):
    code: str | None = None
    email: str
    name: str | None = None
    password: str | None = None
    preferred_locale: str = "en"


class LoginRequest(BaseModel):
    email: str
    password: str | None = None


def _hash_password(password: str) -> str:
    import hashlib
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 600_000)
    return f"pbkdf2_v2${salt}${dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    import hashlib, hmac
    parts = (stored or "").split("$")
    if len(parts) != 3 or parts[0] not in ("pbkdf2_sha256", "pbkdf2_v2"):
        return False
    _, salt, expected = parts
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 600_000 if parts[0] == "pbkdf2_v2" else 120_000).hex()
    return hmac.compare_digest(dk, expected)


class OAuthCallbackRequest(BaseModel):
    code: str
    state: str | None = None
    redirect_uri: str | None = None


class GitHubInstallRequest(BaseModel):
    installation_id: int
    github_account: str


class MagicLinkRequest(BaseModel):
    email: str
    name: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    tenant_id: str


class UpdateProfileRequest(BaseModel):
    name: str | None = None
    email: str | None = None
    preferred_locale: str | None = None


# ---------------------------------------------------------------------------
# GET /api/auth/status - check configuration status
# ---------------------------------------------------------------------------
_PLACEHOLDER_MARKERS = (
    "your-",
    "change-me",
    "replace-me",
    "example",
    "<",
    ">",
    "placeholder",
)


def _is_placeholder(value: str | None) -> bool:
    v = (value or "").strip().lower()
    if not v:
        return True
    return any(m in v for m in _PLACEHOLDER_MARKERS)


def _preview_id(value: str | None) -> str:
    v = (value or "").strip()
    if not v:
        return ""
    if len(v) <= 12:
        return v[:4] + "…"
    return f"{v[:8]}…{v[-6:]}"


def _registered_oauth_origins(settings, current_origin: str) -> list[str]:
    """Resolve OAuth callback origins expected by configured GitHub/Google apps."""
    if getattr(settings, "oauth_registered_origins", ""):
        items = [x.strip().rstrip("/") for x in settings.oauth_registered_origins.split(",") if x.strip()]
        if items:
            return items
    roots: list[str] = []
    if settings.environment.lower() != "production" and "PYTEST_CURRENT_TEST" not in os.environ:
        env_file = Path(__file__).resolve().parents[2] / ".env"
        if env_file.is_file():
            try:
                from dotenv import dotenv_values
                raw_env = dotenv_values(env_file, encoding="utf-8-sig", interpolate=False)
                if raw_env.get("OAUTH_REGISTERED_ORIGINS"):
                    roots = [x.strip().rstrip("/") for x in str(raw_env["OAUTH_REGISTERED_ORIGINS"]).split(",") if x.strip()]
                elif raw_env.get("PUBLIC_URL"):
                    roots = [str(raw_env["PUBLIC_URL"]).strip().rstrip("/")]
            except Exception:
                pass
    if not roots and settings.public_url:
        roots = [settings.public_url.rstrip("/")]
    return roots or [current_origin.rstrip("/")]


@router.get("/status")
def auth_status(request: Request):
    settings = get_settings()
    is_prod = settings.environment.lower() == "production"
    gh_oauth_ok = bool(
        settings.auth_github_id
        and settings.auth_github_secret
        and not _is_placeholder(settings.auth_github_id)
        and not _is_placeholder(settings.auth_github_secret)
    )
    google_oauth_ok = bool(
        settings.auth_google_id
        and settings.auth_google_secret
        and not _is_placeholder(settings.auth_google_id)
        and not _is_placeholder(settings.auth_google_secret)
    )
    gh_app_ok = bool(settings.github_app_id and settings.github_app_private_key)
    origin = _public_origin(request, settings)
    reg_origins = _registered_oauth_origins(settings, origin)
    origin_mismatch = bool((gh_oauth_ok or google_oauth_ok) and reg_origins and origin.rstrip("/") not in reg_origins)

    required_configs = []
    if not settings.auth_secret:
        required_configs.append("AUTH_SECRET")
    if not gh_oauth_ok:
        required_configs.append("GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET")
    if not google_oauth_ok:
        required_configs.append("GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET")
    if not gh_app_ok:
        required_configs.append("GITHUB_APP_ID, GITHUB_APP_PRIVATE_KEY")

    oauth_warnings = []
    if settings.auth_google_id and not _is_placeholder(settings.auth_google_id):
        if not settings.auth_google_id.endswith(".apps.googleusercontent.com"):
            oauth_warnings.append("GOOGLE_CLIENT_ID does not end with .apps.googleusercontent.com")
    if origin_mismatch:
        oauth_warnings.append(
            f"Origin đang truy cập ({origin}) khác với địa chỉ đã khai báo trong .env ({', '.join(reg_origins)}). "
            f"Cần thêm Callback URL tương ứng trên GitHub/Google hoặc mở đúng {', '.join(reg_origins)}."
        )

    return {
        "email_verification": is_prod,
        "smtp_ready": bool(settings.smtp_host and settings.smtp_from),
        "auth_configured": bool(settings.auth_secret),
        "github_oauth_configured": gh_oauth_ok,
        "google_oauth_configured": google_oauth_ok,
        "github_app_configured": gh_app_ok,
        "llm_configured": bool(settings.llm_base_url and settings.llm_api_key and settings.llm_model),
        "environment": settings.environment,
        "allow_dev_login": settings.allow_dev_login and not is_prod,
        "public_origin": origin,
        "callback_urls": {
            "github": f"{origin}/api/auth/oauth/github/callback",
            "google": f"{origin}/api/auth/oauth/google/callback",
        },
        "oauth_diagnostics": {
            "github_client_id_preview": _preview_id(settings.auth_github_id) if gh_oauth_ok else "",
            "google_client_id_preview": _preview_id(settings.auth_google_id) if google_oauth_ok else "",
            "registered_origins": reg_origins,
            "origin_mismatch": origin_mismatch,
            "warnings": oauth_warnings,
        },
        "required_configs": required_configs,
        "message": "ok" if (settings.auth_secret and gh_oauth_ok and google_oauth_ok) else "CONFIGURATION_REQUIRED",
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_internal_host(host: str) -> bool:
    h = (host or "").strip().lower()
    return (
        not h
        or h == "testserver"
        or h.startswith(("backend:", "127.0.0.1:8000", "localhost:8000", "127.0.0.1:8100", "localhost:8100", "0.0.0.0:"))
    )


def _public_origin(request: Request, settings) -> str:
    """Resolve public origin from proxy headers or PUBLIC_URL (works on localhost AND any domain/tunnel)."""
    raw_host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
    if not _is_internal_host(raw_host):
        proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip()
        if not proto:
            cf_visitor = request.headers.get("cf-visitor") or ""
            if '"https"' in cf_visitor:
                proto = "https"
        if not proto:
            proto = "https" if raw_host.endswith(".trycloudflare.com") else (request.url.scheme or "http")
        return f"{proto}://{raw_host}".rstrip("/")

    # Fallback when Next.js rewrite forwards internal host `backend:8000` without X-Forwarded-Host
    for hdr in ("origin", "referer"):
        val = (request.headers.get(hdr) or "").strip()
        if val:
            parsed = urlparse(val)
            if parsed.scheme in ("http", "https") and parsed.netloc and not _is_internal_host(parsed.netloc):
                cand = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
                allowed = {x.rstrip("/") for x in settings.cors_origin_list}
                if settings.public_url:
                    allowed.add(settings.public_url.rstrip("/"))
                if (
                    cand in allowed
                    or (parsed.hostname or "") in ("localhost", "127.0.0.1")
                    or settings.environment.lower() != "production"
                ):
                    return cand

    if settings.public_url:
        return settings.public_url.rstrip("/")
    return settings.cors_origins.split(",")[0].strip().rstrip("/")


def _safe_next_path(next_path: str | None, default: str = "/library") -> str:
    if not next_path:
        return default
    p = next_path.strip()
    if not p.startswith("/") or p.startswith("//") or "\\" in p or ":" in p.split("?", 1)[0]:
        return default
    return p


def _resolve_oauth_callback(
    provider: str,
    request: Request,
    redirect_uri: str | None,
    settings,
) -> tuple[str, str]:
    """Validate and resolve (origin, callback_url) for OAuth start."""
    detected_origin = _public_origin(request, settings)
    expected_path = f"/api/auth/oauth/{provider}/callback"

    if not redirect_uri:
        return detected_origin, f"{detected_origin}{expected_path}"

    parsed = urlparse(redirect_uri.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.path.rstrip("/") != expected_path:
        raise HTTPException(status_code=400, detail="Invalid OAuth redirect_uri")

    cand_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    allowed_origins = {detected_origin.rstrip("/")} | {x.rstrip("/") for x in settings.cors_origin_list}
    if settings.public_url:
        allowed_origins.add(settings.public_url.rstrip("/"))

    hostname = (parsed.hostname or "").lower()
    if cand_origin in allowed_origins or hostname in ("localhost", "127.0.0.1"):
        return cand_origin, f"{cand_origin}{expected_path}"

    raise HTTPException(status_code=400, detail="Untrusted OAuth redirect_uri origin")


def _create_oauth_state(
    provider: str,
    origin: str,
    callback_url: str,
    next_path: str,
    link_user_id: str | None,
    settings,
) -> str:
    """Create a short-lived signed JWT OAuth state token (CSRF protection + exact callback binding)."""
    now = _dt.datetime.now(_dt.timezone.utc)
    payload = {
        "purpose": "oauth_state",
        "provider": provider,
        "origin": origin,
        "callback_url": callback_url,
        "next": next_path,
        "link_user_id": link_user_id,
        "nonce": secrets.token_urlsafe(12),
        "iat": now,
        "exp": now + _dt.timedelta(minutes=10),
    }
    return jwt.encode(payload, settings.auth_secret, algorithm=ALGORITHM)


def _decode_oauth_state(state: str | None, expected_provider: str, settings, *, verify_exp: bool = True) -> dict:
    if not state or not settings.auth_secret:
        raise HTTPException(status_code=400, detail="invalid_state")
    try:
        payload = jwt.decode(
            state,
            settings.auth_secret,
            algorithms=[ALGORITHM],
            options={"verify_exp": verify_exp},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=400, detail="expired_state")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=400, detail="invalid_state")

    if payload.get("purpose") != "oauth_state" or payload.get("provider") != expected_provider:
        raise HTTPException(status_code=400, detail="invalid_state")
    return payload


def _check_allowed_email_domain(email: str, settings) -> None:
    allowed_raw = (settings.allowed_email_domains or "").strip()
    if not allowed_raw:
        return
    allowed = {d.strip().lower().lstrip("@") for d in allowed_raw.split(",") if d.strip()}
    if not allowed:
        return
    domain = email.split("@", 1)[-1].lower() if "@" in email else ""
    if domain not in allowed:
        raise HTTPException(status_code=403, detail="email_domain_not_allowed")


def _build_session_redirect(origin: str, jwt_token: str, next_path: str = "/library") -> RedirectResponse:
    """Redirect to /login with the JWT fragment and set the session cookie."""
    safe_next = _safe_next_path(next_path, default="/library")
    query = f"?next={quote(safe_next, safe='/?=&')}" if safe_next != "/library" else ""
    if get_settings().environment.lower() == "production":
        response = RedirectResponse(url=origin + safe_next, status_code=302)
        _cookie(response, jwt_token)
        return response
    response = RedirectResponse(url=f"{origin}/login{query}#session_token={jwt_token}", status_code=302)
    response.set_cookie(
        key="session_token",
        value=jwt_token,
        httponly=False,          # Must remain False — frontend JS reads it for Bearer header
        samesite="lax",
        secure=origin.startswith("https://"),
        max_age=60 * 60 * 24 * 7,  # 7 days cookie lifetime
        path="/",
    )
    return response


# ---------------------------------------------------------------------------
# GET /api/auth/oauth/{provider}/url - initiate OAuth
# ---------------------------------------------------------------------------
@router.get("/oauth/{provider}/url")
def get_oauth_url(
    provider: str,
    request: Request,
    redirect_uri: str | None = Query(default=None),
    next: str | None = Query(default=None),
    mode: str = Query(default="login"),
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Generate the OAuth authorization URL with a signed CSRF state parameter."""
    # Rate limit: prevent state-spam / enumeration
    check_rate_limit(f"oauth_url:{provider}", request, max_hits=20, window_seconds=60)

    settings = get_settings()
    if provider not in ("github", "google"):
        raise HTTPException(status_code=400, detail=f"Unsupported OAuth provider: {provider}")

    if not settings.auth_secret:
        raise HTTPException(
            status_code=503,
            detail="CONFIGURATION_REQUIRED: AUTH_SECRET is not configured in environment.",
        )

    if provider == "github":
        if (
            not settings.auth_github_id
            or not settings.auth_github_secret
            or _is_placeholder(settings.auth_github_id)
            or _is_placeholder(settings.auth_github_secret)
        ):
            raise HTTPException(
                status_code=503,
                detail="CONFIGURATION_REQUIRED: GitHub OAuth is not configured. Missing GITHUB_CLIENT_ID / GITHUB_CLIENT_SECRET in .env.",
            )
    elif provider == "google":
        if (
            not settings.auth_google_id
            or not settings.auth_google_secret
            or _is_placeholder(settings.auth_google_id)
            or _is_placeholder(settings.auth_google_secret)
        ):
            raise HTTPException(
                status_code=503,
                detail="CONFIGURATION_REQUIRED: Google OAuth is not configured. Missing GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET in .env.",
            )

    origin, callback_url = _resolve_oauth_callback(provider, request, redirect_uri, settings)
    link_user_id = current_user.id if (mode == "link" and current_user is not None) else None
    default_next = f"/profile?linked={provider}" if link_user_id else "/library"
    next_path = _safe_next_path(next, default=default_next)
    if link_user_id and next_path == "/profile":
        next_path = f"/profile?linked={provider}"

    state = _create_oauth_state(provider, origin, callback_url, next_path, link_user_id, settings)

    if provider == "github":
        params = {
            "client_id": settings.auth_github_id,
            "scope": "read:user user:email",
            "state": state,
            "redirect_uri": callback_url,
        }
        return {
            "provider": "github",
            "url": f"https://github.com/login/oauth/authorize?{urlencode(params)}",
            "state": state,
            "redirect_uri": callback_url,
        }

    params = {
        "client_id": settings.auth_google_id,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
        "redirect_uri": callback_url,
    }
    return {
        "provider": "google",
        "url": f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}",
        "state": state,
        "redirect_uri": callback_url,
    }


# ---------------------------------------------------------------------------
# OAuth profile exchange
# ---------------------------------------------------------------------------

def _safe_json(resp: httpx.Response) -> dict | list:
    try:
        return resp.json()
    except Exception:
        return {}


def _exchange_oauth_profile(
    provider: str,
    code: str,
    callback_url: str | None,
    settings,
) -> tuple[str, str | None, str | None, str | None]:
    """Exchange an OAuth authorization code for (email, name, avatar_url, provider_id)."""
    if provider == "github":
        if not settings.auth_github_id or not settings.auth_github_secret:
            raise HTTPException(status_code=503, detail="GitHub OAuth is not configured")

        with httpx.Client(timeout=15) as client:
            token_data_req = {
                "client_id": settings.auth_github_id,
                "client_secret": settings.auth_github_secret,
                "code": code,
            }
            if callback_url:
                token_data_req["redirect_uri"] = callback_url
            token_resp = client.post(
                "https://github.com/login/oauth/access_token",
                data=token_data_req,
                headers={"Accept": "application/json"},
            )
            token_payload = _safe_json(token_resp)
            if not isinstance(token_payload, dict):
                token_payload = {}
            access_token = token_payload.get("access_token")
            if not access_token:
                gh_err = token_payload.get("error")
                raise HTTPException(status_code=400, detail=f"github_{gh_err}" if gh_err else "github_token_failed")

            gh_headers = {
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "AI-Codebase-Archaeologist",
            }
            user_resp = client.get("https://api.github.com/user", headers=gh_headers)
            gh_user = _safe_json(user_resp)
            if user_resp.status_code != 200 or not isinstance(gh_user, dict):
                raise HTTPException(status_code=400, detail="github_profile_failed")

            provider_id = str(gh_user.get("id")) if gh_user.get("id") is not None else None
            login = gh_user.get("login") or "github-user"
            name = gh_user.get("name") or login
            avatar_url = gh_user.get("avatar_url")
            email = gh_user.get("email")

            if settings.environment.lower()=="production" or not email:
                email = None
                emails_resp = client.get("https://api.github.com/user/emails", headers=gh_headers)
                emails = _safe_json(emails_resp) if emails_resp.status_code == 200 else []
                if isinstance(emails, list):
                    valid_emails = [e for e in emails if isinstance(e, dict) and e.get("email")]
                    primary_verified = next((e["email"] for e in valid_emails if e.get("primary") and e.get("verified")), None)
                    primary_any = next((e["email"] for e in valid_emails if e.get("primary")), None)
                    any_verified = next((e["email"] for e in valid_emails if e.get("verified")), None)
                    email = primary_verified or any_verified
                    if settings.environment.lower() != "production":
                        email = email or primary_any or (valid_emails[0]["email"] if valid_emails else None)
                if not email:
                    uid = provider_id or "0"
                    email = f"{uid}+{login}@users.noreply.github.com"

    elif provider == "google":
        if not settings.auth_google_id or not settings.auth_google_secret:
            raise HTTPException(status_code=503, detail="Google OAuth is not configured")

        with httpx.Client(timeout=15) as client:
            token_data = {
                "client_id": settings.auth_google_id,
                "client_secret": settings.auth_google_secret,
                "code": code,
                "grant_type": "authorization_code",
            }
            if callback_url:
                token_data["redirect_uri"] = callback_url
            token_resp = client.post(
                "https://oauth2.googleapis.com/token",
                data=token_data,
            )
            token_payload = _safe_json(token_resp)
            if not isinstance(token_payload, dict):
                token_payload = {}
            access_token = token_payload.get("access_token")
            if not access_token:
                g_err = token_payload.get("error")
                raise HTTPException(status_code=400, detail=f"google_{g_err}" if g_err else "google_token_failed")

            user_resp = client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            g_user = _safe_json(user_resp)
            if user_resp.status_code != 200 or not isinstance(g_user, dict):
                raise HTTPException(status_code=400, detail="google_profile_failed")
            raw_pid = g_user.get("sub") if g_user.get("sub") is not None else g_user.get("id")
            provider_id = str(raw_pid) if raw_pid is not None else None
            if settings.environment.lower()=="production" and g_user.get("email_verified") is not True:
                raise HTTPException(400, "google_unverified_email")
            email = g_user.get("email")
            name = g_user.get("name")
            avatar_url = g_user.get("picture")
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported provider: {provider}")

    email = (email or "").strip().lower()
    if not email:
        raise HTTPException(status_code=400, detail="no_email")
    return email, name, avatar_url, provider_id


def _upsert_oauth_user(
    db: Session,
    provider: str,
    provider_id: str | None,
    email: str,
    name: str | None,
    avatar_url: str | None,
    *,
    link_user_id: str | None = None,
) -> tuple[User, str]:
    """Find or create a User, personal Tenant, TenantMember, and AuthAccount."""
    email_norm = email.strip().lower()

    existing_acc = None
    if provider_id:
        existing_acc = db.scalar(
            select(AuthAccount).where(
                AuthAccount.provider == provider,
                AuthAccount.provider_account_id == provider_id,
            )
        )

    user: User | None = None
    if link_user_id:
        if existing_acc and existing_acc.user_id != link_user_id:
            raise HTTPException(status_code=400, detail="account_already_linked")
        user = db.get(User, link_user_id)

    if user is None and existing_acc:
        user = db.get(User, existing_acc.user_id)

    if user is None:
        user = db.scalar(select(User).where(func.lower(User.email) == email_norm))

    if not user:
        user = User(email=email_norm, name=name, avatar_url=avatar_url)
        db.add(user)
        db.flush()
    else:
        # Update avatar/name if missing
        if not user.avatar_url and avatar_url:
            user.avatar_url = avatar_url
        if not user.name and name:
            user.name = name

    membership = db.scalar(select(TenantMember).where(TenantMember.user_id == user.id).limit(1))
    if not membership:
        tenant = Tenant(name=f"{user.email}'s workspace", owner_user_id=user.id)
        db.add(tenant)
        db.flush()
        membership = TenantMember(tenant_id=tenant.id, user_id=user.id, role="owner")
        db.add(membership)
        db.flush()

    if provider_id and not existing_acc:
        db.add(AuthAccount(user_id=user.id, provider=provider, provider_account_id=provider_id))

    db.commit()
    db.refresh(user)
    return user, membership.tenant_id


# ---------------------------------------------------------------------------
# POST /api/auth/oauth/{provider}/callback - API-mode code exchange
# ---------------------------------------------------------------------------
@router.post("/oauth/{provider}/callback", response_model=TokenResponse)
def oauth_callback(
    provider: str,
    payload: OAuthCallbackRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """API-mode OAuth code exchange (called from frontend JS, not browser redirect)."""
    check_rate_limit(f"oauth_cb:{provider}", request, max_hits=15, window_seconds=60)

    settings = get_settings()
    if not settings.auth_secret:
        raise HTTPException(status_code=503, detail="AUTH_SECRET is not configured")

    callback_url = payload.redirect_uri
    link_user_id: str | None = None
    if not payload.state and settings.environment.lower()=="production":
        raise HTTPException(400,"invalid_state")
    if payload.state:
        state_data = _decode_oauth_state(payload.state, provider, settings)
        if callback_url and callback_url != state_data.get("callback_url"):
            raise HTTPException(400,"invalid_callback")
        callback_url = state_data.get("callback_url")
        link_user_id = state_data.get("link_user_id")

    try:
        email, name, avatar_url, provider_id = _exchange_oauth_profile(
            provider, payload.code, callback_url, settings
        )
        _check_allowed_email_domain(email, settings)
        user, tenant_id = _upsert_oauth_user(
            db, provider, provider_id, email, name, avatar_url, link_user_id=link_user_id
        )
    except HTTPException:
        log_auth_event(db, "oauth_failed", provider=provider, request=request, success=False)
        raise
    except Exception as exc:
        log_auth_event(db, "oauth_failed", provider=provider, request=request, success=False,
                       detail=str(type(exc).__name__))
        raise HTTPException(status_code=400, detail=f"{provider} OAuth error: {type(exc).__name__}")

    jwt_token = create_access_token(user.id, tenant_id, db=db, request=request)
    db.commit()
    log_auth_event(db, "oauth_success", user_id=user.id, provider=provider, request=request)
    if settings.environment.lower()=="production":
        _cookie(response,jwt_token)
        jwt_token=""
    return TokenResponse(access_token=jwt_token, user_id=user.id, tenant_id=tenant_id)


# ---------------------------------------------------------------------------
# GET /api/auth/oauth/{provider}/callback - browser redirect from provider
# ---------------------------------------------------------------------------
@router.get("/oauth/{provider}/callback")
def oauth_browser_callback(
    provider: str,
    request: Request,
    code: str = Query(default=None),
    state: str = Query(default=None),
    error: str = Query(default=None),
    error_description: str = Query(default=None),
    db: Session = Depends(get_db),
):
    """Browser redirect endpoint: validates signed state, exchanges code, sets cookie, redirects."""
    settings = get_settings()
    origin = _public_origin(request, settings)
    next_path = "/library"
    link_user_id: str | None = None

    # Best-effort origin recovery from state even if provider returned an error
    if state and settings.auth_secret:
        try:
            peek = _decode_oauth_state(state, provider, settings, verify_exp=False)
            if peek.get("origin"):
                origin = str(peek["origin"]).rstrip("/")
            if peek.get("next"):
                next_path = _safe_next_path(str(peek["next"]))
            link_user_id = peek.get("link_user_id")
        except HTTPException:
            pass

    def _error_redirect(err_code: str) -> RedirectResponse:
        safe_code = quote(str(err_code)[:120], safe="_-")
        if link_user_id:
            return RedirectResponse(url=f"{origin}/profile?oauth_error={safe_code}", status_code=302)
        return RedirectResponse(url=f"{origin}/login?error={safe_code}", status_code=302)

    if error:
        detail = f"{error}: {error_description}" if error_description else error
        log_auth_event(db, "oauth_failed", provider=provider, request=request, success=False, detail=detail[:240])
        err_out = error if error.startswith(f"{provider}_") else f"{provider}_{error}"
        return _error_redirect(err_out)

    if not code:
        log_auth_event(db, "oauth_failed", provider=provider, request=request, success=False, detail="missing_code")
        return _error_redirect("missing_code")

    try:
        state_data = _decode_oauth_state(state, provider, settings, verify_exp=True)
        origin = str(state_data.get("origin") or origin).rstrip("/")
        callback_url = str(state_data.get("callback_url") or f"{origin}/api/auth/oauth/{provider}/callback")
        next_path = _safe_next_path(state_data.get("next"), default="/library")
        link_user_id = state_data.get("link_user_id")
    except HTTPException as exc:
        err_code = str(exc.detail)
        log_auth_event(db, "oauth_failed", provider=provider, request=request, success=False, detail=err_code)
        return _error_redirect(err_code)

    try:
        email, name, avatar_url, provider_id = _exchange_oauth_profile(provider, code, callback_url, settings)
        _check_allowed_email_domain(email, settings)
        user, tenant_id = _upsert_oauth_user(
            db, provider, provider_id, email, name, avatar_url, link_user_id=link_user_id
        )
    except HTTPException as exc:
        err_code = str(exc.detail) if exc.status_code in (400, 403) else f"{provider}_not_configured"
        log_auth_event(db, "oauth_failed", provider=provider, request=request, success=False, detail=err_code[:240])
        return _error_redirect(err_code)
    except Exception as exc:
        log_auth_event(db, "oauth_failed", provider=provider, request=request, success=False,
                       detail=f"{type(exc).__name__}: {str(exc)[:180]}")
        return _error_redirect("oauth_exception")

    jwt_token = create_access_token(user.id, tenant_id, db=db, request=request)
    db.commit()
    log_auth_event(db, "oauth_success", user_id=user.id, provider=provider, request=request)
    return _build_session_redirect(origin, jwt_token, next_path=next_path)


# ---------------------------------------------------------------------------
# POST /api/auth/magic-link & GET /api/auth/magic-link/verify
# ---------------------------------------------------------------------------
@router.post("/magic-link")
def create_magic_link(
    payload: MagicLinkRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user_optional),
):
    """Generate a magic login link. Rate limited to 5/min per IP."""
    check_rate_limit("magic_link", request, max_hits=5, window_seconds=60)

    settings = get_settings()
    is_prod = settings.environment.lower() == "production"
    if is_prod or not settings.allow_dev_login:
        raise HTTPException(
            status_code=403,
            detail="Magic-link generation requires an active session when dev login is disabled",
        )
    if not settings.auth_secret:
        raise HTTPException(status_code=503, detail="AUTH_SECRET not configured")

    email = payload.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Invalid email address")

    expires_minutes = 15
    magic_token = create_magic_link_token(
        email=email,
        name=(payload.name or "").strip() or None,
        expires_minutes=expires_minutes,
    )
    origin = _public_origin(request, settings)
    log_auth_event(db, "magic_link_sent", provider="magic_link", request=request,
                   detail=f"email={email}")
    db.commit()
    return {
        "login_url": f"{origin}/api/auth/magic-link/verify?token={magic_token}",
        "expires_in_seconds": expires_minutes * 60,
    }


@router.get("/magic-link/verify")
def verify_magic_link(
    request: Request,
    token: str = Query(...),
    db: Session = Depends(get_db),
):
    """Verify a magic link token and issue a session."""
    check_rate_limit("magic_link_verify", request, max_hits=10, window_seconds=60)

    settings = get_settings()
    origin = _public_origin(request, settings)
    try:
        payload = verify_magic_link_token(token)
    except HTTPException:
        log_auth_event(db, "magic_link_failed", provider="magic_link", request=request, success=False,
                       detail="invalid_or_expired_token")
        db.commit()
        return RedirectResponse(url=f"{origin}/login?error=invalid_magic_link")

    email = str(payload["email"]).strip().lower()
    name = payload.get("name")
    user, tenant_id = _upsert_oauth_user(db, "magic_link", None, email, name, None)
    jwt_token = create_access_token(user.id, tenant_id, db=db, request=request)
    db.commit()
    log_auth_event(db, "magic_link_used", user_id=user.id, provider="magic_link", request=request)
    return _build_session_redirect(origin, jwt_token)


# ---------------------------------------------------------------------------
# POST /api/auth/register - dev only
# ---------------------------------------------------------------------------
@router.post("/register", response_model=TokenResponse)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Production accounts require proof of email ownership and a password."""
    check_rate_limit("register", request, max_hits=10, window_seconds=60)

    settings = get_settings()
    if (settings.environment.lower() == "production" or not settings.allow_dev_login) and not payload.password:
        raise HTTPException(status_code=403, detail="Development registration is disabled in production")
    if not settings.auth_secret:
        raise HTTPException(status_code=503, detail="AUTH_SECRET not configured")

    email = payload.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Invalid email address")

    if settings.environment.lower()=="production":
        _check_allowed_email_domain(email,settings)
        _require_code(email,"register",payload.code,"")
        _require_password(payload.password)
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        raise HTTPException(status_code=409, detail="User already exists")

    pw_hash = _hash_password(payload.password) if payload.password and len(payload.password) >= 6 else None
    if payload.password is not None and len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    user = User(email=email, name=payload.name, password_hash=pw_hash, preferred_locale=payload.preferred_locale)
    db.add(user)
    db.flush()

    tenant = Tenant(name=f"{user.email}'s workspace", owner_user_id=user.id)
    db.add(tenant)
    db.flush()

    member = TenantMember(tenant_id=tenant.id, user_id=user.id, role="owner")
    db.add(member)
    db.flush()

    token = create_access_token(user.id, tenant.id, db=db, request=request)
    db.commit()
    log_auth_event(db, "login_success", user_id=user.id, provider="dev_register", request=request)
    if settings.environment.lower()=="production":
        _cookie(response, token)
        token = ""
    return TokenResponse(access_token=token, user_id=user.id, tenant_id=tenant.id)


# ---------------------------------------------------------------------------
# POST /api/auth/login - dev only
# ---------------------------------------------------------------------------
@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Authenticate by password. Passwordless development sign-in is explicitly gated."""
    check_rate_limit("dev_login", request, max_hits=10, window_seconds=60)

    settings = get_settings()
    if (settings.environment.lower() == "production" or not settings.allow_dev_login) and not payload.password:
        raise HTTPException(status_code=403, detail="Development login is disabled in production")
    if not settings.auth_secret:
        raise HTTPException(status_code=503, detail="AUTH_SECRET not configured")

    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        if settings.environment.lower()=="production":
            raise HTTPException(401,"Invalid email or password")
        log_auth_event(db, "login_failed", provider="password_login", request=request, success=False,
                       detail="user_not_found")
        db.commit()
        raise HTTPException(status_code=404, detail="User not found")

    if settings.environment.lower()=="production" or not settings.allow_dev_login:
        _check_allowed_email_domain(email,settings)
        if not user.password_hash:
            raise HTTPException(401,"Invalid email or password")
    if user.password_hash:
        if not payload.password or not _verify_password(payload.password, user.password_hash):
            log_auth_event(db, "login_failed", user_id=user.id, provider="password_login", request=request, success=False, detail="invalid_password")
            db.commit()
            raise HTTPException(status_code=401, detail="Invalid email or password")

    membership = db.scalar(select(TenantMember).where(TenantMember.user_id == user.id).limit(1))
    if not membership:
        log_auth_event(db, "login_failed", user_id=user.id, provider="dev_login", request=request, success=False,
                       detail="no_tenant")
        db.commit()
        raise HTTPException(status_code=403, detail="User has no tenant")

    token = create_access_token(user.id, membership.tenant_id, db=db, request=request)
    db.commit()
    log_auth_event(db, "login_success", user_id=user.id, provider="dev_login", request=request)
    if settings.environment.lower()=="production":
        _cookie(response, token)
        token = ""
    return TokenResponse(access_token=token, user_id=user.id, tenant_id=membership.tenant_id)


# ---------------------------------------------------------------------------
# POST /api/auth/logout - revoke current session
# ---------------------------------------------------------------------------
@router.post("/logout")
def logout(
    response: Response,
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Revoke the current JWT session and clear the session cookie."""
    jti = getattr(user, "_current_jti", None) if user else None
    if jti:
        revoke_session_by_jti(jti, db)
        log_auth_event(db, "logout", user_id=user.id if user else None, request=request,
                       detail=f"jti={jti[:8]}")
        db.commit()
    response.delete_cookie(key="session_token", path="/")
    response.delete_cookie(key="arch_account", path="/")
    return {"detail": "Logged out successfully"}


# ---------------------------------------------------------------------------
# GET /api/auth/me - current user profile
# ---------------------------------------------------------------------------
@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tenant_id = get_user_tenant_id(user)
    tenant = db.scalar(select(Tenant).where(Tenant.id == tenant_id)) if tenant_id else None
    membership = (
        db.scalar(select(TenantMember).where(TenantMember.tenant_id == tenant_id, TenantMember.user_id == user.id))
        if tenant_id else None
    )
    accounts = db.scalars(select(AuthAccount).where(AuthAccount.user_id == user.id)).all()
    installations = (
        db.scalars(select(GitHubInstallation).where(GitHubInstallation.tenant_id == tenant_id)).all()
        if tenant_id else []
    )
    # Count active sessions
    active_sessions_count = db.scalar(
        select(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        ).limit(1)
    )
    return {
        "user_id": user.id,
        "email": user.email,
        "name": user.name,
        "avatar_url": user.avatar_url,
        "preferred_locale": user.preferred_locale,
        "created_at": user.created_at.isoformat() if getattr(user, "created_at", None) else None,
        "tenant_id": tenant_id,
        "workspace_name": tenant.name if tenant else None,
        "role": membership.role if membership else "member",
        "accounts": [
            {
                "provider": a.provider,
                "provider_account_id": a.provider_account_id,
                "created_at": a.created_at.isoformat() if getattr(a, "created_at", None) else None,
            }
            for a in accounts
        ],
        "github_installations_count": len(installations),
    }


# ---------------------------------------------------------------------------
# PATCH /api/auth/me - update profile
# ---------------------------------------------------------------------------
@router.patch("/me")
def update_profile(
    payload: UpdateProfileRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_user_tenant_id(user)
    if payload.name is not None:
        user.name = payload.name.strip() or None
    if payload.email is not None:
        new_email = payload.email.strip().lower()
        if new_email and new_email != user.email:
            if get_settings().environment.lower()=="production":
                raise HTTPException(400,"Email change requires verification")
            import re
            if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", new_email):
                raise HTTPException(status_code=400, detail="Địa chỉ email không đúng định dạng.")
            existing_user = db.scalar(select(User).where(User.email == new_email, User.id != user.id))
            if existing_user:
                raise HTTPException(status_code=400, detail="Email này đã được sử dụng bởi một tài khoản khác.")
            user.email = new_email
    if payload.preferred_locale is not None and payload.preferred_locale in ("en", "vi"):
        user.preferred_locale = payload.preferred_locale
    db.commit()
    db.refresh(user)
    return {"status": "ok", "user_id": user.id, "name": user.name, "email": user.email, "preferred_locale": user.preferred_locale}


# ---------------------------------------------------------------------------
# GET /api/auth/sessions - list active sessions
# ---------------------------------------------------------------------------
@router.get("/sessions")
def list_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List all active (non-revoked, non-expired) sessions for the current user."""
    import datetime as _dt
    now = _dt.datetime.now(_dt.timezone.utc)
    sessions = db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
        ).order_by(AuthSession.issued_at.desc())
    ).all()

    current_jti = getattr(user, "_current_jti", None)
    return {
        "sessions": [
            {
                "id": s.id,
                "issued_at": s.issued_at.isoformat(),
                "expires_at": s.expires_at.isoformat(),
                "user_agent": s.user_agent,
                "ip_address": s.ip_address,
                "is_current": s.jti == current_jti,
            }
            for s in sessions
        ]
    }


# ---------------------------------------------------------------------------
# DELETE /api/auth/sessions/{session_id} - revoke a specific session
# ---------------------------------------------------------------------------
@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revoke a specific session by session ID."""
    session = db.get(AuthSession, session_id)
    if not session or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.revoked_at is not None:
        return {"status": "already_revoked"}

    import datetime as _dt
    session.revoked_at = _dt.datetime.now(_dt.timezone.utc)
    db.commit()
    log_auth_event(db, "session_revoked", user_id=user.id, request=request,
                   detail=f"session_id={session_id}")
    db.commit()
    return {"status": "revoked", "session_id": session_id}


# ---------------------------------------------------------------------------
# GET /api/auth/audit-log - recent auth events (last 50)
# ---------------------------------------------------------------------------
@router.get("/audit-log")
def audit_log(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return the 50 most recent auth events for the current user."""
    events = db.scalars(
        select(AuthAuditLog).where(AuthAuditLog.user_id == user.id)
        .order_by(AuthAuditLog.created_at.desc()).limit(50)
    ).all()
    return {
        "events": [
            {
                "id": e.id,
                "event": e.event,
                "provider": e.provider,
                "success": e.success,
                "ip_address": e.ip_address,
                "detail": e.detail,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ]
    }


# ---------------------------------------------------------------------------
# GitHub App integration endpoints
# ---------------------------------------------------------------------------

@router.get("/github/installations")
def list_installations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List GitHub App installations for user's tenant."""
    settings = get_settings()
    tenant_id = get_user_tenant_id(user)
    if not settings.github_app_id or not settings.github_app_private_key:
        return {
            "status": "CONFIGURATION_REQUIRED",
            "message": "GitHub App is not configured. Set GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY.",
            "installations": [],
        }

    installs = db.scalars(
        select(GitHubInstallation).where(GitHubInstallation.tenant_id == tenant_id)
    ).all()
    return {
        "status": "ok",
        "installations": [
            {
                "id": i.id,
                "installation_id": i.installation_id,
                "github_account": i.github_account,
                "status": i.status,
                "created_at": i.created_at,
            }
            for i in installs
        ],
    }


@router.post("/github/installations")
def register_installation(
    payload: GitHubInstallRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Link an authorized GitHub App installation to user's tenant."""
    tenant_id = get_user_tenant_id(user)
    existing = db.scalar(
        select(GitHubInstallation).where(GitHubInstallation.installation_id == payload.installation_id)
    )
    if existing:
        if existing.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Installation is already claimed by another workspace")
        existing.status = "active"
        db.commit()
        return {"status": "ok", "installation_id": existing.installation_id}

    new_inst = GitHubInstallation(
        tenant_id=tenant_id,
        installation_id=payload.installation_id,
        github_account=payload.github_account,
        status="active",
    )
    db.add(new_inst)
    db.commit()
    db.refresh(new_inst)
    return {"status": "ok", "installation_id": new_inst.installation_id}


@router.get("/github/repositories")
def list_github_repos(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List repositories accessible via GitHub App installation with read-only permissions."""
    settings = get_settings()
    if not settings.github_app_id or not settings.github_app_private_key:
        return {
            "status": "CONFIGURATION_REQUIRED",
            "message": "GitHub App is not configured. Set GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY.",
            "repositories": [],
        }
    tenant_id = get_user_tenant_id(user)
    installs = db.scalars(
        select(GitHubInstallation).where(
            GitHubInstallation.tenant_id == tenant_id,
            GitHubInstallation.status == "active",
        )
    ).all()
    if not installs:
        return {
            "status": "NO_INSTALLATION",
            "message": "No GitHub App installation linked to this workspace. Please install the GitHub App first.",
            "repositories": [],
        }

    try:
        now_ts = int(time.time())
        jwt_payload = {"iat": now_ts - 60, "exp": now_ts + (9 * 60), "iss": settings.github_app_id}
        app_jwt = jwt.encode(jwt_payload, settings.github_app_private_key, algorithm="RS256")

        all_repos = []
        with httpx.Client(timeout=10) as client:
            for inst in installs:
                token_resp = client.post(
                    f"https://api.github.com/app/installations/{inst.installation_id}/access_tokens",
                    headers={
                        "Authorization": f"Bearer {app_jwt}",
                        "Accept": "application/vnd.github+json",
                        "User-Agent": "AI-Codebase-Archaeologist",
                    },
                )
                if token_resp.status_code != 201:
                    continue
                inst_token = token_resp.json().get("token")

                repos_resp = client.get(
                    "https://api.github.com/installation/repositories",
                    headers={
                        "Authorization": f"Bearer {inst_token}",
                        "Accept": "application/vnd.github+json",
                        "User-Agent": "AI-Codebase-Archaeologist",
                    },
                )
                if repos_resp.status_code == 200:
                    for r in repos_resp.json().get("repositories", []):
                        all_repos.append(
                            {
                                "id": r["id"],
                                "name": r["name"],
                                "full_name": r["full_name"],
                                "private": r["private"],
                                "html_url": r["html_url"],
                                "clone_url": r["clone_url"],
                                "default_branch": r.get("default_branch", "main"),
                                "installation_id": inst.installation_id,
                            }
                        )
        return {"status": "ok", "repositories": all_repos}
    except Exception as exc:
        return {
            "status": "CONFIGURATION_REQUIRED",
            "message": f"GitHub App authentication error: {str(exc)}",
            "repositories": [],
        }


def _cookie(response, token):
    settings = get_settings()
    claims = jwt.decode(token, settings.auth_secret, algorithms=[ALGORITHM])
    ttl = max(0, int(claims["exp"] - time.time()))
    response.set_cookie("session_token",token,max_age=ttl,secure=True,httponly=True,samesite="lax")
    response.set_cookie("arch_account",claims["sub"],max_age=ttl,secure=True,samesite="lax")


class EmailAction(BaseModel):
    email: str
    purpose: str = "reset"
    code: str | None = None
    password: str | None = None


def _require_password(password):
    if not password or not 12 <= len(password) <= 256:
        raise HTTPException(422,"Mật khẩu cần từ 12 đến 256 ký tự.")


def _mail_code(email, purpose, version, offset=0):
    import hmac
    settings = get_settings()
    if not settings.auth_secret:
        raise HTTPException(503,"AUTH_SECRET is required")
    # Stateless, purpose-bound. Rotation of the password invalidates reset codes.
    slot = int(time.time() // 300) - offset
    msg = f"mail-v1|{slot}|{purpose}|{email}|{version}".encode()
    digest = hmac.digest(settings.auth_secret.encode(), msg, "sha256")
    return str(int.from_bytes(digest, "big") % 100000000).zfill(8)


def _require_code(email,purpose,code,version):
    if not code or not code.isascii() or not any(
        secrets.compare_digest(code,_mail_code(email,purpose,version,i)) for i in (0,1)
    ):
        raise HTTPException(400,"Mã xác nhận không hợp lệ hoặc đã hết hạn.")


def _send_code(email,code,purpose):
    import smtplib, ssl
    from email.message import EmailMessage
    cfg = get_settings()
    mail = EmailMessage()
    mail["From"], mail["To"] = cfg.smtp_from, email
    action = "đăng ký" if purpose=="register" else "đặt lại mật khẩu"
    mail["Subject"] = f"Archaeologist · Xác nhận {action}"
    mail.set_content(f"Mã {action} của bạn là {code}. Vui lòng dùng trong 5 phút. Không chia sẻ mã này.")
    context = ssl.create_default_context()
    try:
        with (smtplib.SMTP_SSL(cfg.smtp_host,cfg.smtp_port,timeout=10,context=context)
              if cfg.smtp_ssl else smtplib.SMTP(cfg.smtp_host,cfg.smtp_port,timeout=10)) as smtp:
            if not cfg.smtp_ssl:
                smtp.starttls(context=context)
            if cfg.smtp_user:
                smtp.login(cfg.smtp_user,cfg.smtp_password)
            smtp.send_message(mail)
    except (OSError,smtplib.SMTPException):
        raise HTTPException(503,"Không thể gửi thư xác nhận.") from None


@router.post("/email-code")
def email_code(payload: EmailAction, request: Request, db: Session=Depends(get_db)):
    import re
    check_rate_limit("email-code",request,max_hits=4,window_seconds=300)
    email = payload.email.lower().strip()
    cfg = get_settings()
    if payload.purpose not in ("register","reset") or not re.fullmatch(r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}",email):
        raise HTTPException(422,"Email không hợp lệ.")
    if not cfg.smtp_host or not cfg.smtp_from:
        raise HTTPException(503,"Chưa cấu hình SMTP_HOST và SMTP_FROM.")
    _check_allowed_email_domain(email,cfg)
    user = db.scalar(select(User).where(User.email==email))
    if (payload.purpose=="register" and not user) or (payload.purpose=="reset" and user):
        version = (user.id + (user.password_hash or "")) if user else ""
        _send_code(email,_mail_code(email,payload.purpose,version),payload.purpose)
    return {"status":"accepted"}


@router.post("/reset-password")
def reset_password(payload: EmailAction, request: Request, db: Session=Depends(get_db)):
    from sqlalchemy import update
    check_rate_limit("reset",request,max_hits=5,window_seconds=600)
    email = payload.email.lower().strip()
    _require_password(payload.password)
    user = db.scalar(select(User).where(User.email==email).with_for_update())
    if not user:
        raise HTTPException(400,"Mã xác nhận không hợp lệ hoặc đã hết hạn.")
    _require_code(email,"reset",payload.code,user.id+(user.password_hash or ""))
    user.password_hash = _hash_password(payload.password)
    db.execute(update(AuthSession).where(AuthSession.user_id==user.id,AuthSession.revoked_at.is_(None))
               .values(revoked_at=_dt.datetime.now(_dt.timezone.utc)))
    db.commit()
    return {"status":"reset"}
