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
    "claude_code_model": "sonnet",
    "openai_model": "gpt-4.1-mini",
    "gemini_model": "gemini-3.5-flash",
    "whisper_model": os.environ.get("SC_WHISPER_MODEL", "small"),
    "ollama_keep_alive": "10m",
    "whisper_engine": "auto",
    "encoder": "auto",
    "render_concurrency": None,
    "default_template": "bold_pop",
    "default_brand_kit_id": None,
}


def ollama_url() -> str:
    return os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")


def openai_key() -> str:
    load_dotenv(ENV_FILE, override=True)
    return os.environ.get("OPENAI_API_KEY", "").strip()


def gemini_key() -> str:
    load_dotenv(ENV_FILE, override=True)
    return os.environ.get("GEMINI_API_KEY", "").strip()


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


def claude_code_status():
    r = db.one("SELECT v FROM kv WHERE k='claude_code_status'")
    return json.loads(r["v"]) if r else None


def providers_available() -> list:
    from .pipeline import providers
    out = ["basic"]
    if anthropic_key():
        out += ["claude_api", "claude"]  # "claude" = legacy alias of claude_api
    if providers.find_claude_bin() and claude_code_status() != "not_signed_in":
        out.append("claude_code")
    if openai_key():
        out.append("openai")
    if gemini_key():
        out.append("gemini")
    if ollama_status()["ready"]:
        out.append("ollama")
    return out


def default_provider() -> str:
    """claude when a key is set, else ollama if up, else basic."""
    av = providers_available()
    for p in ("claude_api", "openai", "gemini", "ollama"):  # claude_code is opt-in: it spends the user's plan quota
        if p in av:
            return p
    return "basic"


def get_settings() -> dict:
    out = dict(DEFAULTS)
    for r in db.q("SELECT k,v FROM kv"):
        if r["k"] in DEFAULTS:
            out[r["k"]] = json.loads(r["v"])
    # Google retired the Gemini 1.x/2.x models for new users: move saved settings to the current default.
    if str(out.get("gemini_model") or "").startswith(("gemini-1", "gemini-2")):
        out["gemini_model"] = DEFAULTS["gemini_model"]
    if not out["render_concurrency"]:
        out["render_concurrency"] = default_concurrency()
    if not out["ai_provider"]:
        out["ai_provider"] = default_provider()
    out["anthropic_key_set"] = out["claude_api_key_set"] = bool(anthropic_key())
    out["openai_key_set"] = bool(openai_key())
    out["gemini_key_set"] = bool(gemini_key())
    out["ai_provider"] = {"claude": "claude_api"}.get(out["ai_provider"], out["ai_provider"])
    return out


def put_settings(body: dict) -> dict:
    for field, env in (("anthropic_api_key", "ANTHROPIC_API_KEY"), ("claude_api_api_key", "ANTHROPIC_API_KEY"),
                       ("openai_api_key", "OPENAI_API_KEY"), ("gemini_api_key", "GEMINI_API_KEY")):
        key = body.get(field)
        if key is not None and str(key).strip():
            ENV_FILE.touch(exist_ok=True)
            set_key(str(ENV_FILE), env, str(key).strip())
            os.environ[env] = str(key).strip()
    for k in DEFAULTS:
        if k in body:
            db.ex("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                  (k, json.dumps(body[k])))
    return get_settings()
