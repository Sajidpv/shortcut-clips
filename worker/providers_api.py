"""Per-provider status, config and real test requests (Round 6)."""
import json
import os
import time

from dotenv import unset_key

from . import db, paths, settings
from .pipeline import pick, providers

NOTES = {
    "basic": "No AI: audio energy and keyword rules. Always available.",
    "ollama": "Runs on this Mac. Free and private; slower.",
    "claude_api": "Paid API (ANTHROPIC_API_KEY).",
    "claude_code": "Uses your Claude plan via the Claude Code CLI; no API key. Counts toward your plan limits.",
    "openai": "Paid API (OPENAI_API_KEY). A ChatGPT Plus subscription doesn't include API access.",
    "gemini": "Free tier available: get a key from Google AI Studio.",
}
SUGGESTED = {
    "claude_api": ["claude-sonnet-5-5", "claude-haiku-4-5", "claude-opus-4-5"],
    "claude_code": ["sonnet", "opus", "haiku"],
    "openai": ["gpt-4.1-mini", "gpt-4.1", "gpt-4o-mini"],
    "gemini": ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.6-flash"],
    "ollama": ["qwen2.5:7b", "qwen2.5:3b", "llama3.1:8b", "qwen2.5:14b"],
    "basic": [],
}
KEY_ENV = {"claude_api": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY"}
FIXTURE = [
    {"s": 0.0, "e": 9.0, "text": "I quit my job last year to build a company from my garage."},
    {"s": 9.0, "e": 19.0, "text": "Nobody believed it would work, and honestly I almost gave up twice."},
    {"s": 19.0, "e": 30.0, "text": "Then one customer emailed us, and that single message changed everything."},
]


def key_of(pid: str) -> str:
    return {"claude_api": settings.anthropic_key, "openai": settings.openai_key,
            "gemini": settings.gemini_key}.get(pid, lambda: "")()


def last_test(pid):
    r = db.one("SELECT v FROM kv WHERE k=?", (f"provider_test_{pid}",))
    return json.loads(r["v"]) if r else None


def model_of(pid: str, cfg=None) -> str:
    if pid == "basic":
        return ""
    cfg = cfg or settings.get_settings()
    return cfg.get(providers.model_key(pid)) or providers.DEFAULT_MODELS[pid]


def info(pid: str, cfg=None) -> dict:
    cfg = cfg or settings.get_settings()
    lt = last_test(pid)
    needs_key = pid in KEY_ENV
    key_set = bool(key_of(pid)) if needs_key else False
    out = {"id": pid, "label": providers.LABELS[pid], "note": NOTES[pid], "needs_key": needs_key, "key_set": key_set,
           "model": model_of(pid, cfg), "models_suggested": list(SUGGESTED[pid]), "last_test": lt,
           "is_default": cfg.get("ai_provider") == pid}
    if pid == "basic":
        out.update(status="ready", detail="No setup needed")
    elif pid == "ollama":
        st = settings.ollama_status(out["model"])
        out["installed_models"] = st["models"]
        out["models_suggested"] = st["models"] + [m for m in SUGGESTED["ollama"] if m not in st["models"]]
        import shutil
        from pathlib import Path
        installed = bool(shutil.which("ollama")) or Path("/Applications/Ollama.app").exists()
        if not st["up"]:
            out.update(status="not_running" if installed else "not_installed",
                       detail="Ollama isn't running" if installed else "Ollama isn't installed")
        elif not st["ready"]:
            out.update(status="model_missing", detail=f"Model {out['model']} isn't downloaded")
        else:
            out.update(status="ready", detail=f"{out['model']} installed")
    elif pid == "claude_code":
        b = providers.find_claude_bin()
        out["version"] = providers.claude_code_version() if b else ""
        if not b:
            out.update(status="not_installed", detail="Claude Code isn't installed",
                       install_help={"npm": "npm install -g @anthropic-ai/claude-code",
                                     "url": "https://docs.claude.com/en/docs/claude-code"})
        elif lt and not lt["ok"]:
            out.update(status="error", detail=lt["error"])
        elif lt and lt["ok"]:
            out.update(status="ready", detail="Signed in")
        else:
            out.update(status="untested", detail="Installed. Run Test to check you're signed in")
    else:
        if not key_set:
            out.update(status="needs_key", detail="No API key set")
        elif lt and not lt["ok"]:
            out.update(status="error", detail=lt["error"])
        elif lt and lt["ok"]:
            out.update(status="ready", detail="Key works")
        else:
            out.update(status="untested", detail="Key set. Run Test to verify it")
    return out


def list_all() -> list:
    cfg = settings.get_settings()
    return [info(p, cfg) for p in providers.ALL]


def detail(pid: str) -> dict:
    cfg = settings.get_settings()
    o = info(pid, cfg)
    o["config"] = {"model": o["model"], "options": {"keep_alive": cfg.get("ollama_keep_alive")} if pid == "ollama" else {}}
    return o


def save_config(pid: str, body: dict) -> dict:
    upd = {}
    if body.get("model"):
        upd[providers.model_key(pid)] = str(body["model"]).strip()
    if pid in KEY_ENV and str(body.get("api_key") or "").strip():
        upd[{"claude_api": "anthropic_api_key", "openai": "openai_api_key", "gemini": "gemini_api_key"}[pid]] = \
            str(body["api_key"]).strip()
    opts = body.get("options") or {}
    if pid == "ollama" and opts.get("keep_alive"):
        upd["ollama_keep_alive"] = str(opts["keep_alive"])
    if upd:
        settings.put_settings(upd)
        db.ex("DELETE FROM kv WHERE k=?", (f"provider_test_{pid}",))  # config changed: previous test is stale
    return detail(pid)


def delete_key(pid: str) -> dict:
    env = KEY_ENV.get(pid)
    if not env:
        raise ValueError("This provider has no API key.")
    if settings.ENV_FILE.exists():
        unset_key(str(settings.ENV_FILE), env)
    os.environ.pop(env, None)
    db.ex("DELETE FROM kv WHERE k=?", (f"provider_test_{pid}",))
    return detail(pid)


def run_test(pid: str, api_key=None) -> dict:
    """Mini pick over a 3-sentence fixture through the provider's real interface; result stored as last_test."""
    cfg = settings.get_settings()
    model = model_of(pid, cfg)
    prompt = pick.build_prompt(FIXTURE, 1, 10, 30, "", "Video title: Test")
    t0 = time.time()
    sample, err = "", ""
    try:
        if pid == "basic":
            got = pick.heuristic_pick(FIXTURE, 1, 10, 30, None)
        elif pid == "ollama":
            st = settings.ollama_status(model)
            if not st["up"]:
                raise pick.PickError(f"Ollama isn't running at {settings.ollama_url()}.")
            if not st["ready"]:
                raise pick.PickError(f"Model {model} isn't downloaded. Run: ollama pull {model}")
            got = pick.ollama_json(prompt, model, settings.ollama_url(), pick.PICK_SCHEMA, 300,
                                   cfg.get("ollama_keep_alive", "10m"), 120).get("clips", [])
        elif pid == "claude_api":
            got = pick.claude_json(prompt, model, (api_key or "").strip() or settings.anthropic_key(),
                                   pick.PICK_SCHEMA, "submit_clips", 400, 60).get("clips", [])
        elif pid == "claude_code":
            got = providers.claude_code_json(prompt, pick.PICK_SCHEMA, model).get("clips", [])
        elif pid == "openai":
            got = providers.openai_json(prompt, pick.PICK_SCHEMA, model, (api_key or "").strip() or settings.openai_key(),
                                        400, 60).get("clips", [])
        elif pid == "gemini":
            got = providers.gemini_json(prompt, pick.PICK_SCHEMA, model, (api_key or "").strip() or settings.gemini_key(),
                                        400, 60).get("clips", [])
        else:
            raise ValueError(pid)
        c = got[0] if got else {}
        sample = (c.get("topic") or c.get("reason") or c.get("title") or ("ok" if got is not None else ""))[:80]
    except pick.PickError as e:
        err = str(e)
    except pick.LlmSoftError as e:
        err = str(e)
    except Exception as e:  # noqa: BLE001
        err = str(e)[:300] or e.__class__.__name__
    ok = not err
    if ok and api_key and pid in KEY_ENV:
        save_config(pid, {"api_key": api_key})  # before storing last_test (saving clears the stale one)
    res = {"ok": ok, "latency_ms": int((time.time() - t0) * 1000), "model": model, "sample": sample, "error": err}
    db.ex("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
          (f"provider_test_{pid}", json.dumps({**res, "at": time.time()})))
    if pid == "claude_code":
        from . import setup_mgr
        setup_mgr._set_status("claude_code_status", "ok" if ok else ("not_signed_in" if "signed in" in err else "error"))
    return res
