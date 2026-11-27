"""Deploy this repo to a free Hugging Face Space (Docker SDK).

  .venv/bin/python deploy/deploy_hf.py <username>/shortcut-clips [--password PW]

Auth: run `.venv/bin/hf auth login` once (or set HF_TOKEN). Secrets are only set when a value is provided:
APP_PASSWORD from --password or env APP_PASSWORD; ANTHROPIC_API_KEY from env or the local .env. Values are never printed.
"""
import argparse
import os
import sys
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent
IGNORE = [
    "data/**", ".venv/**", "**/node_modules/**", "**/.next*/**", ".git/**", ".env", ".env.*",
    "test-results/**", "**/test-results/**", "playwright-report/**", "web/e2e/screens/**",
    "**/__pycache__/**", "**/*.pyc", ".pytest_cache/**", "replica/**", "docs/**", "*.command",
]


def read_dotenv(key: str) -> str:
    f = ROOT / ".env"
    if not f.exists():
        return ""
    for line in f.read_text().splitlines():
        k, _, v = line.partition("=")
        if k.strip() == key:
            return v.strip().strip("'\"")
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("space", help="username/space-name, e.g. jane/shortcut-clips")
    ap.add_argument("--password", help="sets the APP_PASSWORD secret (or set env APP_PASSWORD)")
    a = ap.parse_args()
    if "/" not in a.space:
        sys.exit("Space id must look like username/shortcut-clips")

    api = HfApi()
    try:
        api.whoami()
    except Exception:
        sys.exit("Not logged in. Run: .venv/bin/hf auth login   (use a token with Write access)")

    api.create_repo(a.space, repo_type="space", space_sdk="docker", exist_ok=True)

    secrets = {"APP_PASSWORD": a.password or os.environ.get("APP_PASSWORD", ""),
               "ANTHROPIC_API_KEY": os.environ.get("ANTHROPIC_API_KEY") or read_dotenv("ANTHROPIC_API_KEY")}
    for k, v in secrets.items():
        if v:
            api.add_space_secret(a.space, k, v)
            print(f"Set secret {k}")
        else:
            print(f"Secret {k} not provided (set it in the Space settings if you need it)")

    api.upload_folder(repo_id=a.space, repo_type="space", folder_path=str(ROOT), ignore_patterns=IGNORE,
                      commit_message="Deploy Shortcut Clips")
    user, _, name = a.space.partition("/")
    print(f"Uploaded. The Space is now building: https://huggingface.co/spaces/{a.space}")
    print(f"Your app will be at: https://{user.lower()}-{name.lower().replace('_', '-')}.hf.space")


if __name__ == "__main__":
    main()
