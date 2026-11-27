"""Setup & dependency management: readiness checklist + background tasks (pulls, downloads, updates)."""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

from . import assets, db, paths, settings
from .pipeline import download as dl
from .pipeline import transcribe

RECOMMENDED = [
    {"name": "qwen2.5:3b", "size_gb": 1.9, "ram_gb": 8, "note": "fast, lighter quality"},
    {"name": "qwen2.5:7b", "size_gb": 4.7, "ram_gb": 16, "note": "recommended"},
    {"name": "llama3.1:8b", "size_gb": 4.9, "ram_gb": 16},
    {"name": "qwen2.5:14b", "size_gb": 9.0, "ram_gb": 32, "note": "best quality, slower"},
]
WHISPER_SIZES_MB = {"tiny": 75, "base": 145, "small": 480, "medium": 1500, "large-v3": 3100, "large-v2": 3100,
                    "turbo": 1600, "large-v3-turbo": 1600, "tiny.en": 75, "base.en": 145, "small.en": 480,
                    "medium.en": 1500, "distil-large-v3": 1500}
FACE_MODEL_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/"
                  "face_detection_yunet_2023mar.onnx")
FACE_MODEL = paths.ROOT / "worker" / "models" / "face_detection_yunet_2023mar.onnx"


# ------------------------------------------------------------------ tasks
class Task:
    def __init__(self, kind, target):
        self.id, self.kind, self.target = db.new_id(), kind, target
        self.status, self.progress, self.detail, self.error = "running", 0.0, "", ""
        self.cancel = False
        self.created = time.time()
        self._t0, self._last = time.time(), (time.time(), 0.0)

    def json(self):
        return {"id": self.id, "kind": self.kind, "target": self.target, "status": self.status,
                "progress": round(self.progress, 4), "detail": self.detail, "error": self.error}

    def set_bytes(self, done, total, label=""):
        """Update progress + 'x of y · speed · eta' detail from byte counts."""
        now = time.time()
        done = max(done, getattr(self, "_maxdone", 0))  # never go backwards (Ollama restarts stalled chunks)
        self._maxdone = done
        if total:
            self.progress = max(self.progress, min(1.0, done / total))
        dt = now - self._last[0]
        speed = None
        if dt >= 1.0:
            speed = max(0.0, (done - self._last[1]) / dt)
            self._last = (now, done)
            self._speed = speed if getattr(self, "_speed", None) is None else 0.6 * self._speed + 0.4 * speed
        sp = getattr(self, "_speed", None)
        parts = [f"{dl.fmt_bytes(done)} of {dl.fmt_bytes(total)}" if total else dl.fmt_bytes(done)]
        if sp and sp >= 20_000:
            parts.append(f"{dl.fmt_bytes(sp)}/s")
            if total and done < total:
                parts.append(f"{dl.fmt_eta((total - done) / sp)} left")
        self.detail = (label + " " if label else "") + " · ".join(parts)


_tasks: dict = {}
_lock = threading.Lock()


def start_task(kind: str, target: str, fn) -> Task:
    """One running task per kind+target: a repeated request returns the running one."""
    with _lock:
        for t in _tasks.values():
            if t.kind == kind and t.target == target and t.status == "running":
                return t
        t = Task(kind, target)
        _tasks[t.id] = t

    def run():
        try:
            fn(t)
            if t.status == "running":
                t.status = "cancelled" if t.cancel else "done"
                if t.status == "done":
                    t.progress = 1.0
        except _Cancelled:
            t.status = "cancelled"
        except Exception as e:  # noqa: BLE001
            t.status, t.error = "error", str(e)[:400] or e.__class__.__name__

    threading.Thread(target=run, daemon=True, name=f"setup-{kind}").start()
    return t


class _Cancelled(Exception):
    pass


def get_task(tid):
    return _tasks.get(tid)


def list_tasks():
    return [t.json() for t in sorted(_tasks.values(), key=lambda t: -t.created)]


def running(kind, target=None):
    for t in _tasks.values():
        if t.kind == kind and t.status == "running" and (target is None or t.target == target):
            return t
    return None


# ------------------------------------------------------------------ ollama
def ollama_installed() -> bool:
    return bool(shutil.which("ollama")) or Path("/Applications/Ollama.app").exists()


