"""Safely configure GitHub & Google OAuth credentials in local .env without printing secrets.

Supports both CLI arguments and interactive guided mode for team onboarding:
    python scripts/configure_oauth.py
    python scripts/configure_oauth.py --github-id ... --github-secret ... --google-id ... --google-secret ...
    python scripts/configure_oauth.py --check
"""
from __future__ import annotations

import argparse
import getpass
import json
import secrets
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"
ENV_EXAMPLE_PATH = ROOT / ".env.example"


def _strip_val(raw: str) -> str:
    s = (raw or "").strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        s = s[1:-1].strip()
    return s


def read_env_map(env_path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not env_path.exists():
        return data
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, _, v = s.partition("=")
        data[k.strip()] = _strip_val(v)
    return data


def ensure_env_exists() -> bool:
    """Create .env from .env.example with a secure random AUTH_SECRET if missing."""
    if ENV_PATH.exists():
        return False
    if ENV_EXAMPLE_PATH.exists():
        lines = ENV_EXAMPLE_PATH.read_text(encoding="utf-8").splitlines()
    else:
        lines = []
    defaults = {
        "AUTH_SECRET": secrets.token_urlsafe(48),
        "PUBLIC_URL": "http://localhost:3000",
        "CORS_ORIGINS": "http://localhost:3000",
        "NEXT_PUBLIC_API_BASE_URL": "",
        "NEXT_PUBLIC_API_URL": "",
        "ALLOW_DEV_LOGIN": "true",
        "ENVIRONMENT": "development",
    }
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        if key in defaults:
            out.append(f"{key}={defaults[key]}")
            seen.add(key)
        else:
            out.append(line)
    for k, v in defaults.items():
        if k not in seen:
            out.append(f"{k}={v}")
    ENV_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("[OK] Created local .env from .env.example (never commit .env to Git).")
    return True


def update_env(env_path: Path, updates: dict[str, str | None]) -> None:
    """Update keys in .env. Values of None are left untouched; empty string clears legacy aliases."""
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        if key in updates and updates[key] is not None:
            out.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            out.append(line)
    for key, val in updates.items():
        if key not in seen and val:
            out.append(f"{key}={val}")
    env_path.write_text("\n".join(out) + "\n", encoding="utf-8")


def print_summary(env_map: dict[str, str], check_live: bool = False) -> int:
    public_url = (env_map.get("PUBLIC_URL") or "http://localhost:3000").rstrip("/")
    gh_id = env_map.get("GITHUB_CLIENT_ID") or env_map.get("AUTH_GITHUB_ID") or ""
    gh_sec = env_map.get("GITHUB_CLIENT_SECRET") or env_map.get("AUTH_GITHUB_SECRET") or ""
    gg_id = env_map.get("GOOGLE_CLIENT_ID") or env_map.get("AUTH_GOOGLE_ID") or ""
    gg_sec = env_map.get("GOOGLE_CLIENT_SECRET") or env_map.get("AUTH_GOOGLE_SECRET") or ""
    auth_secret = env_map.get("AUTH_SECRET") or ""

    print("\n=== OAuth Configuration Summary (.env) ===")
    print(f"  PUBLIC_URL    : {public_url}")
    print(f"  AUTH_SECRET   : {'OK' if auth_secret and 'change-me' not in auth_secret.lower() else 'MISSING or placeholder'}")
    print(f"  GitHub OAuth  : {'CONFIGURED' if (gh_id and gh_sec) else 'MISSING'}")
    print(f"  Google OAuth  : {'CONFIGURED' if (gg_id and gg_sec) else 'MISSING'}")

    warnings: list[str] = []
    if gg_id and not gg_id.endswith(".apps.googleusercontent.com"):
        warnings.append("GOOGLE_CLIENT_ID should end with '.apps.googleusercontent.com'")
    if env_map.get("NEXT_PUBLIC_API_BASE_URL"):
        warnings.append(
            "NEXT_PUBLIC_API_BASE_URL is non-empty; leave it empty so frontend proxies /api/* through the same origin."
        )

    print("\n=== Exact Callback URLs to register ===")
    print(f"  GitHub OAuth App -> Authorization callback URL:")
    print(f"    {public_url}/api/auth/oauth/github/callback")
    print(f"  Google Cloud Console -> Authorized redirect URIs:")
    print(f"    {public_url}/api/auth/oauth/google/callback")
    print(f"  Google Cloud Console -> Authorized JavaScript origins:")
    print(f"    {public_url}")
    print("  Google Team Note: Add teammate emails under OAuth Consent Screen -> Test users, or click Publish App.")

    for w in warnings:
        print(f"  [WARN] {w}")

    if check_live:
        print(f"\n=== Live Backend Check ({public_url}/api/auth/status) ===")
        try:
            with urllib.request.urlopen(f"{public_url}/api/auth/status", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                print(f"  github_oauth_configured : {data.get('github_oauth_configured')}")
                print(f"  google_oauth_configured : {data.get('google_oauth_configured')}")
                print(f"  public_origin           : {data.get('public_origin')}")
                cb = data.get("callback_urls") or {}
                if cb:
                    print(f"  live github callback    : {cb.get('github')}")
                    print(f"  live google callback    : {cb.get('google')}")
                for w in (data.get("oauth_diagnostics") or {}).get("warnings") or []:
                    print(f"  [WARN] {w}")
        except Exception as exc:
            print(f"  [INFO] Live server not reachable at {public_url}: {exc}")

    return 0


def main() -> int:
    p = argparse.ArgumentParser(
        description="Configure GitHub and Google OAuth in local .env (interactive or CLI flags)."
    )
    p.add_argument("--github-id", default="", help="GitHub OAuth App Client ID")
    p.add_argument("--github-secret", default="", help="GitHub OAuth App Client Secret")
    p.add_argument("--google-id", default="", help="Google OAuth 2.0 Client ID")
    p.add_argument("--google-secret", default="", help="Google OAuth 2.0 Client Secret")
    p.add_argument("--public-url", default="", help="Public origin, e.g. http://localhost:3000 or https://app.example.com")
    p.add_argument("--check", action="store_true", help="Only inspect current .env and live /api/auth/status")
    args = p.parse_args()

    ensure_env_exists()
    existing = read_env_map(ENV_PATH)

    if args.check:
        return print_summary(existing, check_live=True)

    has_cli_values = any([args.github_id, args.github_secret, args.google_id, args.google_secret, args.public_url])

    gh_id = _strip_val(args.github_id)
    gh_secret = _strip_val(args.github_secret)
    gg_id = _strip_val(args.google_id)
    gg_secret = _strip_val(args.google_secret)
    public_url = _strip_val(args.public_url).rstrip("/")

    if not has_cli_values and sys.stdin.isatty():
        print("Interactive OAuth setup (press Enter to keep existing value; secrets are hidden).")
        cur_url = existing.get("PUBLIC_URL") or "http://localhost:3000"
        inp_url = _strip_val(input(f"Public URL [{cur_url}]: "))
        public_url = (inp_url or cur_url).rstrip("/")

        inp_gh_id = _strip_val(input("GitHub Client ID (Enter to skip): "))
        if inp_gh_id:
            gh_id = inp_gh_id
            gh_secret = _strip_val(getpass.getpass("GitHub Client Secret: "))

        inp_gg_id = _strip_val(input("Google Client ID (Enter to skip): "))
        if inp_gg_id:
            gg_id = inp_gg_id
            gg_secret = _strip_val(getpass.getpass("Google Client Secret: "))

    updates: dict[str, str | None] = {}

    if not existing.get("AUTH_SECRET") or "change-me" in existing.get("AUTH_SECRET", "").lower():
        updates["AUTH_SECRET"] = secrets.token_urlsafe(48)

    if public_url:
        updates["PUBLIC_URL"] = public_url
        cors_items = [x.strip() for x in (existing.get("CORS_ORIGINS") or "http://localhost:3000").split(",") if x.strip()]
        for origin in ("http://localhost:3000", public_url):
            if origin not in cors_items:
                cors_items.append(origin)
        updates["CORS_ORIGINS"] = ",".join(cors_items)

    if gh_id:
        updates["GITHUB_CLIENT_ID"] = gh_id
        updates["AUTH_GITHUB_ID"] = ""  # clear legacy alias so canonical value always wins
    if gh_secret:
        updates["GITHUB_CLIENT_SECRET"] = gh_secret
        updates["AUTH_GITHUB_SECRET"] = ""
    if gg_id:
        updates["GOOGLE_CLIENT_ID"] = gg_id
        updates["AUTH_GOOGLE_ID"] = ""
    if gg_secret:
        updates["GOOGLE_CLIENT_SECRET"] = gg_secret
        updates["AUTH_GOOGLE_SECRET"] = ""

    if updates:
        update_env(ENV_PATH, updates)
        print("[OK] Updated .env OAuth configuration.")
        print("     Restart backend to apply: docker compose up -d --force-recreate backend")
    else:
        print("[INFO] No values changed.")

    return print_summary(read_env_map(ENV_PATH), check_live=True)


if __name__ == "__main__":
    raise SystemExit(main())
