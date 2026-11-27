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
    "ollama_keep_alive": "10m",
    "whisper_engine": "auto",
    "encoder": "auto",
    "render_concurrency": None,
    "default_template": "bold_pop",
    "default_brand_kit_id": None,
}


def ollama_url() -> str:
    return os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")


def anthropic_key() -> str:
    load_dotenv(ENV_FILE, override=True)
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def default_concurrency() -> int:
    return max(1, min(3, (os.cpu_count() or 4) // 4))


def ollama_tags():
    """Installed models from /api/tags (list of dicts) or None when the server isn't reachable."""
    try:
        import httpx
        r = httpx.get(f"{ollama_url()}/api/tags", timeout=0.7)
        return r.json().get("models", []) if r.status_code == 200 else None
    except Exception:
        return None


def ollama_up() -> bool:
    return ollama_tags() is not None


def model_matches(installed: str, wanted: str) -> bool:
    """Exact, implicit ':latest', or name-prefix match (qwen2.5:7b matches qwen2.5:7b-instruct-q4_K_M)."""
    installed, wanted = installed.lower(), wanted.lower()
    if installed == wanted or installed == wanted + ":latest" or (":" not in wanted and installed.startswith(wanted + ":")):
        return True
    return installed.startswith(wanted)


def ollama_status(model=None) -> dict:
    tags = ollama_tags()
    names = [m["name"] for m in tags] if tags is not None else []
    if not model:
        r = db.one("SELECT v FROM kv WHERE k='ollama_model'")
        model = json.loads(r["v"]) if r else DEFAULTS["ollama_model"]
    return {"up": tags is not None, "models": names, "model": model,
            "ready": tags is not None and any(model_matches(n, model) for n in names)}


def providers_available() -> list:
    out = ["basic"]
    if anthropic_key():
        out.append("claude")
    if ollama_status()["ready"]:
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
    if not out["render_concurrency"]:
        out["render_concurrency"] = default_concurrency()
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
