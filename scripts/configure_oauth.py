"""Safely configure GitHub & Google OAuth credentials in local .env without printing secrets."""
from __future__ import annotations
import argparse
from pathlib import Path


def update_env(env_path: Path, updates: dict[str, str]) -> None:
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        if key in updates and updates[key]:
            out.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            out.append(line)
    for key, val in updates.items():
        if key not in seen and val:
            out.append(f"{key}={val}")
    env_path.write_text("\n".join(out) + "\n", encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description="Configure GitHub and Google OAuth in .env")
    p.add_argument("--github-id", default="")
    p.add_argument("--github-secret", default="")
    p.add_argument("--google-id", default="")
    p.add_argument("--google-secret", default="")
    p.add_argument("--public-url", default="http://localhost:3000")
    args = p.parse_args()

    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        raise SystemExit(".env not found. Run `python scripts/configure_local.py` first.")

    updates = {
        "PUBLIC_URL": args.public_url.strip().rstrip("/"),
        "GITHUB_CLIENT_ID": args.github_id.strip(),
        "GITHUB_CLIENT_SECRET": args.github_secret.strip(),
        "GOOGLE_CLIENT_ID": args.google_id.strip(),
        "GOOGLE_CLIENT_SECRET": args.google_secret.strip(),
    }
    update_env(env_path, updates)
    print("Updated .env OAuth configuration. Restart backend: docker compose up -d --force-recreate backend")


if __name__ == "__main__":
    main()
