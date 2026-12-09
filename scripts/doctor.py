from __future__ import annotations

import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def version(cmd: list[str]) -> str:
    try:
        exe = shutil.which(cmd[0]) or cmd[0]
        return subprocess.check_output([exe, *cmd[1:]], text=True, stderr=subprocess.STDOUT, timeout=5).strip().splitlines()[0]
    except Exception:
        return "NOT FOUND"


def parse_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, _, v = s.partition("=")
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def main() -> int:
    checks = {
        "python": version([sys.executable, "--version"]),
        "git": version(["git", "--version"]),
        "node": version(["node", "--version"]),
        "npm": version(["npm", "--version"]),
        "docker": version(["docker", "--version"]),
    }
    print("AI Codebase Archaeologist - doctor")
    for name, value in checks.items():
        print(f"{name:8} {value}")

    required = [
        ROOT / ".env.example",
        ROOT / "docker-compose.yml",
        ROOT / "backend" / "app" / "main.py",
        ROOT / "parser-worker" / "worker" / "main.py",
        ROOT / "frontend" / "package.json",
    ]
    missing = [str(p.relative_to(ROOT)) for p in required if not p.exists()]
    if missing:
        print("Missing required files:")
        for m in missing:
            print(" -", m)
        return 1

    env_path = ROOT / ".env"
    if not env_path.exists():
        print(".env: MISSING (run `python scripts/configure_local.py` or `python scripts/configure_oauth.py`)")
        print("Project structure: OK")
        return 0

    print(".env: present (verify it is ignored by Git)")
    env = parse_env(env_path)
    public_url = (env.get("PUBLIC_URL") or "http://localhost:3000").rstrip("/")
    auth_secret = env.get("AUTH_SECRET", "")
    gh_id = env.get("GITHUB_CLIENT_ID") or env.get("AUTH_GITHUB_ID") or ""
    gh_sec = env.get("GITHUB_CLIENT_SECRET") or env.get("AUTH_GITHUB_SECRET") or ""
    gg_id = env.get("GOOGLE_CLIENT_ID") or env.get("AUTH_GOOGLE_ID") or ""
    gg_sec = env.get("GOOGLE_CLIENT_SECRET") or env.get("AUTH_GOOGLE_SECRET") or ""

    print("\nOAuth & Auth readiness (no secrets printed):")
    print(f"  AUTH_SECRET  : {'OK' if (auth_secret and 'change-me' not in auth_secret.lower()) else 'MISSING / PLACEHOLDER'}")
    print(f"  GitHub OAuth : {'OK' if (gh_id and gh_sec) else 'NOT CONFIGURED (run python scripts/configure_oauth.py)'}")
    print(f"  Google OAuth : {'OK' if (gg_id and gg_sec) else 'NOT CONFIGURED (run python scripts/configure_oauth.py)'}")
    print(f"  PUBLIC_URL   : {public_url}")
    print(f"  GitHub Callback URI : {public_url}/api/auth/oauth/github/callback")
    print(f"  Google Callback URI : {public_url}/api/auth/oauth/google/callback")

    if gg_id and not gg_id.endswith(".apps.googleusercontent.com"):
        print("  [WARN] GOOGLE_CLIENT_ID does not end with .apps.googleusercontent.com")
    if env.get("NEXT_PUBLIC_API_BASE_URL"):
        print("  [WARN] NEXT_PUBLIC_API_BASE_URL is set; keep it empty for same-origin Next.js /api proxy.")

    try:
        with urllib.request.urlopen(f"{public_url}/api/auth/status", timeout=3) as resp:
            status = json.loads(resp.read().decode("utf-8"))
            print(
                f"  Live API     : OK (github={status.get('github_oauth_configured')}, "
                f"google={status.get('google_oauth_configured')}, origin={status.get('public_origin')})"
            )
    except Exception:
        print("  Live API     : not running (start with `docker compose up -d --build`)")

    print("Project structure: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