def ollama_start() -> dict:
    if settings.ollama_up():
        return {"ok": True, "detail": "Ollama is already running."}
    if not ollama_installed():
        raise RuntimeError("Ollama isn't installed. " + json.dumps(INSTALL_HELP))
    if Path("/Applications/Ollama.app").exists():
        subprocess.Popen(["open", "-a", "Ollama"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen([shutil.which("ollama"), "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    for _ in range(20):
        time.sleep(0.5)
        if settings.ollama_up():
            return {"ok": True, "detail": "Ollama started."}
    raise RuntimeError("Ollama didn't come up within 10 seconds. Open the Ollama app and try again.")


INSTALL_HELP = {"brew": "brew install ollama", "url": "https://ollama.com/download"}


def system_ram_gb() -> float:
    try:
        return round(int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) / 2**30, 1)
    except Exception:
        return 0.0


def ollama_models() -> dict:
    tags = settings.ollama_tags() or []
    return {"installed": [{"name": m["name"], "size_bytes": m.get("size", 0), "modified": m.get("modified_at", "")}
                          for m in tags],
            "recommended": RECOMMENDED, "system_ram_gb": system_ram_gb()}


def ollama_delete(name: str):
    r = httpx.request("DELETE", f"{settings.ollama_url()}/api/delete", json={"model": name}, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Ollama couldn't delete {name}: {r.text[:200]}")


def pull_job(model: str):
    def job(t: Task):
        layers = {}
        with httpx.stream("POST", f"{settings.ollama_url()}/api/pull", json={"model": model, "stream": True},
                          timeout=httpx.Timeout(30, read=None)) as r:
            if r.status_code >= 400:
                raise RuntimeError(f"Ollama refused the pull ({r.status_code}).")
            for line in r.iter_lines():
                if t.cancel:
                    raise _Cancelled()
                if not line:
                    continue
                m = json.loads(line)
                if m.get("error"):
                    raise RuntimeError(m["error"])
                if m.get("total"):
                    layers[m.get("digest", "?")] = (m.get("completed", 0), m["total"])
                    done = sum(v[0] for v in layers.values())
                    total = sum(v[1] for v in layers.values())
                    t.set_bytes(done, total)
                elif m.get("status"):
                    t.detail = m["status"]
                if m.get("status") == "success":
                    return
    return job


# ------------------------------------------------------------------ whisper
def whisper_repo(name: str, engine: str) -> str:
    if engine == "mlx":
        return transcribe.MLX_REPOS[name]
    from faster_whisper.utils import _MODELS
    return _MODELS.get(name) or _MODELS.get(transcribe.FASTER_NAMES.get(name, name)) or f"Systran/faster-whisper-{name}"


def _hf_cached(repo: str) -> bool:
    roots = [Path.home() / ".cache/huggingface/hub"]
    if os.environ.get("HF_HOME"):
        roots.insert(0, Path(os.environ["HF_HOME"]) / "hub")
    d = "models--" + repo.replace("/", "--")
    for r in roots:
        snaps = r / d / "snapshots"
        if snaps.exists() and any(snaps.glob("*/*")):
            # a complete download has no *.incomplete blobs
            if not list((r / d / "blobs").glob("*.incomplete")):
                return True
    return False


def whisper_models() -> list:
    out = []
    for eng in transcribe.engines_available():
        for name in transcribe.MODELS:
            if eng == "mlx" and name not in transcribe.MLX_REPOS:
                continue
            repo = whisper_repo(name, eng)
            out.append({"name": name, "engine": eng, "size_mb": WHISPER_SIZES_MB.get(name, 0),
                        "downloaded": _hf_cached(repo)})
    return out


def whisper_job(name: str, engine: str):
    def job(t: Task):
        from huggingface_hub import snapshot_download
        from tqdm.auto import tqdm
        repo = whisper_repo(name, engine)
        bars = {}

        class Hook(tqdm):
            def __init__(self, *a, **k):
                k.pop("name", None)
                super().__init__(*a, **{**k, "disable": False})
                bars[id(self)] = self

            def update(self, n=1):
                r = super().update(n)
                if t.cancel:
                    raise _Cancelled()
                byte_bars = [b for b in bars.values() if getattr(b, "unit", "") == "B" and b.total]
                if byte_bars:
                    t.set_bytes(sum(b.n for b in byte_bars), sum(b.total for b in byte_bars))
                return r

        snapshot_download(repo, tqdm_class=Hook)
    return job


# ------------------------------------------------------------------ others
def ytdlp_version() -> str:
    try:
        from importlib.metadata import version
        return version("yt-dlp")
    except Exception:
        return ""


def ytdlp_update_job(t: Task):
    t.detail = "Updating yt-dlp…"
    r = subprocess.run([str(paths.PY), "-m", "pip", "install", "-U", "yt-dlp"], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-300:] or "pip failed")
    for m in [m for m in sys.modules if m == "yt_dlp" or m.startswith("yt_dlp.")]:
        del sys.modules[m]  # next download imports the new version
    v = subprocess.run([str(paths.PY), "-c", "from importlib.metadata import version;print(version('yt-dlp'))"],
                       capture_output=True, text=True).stdout.strip()
    t.detail = f"yt-dlp {v}"


def face_model_job(t: Task):
    FACE_MODEL.parent.mkdir(parents=True, exist_ok=True)
    tmp = FACE_MODEL.with_suffix(".part")
    with httpx.stream("GET", FACE_MODEL_URL, follow_redirects=True, timeout=60) as r:
        r.raise_for_status()
        total, done = int(r.headers.get("content-length", 0)), 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_bytes(65536):
                if t.cancel:
                    raise _Cancelled()
                f.write(chunk)
                done += len(chunk)
                t.set_bytes(done, total)
    if tmp.stat().st_size < 100_000:
        tmp.unlink()
        raise RuntimeError("Downloaded face model looks incomplete.")
    tmp.rename(FACE_MODEL)


def music_job(t: Task):
    t.detail = "Generating loops…"
    assets.ensure_bundled_music()


def create_task(body: dict) -> Task:
    kind = body.get("kind")
    if kind == "ollama_pull":
        m = (body.get("model") or "").strip()
        if not m:
            raise ValueError("model is required")
        if not settings.ollama_up():
            raise ValueError("Ollama isn't running. Start it first.")
        return start_task(kind, m, pull_job(m))
    if kind == "whisper_download":
        name = body.get("model") or settings.get_settings()["whisper_model"]
        if name not in transcribe.MODELS:
            raise ValueError("Unknown whisper model.")
        eng = transcribe.resolve_engine(body.get("engine", "auto"), name)
        return start_task(kind, f"{name}:{eng}", whisper_job(name, eng))
    if kind == "ytdlp_update":
        return start_task(kind, "yt-dlp", ytdlp_update_job)
    if kind == "face_model_download":
        return start_task(kind, "yunet", face_model_job)
    if kind == "music_generate":
        return start_task(kind, "music", music_job)
    raise ValueError(f"Unknown task kind '{kind}'.")


# ------------------------------------------------------------------ claude
def claude_test(api_key=None) -> dict:
    cfg = settings.get_settings()
    key = (api_key or "").strip() or settings.anthropic_key()
    if not key:
        return {"ok": False, "model": cfg["claude_model"], "error": "No API key set."}
    try:
        import anthropic
        anthropic.Anthropic(api_key=key).messages.create(model=cfg["claude_model"], max_tokens=5,
                                                         messages=[{"role": "user", "content": "Reply with: ok"}])
    except Exception as e:  # noqa: BLE001
        db.ex("INSERT INTO kv(k,v) VALUES('claude_status','\"invalid\"') ON CONFLICT(k) DO UPDATE SET v=excluded.v")
        return {"ok": False, "model": cfg["claude_model"], "error": str(e)[:300]}
    if api_key and api_key.strip():
        settings.put_settings({"anthropic_api_key": api_key.strip()})
    db.ex("INSERT INTO kv(k,v) VALUES('claude_status','\"ok\"') ON CONFLICT(k) DO UPDATE SET v=excluded.v")
    return {"ok": True, "model": cfg["claude_model"], "error": ""}


# ------------------------------------------------------------------ other providers
CLAUDE_CODE_HELP = {"npm": "npm install -g @anthropic-ai/claude-code", "url": "https://docs.claude.com/en/docs/claude-code"}


def _set_status(key, val):
    db.ex("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (key, json.dumps(val)))


def provider_test(provider: str, api_key=None) -> dict:
    """One tiny real request. Valid keys are saved to .env. Returns {ok, model, error}."""
    from .pipeline import pick, providers
    cfg = settings.get_settings()
    model = cfg.get(providers.model_key(provider)) or providers.DEFAULT_MODELS[provider]
    try:
        if provider == "claude_code":
            if not providers.find_claude_bin():
                return {"ok": False, "model": model, "error": "Claude Code isn't installed.", "install_help": CLAUDE_CODE_HELP}
            providers.claude_code_run("Reply with: OK", None, model, timeout=90)
            _set_status("claude_code_status", "ok")
            return {"ok": True, "model": model, "error": "", "version": providers.claude_code_version()}
        key = (api_key or "").strip() or (settings.openai_key() if provider == "openai" else settings.gemini_key())
        if not key:
            return {"ok": False, "model": model, "error": "No API key set."}
        if provider == "openai":
            import openai
            openai.OpenAI(api_key=key, timeout=30).chat.completions.create(
                model=model, max_completion_tokens=5, messages=[{"role": "user", "content": "Reply with: ok"}])
            if api_key:
                settings.put_settings({"openai_api_key": api_key})
        elif provider == "gemini":
            from google import genai
            genai.Client(api_key=key).models.generate_content(model=model, contents="Reply with: ok")
            if api_key:
                settings.put_settings({"gemini_api_key": api_key})
        else:
            raise ValueError(provider)
        return {"ok": True, "model": model, "error": ""}
    except pick.PickError as e:
        if provider == "claude_code" and "signed in" in str(e):
            _set_status("claude_code_status", "not_signed_in")
        return {"ok": False, "model": model, "error": str(e)}
    except pick.LlmSoftError as e:
        return {"ok": False, "model": model, "error": str(e)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "model": model, "error": str(e)[:300]}


# ------------------------------------------------------------------ checklist
def ffmpeg_version() -> str:
    try:
        out = subprocess.run([paths.FFMPEG, "-version"], capture_output=True, text=True, timeout=10).stdout
        return out.split()[2]
    except Exception:
        return ""


def checklist(env: dict | None = None) -> dict:
    """env lets tests inject states: ffmpeg_ver, ytdlp_ver, whisper_ok, face_ok, key_set, claude_invalid,
    ollama{installed,up,models,model}, music_ok."""
    env = env or {}
    cfg = settings.get_settings()
    items = []

    fv = env["ffmpeg_ver"] if "ffmpeg_ver" in env else ffmpeg_version()
    items.append({"id": "ffmpeg", "label": "Video engine (ffmpeg)", "status": "ok" if fv else "missing",
                  "detail": fv, "actions": [], **({} if fv else {"install_help": {"brew": "brew install ffmpeg"}})})

    yv = env["ytdlp_ver"] if "ytdlp_ver" in env else ytdlp_version()
    outdated = False
    try:
        y, m, d = (int(x) for x in yv.split(".")[:3])
        import datetime
        outdated = (datetime.date.today() - datetime.date(y, m, d)).days > 120
    except Exception:
        pass
    t = running("ytdlp_update")
    items.append({"id": "ytdlp", "label": "YouTube downloader", "status": "downloading" if t else
                  ("outdated" if outdated else "ok"), "detail": yv, "actions": ["update"],
                  **({"progress": t.progress} if t else {})})

    eng = transcribe.resolve_engine(cfg["whisper_engine"], cfg["whisper_model"])
    wmodel = cfg["whisper_model"]
    wok = env["whisper_ok"] if "whisper_ok" in env else _hf_cached(whisper_repo(wmodel, eng))
    wt = running("whisper_download")
    items.append({"id": "whisper", "label": "Speech-to-text model",
                  "status": "downloading" if wt else ("ok" if wok else "missing"),
                  "detail": f"{wmodel} ({eng})" + ("" if wok else " · downloads on first use"),
                  "actions": ["download"], **({"progress": wt.progress, "task_id": wt.id} if wt else {})})

    fok = env["face_ok"] if "face_ok" in env else FACE_MODEL.exists()
    ft = running("face_model_download")
    items.append({"id": "face_model", "label": "Face detection model",
                  "status": "downloading" if ft else ("ok" if fok else "missing"), "detail": "YuNet",
                  "actions": [] if fok else ["download"], **({"progress": ft.progress, "task_id": ft.id} if ft else {})})

    key_set = env["key_set"] if "key_set" in env else bool(settings.anthropic_key())
    invalid = env["claude_invalid"] if "claude_invalid" in env else _kv("claude_status") == "invalid"
    items.append({"id": "claude", "label": "Claude API",
                  "status": "missing" if not key_set else ("invalid" if invalid else "ok"),
                  "detail": "key set" if key_set else "no key", "actions": ["set_key", "test"]})

    oe = env.get("ollama")
    if oe is None:
        st = settings.ollama_status()
        oe = {"installed": ollama_installed(), "up": st["up"], "models": st["models"], "model": st["model"]}
    model = oe["model"]
    ready = oe["up"] and any(settings.model_matches(n, model) for n in oe["models"])
    ot = running("ollama_pull")
    if not oe["installed"] and not oe["up"]:
        ost, acts = "not_installed", ["install_help"]
    elif not oe["up"]:
        ost, acts = "not_running", ["start"]
    elif ot:
        ost, acts = "downloading", []
    elif not ready:
        ost, acts = "model_missing", ["pull"]
    else:
        ost, acts = "ok", []
    oi = {"id": "ollama", "label": "Ollama (local AI)", "status": ost, "detail": model, "actions": acts}
    if ost == "not_installed":
        oi["install_help"] = INSTALL_HELP
    if ot:
        oi.update(progress=ot.progress, task_id=ot.id, task_detail=ot.detail)
    items.append(oi)

    from .pipeline import providers
    cc = env["claude_code"] if "claude_code" in env else {
        "bin": providers.find_claude_bin(), "status": settings.claude_code_status(),
        "version": providers.claude_code_version() if providers.find_claude_bin() else ""}
    if not cc["bin"]:
        cci = {"id": "claude_code", "label": providers.LABELS["claude_code"], "status": "not_installed", "detail": "",
               "actions": ["install_help"], "install_help": CLAUDE_CODE_HELP}
    elif cc["status"] == "not_signed_in":
        cci = {"id": "claude_code", "label": providers.LABELS["claude_code"], "status": "not_signed_in",
               "detail": cc["version"] + " · run `claude` once in Terminal to sign in", "actions": ["test"]}
    else:
        cci = {"id": "claude_code", "label": providers.LABELS["claude_code"], "status": "ok",
               "detail": cc["version"] + (" · signed in" if cc["status"] == "ok" else " · use Test to check sign-in"),
               "actions": ["test"], "note": "Uses your Claude plan's usage limits."}
    items.append(cci)
    ok_key = env["openai_key"] if "openai_key" in env else bool(settings.openai_key())
    items.append({"id": "openai", "label": providers.LABELS["openai"], "status": "ok" if ok_key else "missing",
                  "detail": "key set" if ok_key else "no key", "actions": ["set_key", "test"],
                  "note": "A ChatGPT Plus subscription doesn't include API access."})
    gk = env["gemini_key"] if "gemini_key" in env else bool(settings.gemini_key())
    items.append({"id": "gemini", "label": providers.LABELS["gemini"], "status": "ok" if gk else "missing",
                  "detail": "key set" if gk else "no key", "actions": ["set_key", "test"],
                  "note": "A free key is available from Google AI Studio."})

    mok = env["music_ok"] if "music_ok" in env else bool(db.one("SELECT id FROM assets WHERE kind='music' LIMIT 1"))
    items.append({"id": "music", "label": "Bundled music", "status": "ok" if mok else "missing",
                  "detail": "", "actions": [] if mok else ["generate"]})

    ready_providers = ["basic"] + (["claude_api", "claude"] if key_set and not invalid else []) \
        + (["claude_code"] if cci["status"] == "ok" else []) + (["openai"] if ok_key else []) \
        + (["gemini"] if gk else []) + (["ollama"] if ready else [])
    return {"items": items, "ready_providers": ready_providers,
            "can_start": bool(fv) and bool(ready_providers)}


def _kv(k):
    r = db.one("SELECT v FROM kv WHERE k=?", (k,))
    return json.loads(r["v"]) if r else None
