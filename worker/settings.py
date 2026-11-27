import json
import os
from pathlib import Path
from dotenv import load_dotenv, set_key
from . import db, paths

ENV_FILE = paths.ROOT / ".env"
load_dotenv(ENV_FILE)

DEFAULTS = {
    "ai_provider": None,
    "claude_model": "claude-sonnet-5-5",
    "ollama_model": "qwen2.5:7b",
    "whisper_model": "small",
    "default_template": "bold_pop",
    "default_brand_kit_id": None,
}


def ollama_url() -> str:
    return os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")


def anthropic_key() -> str:
    load_dotenv(ENV_FILE, override=True)
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def ollama_up() -> bool:
    try:
        import httpx
        return httpx.get(f"{ollama_url()}/api/tags", timeout=0.7).status_code == 200
    except Exception:
        return False


def providers_available() -> list:
    out = ["basic"]
    if anthropic_key():
        out.append("claude")
    if ollama_up():
        out.append("ollama")
    return out


def default_provider() -> str:
    """claude when a key is set, else ollama if up, else basic."""
    av = providers_available()
    return "claude" if "claude" in av else ("ollama" if "ollama" in av else "basic")


def get_settings() -> dict:
    out = dict(DEFAULTS)
    for r in db.q("SELECT k,v FROM kv"):
        if r["k"] in DEFAULTS:
            out[r["k"]] = json.loads(r["v"])
    if not out["ai_provider"]:
        out["ai_provider"] = default_provider()
    out["anthropic_key_set"] = bool(anthropic_key())
    return out


def put_settings(body: dict) -> dict:
    key = body.get("anthropic_api_key")
    if key is not None and str(key).strip():
        ENV_FILE.touch(exist_ok=True)
        set_key(str(ENV_FILE), "ANTHROPIC_API_KEY", str(key).strip())
        os.environ["ANTHROPIC_API_KEY"] = str(key).strip()
    for k in DEFAULTS:
        if k in body:
            db.ex("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                  (k, json.dumps(body[k])))
    return get_settings()
