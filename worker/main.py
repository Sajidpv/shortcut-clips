"""FastAPI app: uvicorn worker.main:app --port 8787"""
import asyncio
import base64
import binascii
import io
import json
import os
import re
import shutil
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from PIL import Image

from . import assets, db, jobs, paths, settings
from .pipeline import download as dl
from .pipeline import overlay, pick, transcribe
from .pipeline import providers as providers_mod
from .pipeline import render as render_mod
from .pipeline import seo as seomod
from .pipeline import captions as capmod
from .spec import deep_merge, get_template, load_templates


@asynccontextmanager
async def lifespan(app):
    paths.ensure_dirs()
    from .pipeline import download as _dl
    _dl.write_cookies_from_env()
    db.init()
    jobs.repair_clip_titles()
    jobs.backfill_originals()
    assets.ensure_bundled_music()
    jobs.start()
    yield


app = FastAPI(title="Shortcut Clips worker", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(RequestValidationError)
async def _validation(request, exc):
    msgs = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e["loc"] if x != "body")
        msgs.append(f"{loc}: {e['msg']}" if loc else e["msg"])
    return JSONResponse({"detail": "; ".join(msgs)}, status_code=422)


class ApiError(Exception):
    def __init__(self, status, msg, error_code=None, fix=None):
        self.status, self.msg, self.error_code, self.fix = status, msg, error_code, fix


@app.exception_handler(ApiError)
async def _api_error(request, exc):
    body = {"detail": exc.msg}
    if exc.error_code:
        body["error_code"] = exc.error_code
    if exc.fix:
        body["fix"] = exc.fix
    return JSONResponse(body, status_code=exc.status)


def err(code, msg, error_code=None, fix=None):
    if error_code or fix:
        raise ApiError(code, msg, error_code, fix)
    raise HTTPException(code, msg)


def check_provider(prov: str):
    """Preflight: raise a 400 with error_code + fix hint when the provider can't run."""
    prov = providers_mod.canon(prov)
    if prov not in providers_mod.ALL:
        err(400, f"Unknown AI provider '{prov}'.")
    if prov == "claude_api" and not settings.anthropic_key():
        err(400, "No Anthropic API key set. Add ANTHROPIC_API_KEY in Settings, or choose Basic (no AI).",
            "provider_not_ready", {"item": "claude", "action": "set_key"})
    if prov == "openai" and not settings.openai_key():
        err(400, "No OpenAI API key set. Add OPENAI_API_KEY in Settings, or choose Basic (no AI).",
            "provider_not_ready", {"item": "openai", "action": "set_key"})
    if prov == "gemini" and not settings.gemini_key():
        err(400, "No Gemini API key set. Add GEMINI_API_KEY in Settings (free key from Google AI Studio), or choose "
                 "Basic (no AI).", "provider_not_ready", {"item": "gemini", "action": "set_key"})
    if prov == "claude_code":
        if not providers_mod.find_claude_bin():
            err(400, "Claude Code isn't installed. Install it with: npm install -g @anthropic-ai/claude-code, or "
                     "choose another provider.", "provider_not_ready", {"item": "claude_code", "action": "install_help"})
        if settings.claude_code_status() == "not_signed_in":
            err(400, "Claude Code isn't signed in. Run `claude` once in Terminal to sign in.", "provider_not_ready",
                {"item": "claude_code", "action": "sign_in"})
    if prov == "ollama":
        st = settings.ollama_status()
        if not st["up"]:
            installed = shutil.which("ollama") or Path("/Applications/Ollama.app").exists()
            err(400, f"Ollama is not running at {settings.ollama_url()}. Start Ollama, or use Basic (no AI)."
                if installed else "Ollama isn't installed. Install it from https://ollama.com/download, or use Basic (no AI).",
                "provider_not_ready", {"item": "ollama", "action": "start" if installed else "install_help"})
        if not st["ready"]:
            m = st["model"]
            err(400, f"Ollama is running but the model {m} isn't downloaded. Run: ollama pull {m}, or pick a model "
                     f"you have in Settings, or use Basic.", "model_missing",
                {"item": "ollama", "action": "pull", "model": m, "installed": st["models"]})


# ------------------------------------------------------------------ health / settings
def whisper_models():
    out = []
    for base in (Path.home() / ".cache/huggingface/hub", Path(os.environ.get("HF_HOME", "/nonexistent")) / "hub"):
        if base.exists():
            for p in base.glob("models--*faster-whisper-*"):
                out.append(p.name.split("faster-whisper-")[-1])
            for p in base.glob("models--mlx-community--whisper-*"):
                out.append(p.name.split("whisper-")[-1].removesuffix("-mlx") + " (mlx)")
    return sorted(set(out))


@app.get("/health")
def health():
    av = settings.providers_available()
    ost = settings.ollama_status()
    up = ost["up"]
    return {"whisper_engines_available": transcribe.engines_available(),
            "encoders_available": render_mod.encoders_available(), "providers_available": av, "provider_labels": providers_mod.LABELS, "ok": True, "ffmpeg": Path(paths.FFMPEG).exists(), "whisper_models": whisper_models(),
            "ollama_up": up, "ollama_models": ost["models"], "ollama_model_ready": ost["ready"], "anthropic_key_set": bool(settings.anthropic_key())}


@app.get("/settings")
def get_settings():
    return settings.get_settings()


@app.put("/settings")
def put_settings(body: dict):
    if body.get("ai_provider") not in (None, *providers_mod.ALL, "claude"):
        err(400, "ai_provider must be one of: " + ", ".join(providers_mod.ALL) + ".")
    if body.get("whisper_model") not in (None, *transcribe.MODELS):
        err(400, "Unknown whisper model.")
    if body.get("whisper_engine") not in (None, "auto", "mlx", "faster"):
        err(400, "whisper_engine must be auto, mlx or faster.")
    if body.get("encoder") not in (None, "auto", "videotoolbox", "x264"):
        err(400, "encoder must be auto, videotoolbox or x264.")
    for mk in ("claude_code_model", "openai_model", "gemini_model", "claude_model", "ollama_model"):
        if mk in body and not (isinstance(body[mk], str) and body[mk].strip()):
            err(400, f"{mk} must be a non-empty string.")
    ka = body.get("ollama_keep_alive")
    if ka is not None and not re.fullmatch(r"-?\d+(s|m|h)?", str(ka)):
        err(400, "ollama_keep_alive must look like 10m, 300s or 1h.")
    rc = body.get("render_concurrency")
    if rc is not None and (not isinstance(rc, int) or not 1 <= rc <= 8):
        err(400, "render_concurrency must be an integer 1-8.")
    return settings.put_settings(body)


@app.get("/templates")
def templates():
    return [{"id": t["id"], "name": t["name"], "preview_text": t["preview_text"], "spec": t["spec"],
             **({"hook": t["hook"]} if t.get("hook") else {})} for t in load_templates()]


@app.get("/fonts")
def fonts():
    return overlay.list_fonts()


# ------------------------------------------------------------------ projects
def _timing(p):
    """elapsed_s / eta_s from the measured progress rate (eta only while running and past the first few %)."""
    import time
    st = p.get("started_at")
    if not st:
        return {"elapsed_s": 0, "eta_s": None}
    end = p.get("finished_at") or time.time()
    el = max(0.0, end - st)
    prog = p.get("progress") or 0.0
    running = p["status"] not in ("ready", "error", "cancelled", "queued")
    eta = round(el * (1 - prog) / prog) if running and prog > 0.03 and el > 2 else None
    return {"elapsed_s": round(el, 1), "eta_s": eta}


def project_json(p):
    n = db.one("SELECT COUNT(*) c FROM clips WHERE project_id=?", (p["id"],))["c"]
    options = json.loads(p.get("options") or "{}")
    return {"id": p["id"], "youtube_url": p["youtube_url"], "title": p["title"], "thumbnail_url": p["thumbnail_url"],
            "duration_s": p["duration_s"], "status": p["status"], "step": p["step"], "progress": p["progress"],
            "error": p["error"], "error_code": p.get("error_code", ""), "created_at": p["created_at"], "clip_count": n,
            "output_mode": options.get("output_mode", "clips"), "mashup_url": p.get("mashup_url") or None,
            "mashup_segments": p.get("mashup_segments", 0), "split_parts": json.loads(p.get("split_parts") or "[]"),
            "split_count": options.get("max_clips", 0),
            "tasks": json.loads(p.get("tasks") or "[]"), "ai_provider": p.get("ai_provider", ""),
            "ai_model": p.get("ai_model", ""), **_timing(p)}


def get_project(pid):
    p = db.one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        err(404, "Project not found.")
    return p


@app.post("/projects")
def create_project(body: dict):
    url = (body.get("url") or "").strip()
    if not dl.valid_url(url):
        err(400, "That does not look like a supported public video platform URL.")
    cl = body.get("clip_length", "auto")
    if cl not in ("15-30", "30-60", "60-90", "auto"):
        err(400, "clip_length must be 15-30, 30-60, 60-90 or auto.")
    mc = body.get("max_clips", 5)
    if not isinstance(mc, int) or not 1 <= mc <= 20:
        err(400, "max_clips must be between 1 and 20.")
    output_mode = body.get("output_mode", "clips")
    if output_mode not in ("clips", "mashup", "split"):
        err(400, "output_mode must be clips, mashup or split.")
    prov = body.get("ai_provider")
    if prov not in (None, *providers_mod.ALL, "claude"):
        err(400, "ai_provider must be one of: " + ", ".join(providers_mod.ALL) + ".")
    if output_mode != "split":
        check_provider(prov or settings.get_settings()["ai_provider"])
    pid = db.new_id()
    opts = {"clip_length": cl, "max_clips": mc, "language": body.get("language", "auto"),
            "ai_provider": prov, "output_mode": output_mode}
    db.insert("projects", id=pid, youtube_url=url, status="queued", step="Queued", options=opts, created_at=db.now())
    jobs.project_q.put(pid)
    return project_json(get_project(pid))


@app.get("/projects")
def list_projects():
    return [project_json(p) for p in db.q("SELECT * FROM projects ORDER BY created_at DESC")]


@app.get("/projects/{pid}")
def project(pid: str):
    return project_json(get_project(pid))


async def sse(getter, terminal):
    """Polls every 0.5 s; emits on change and at least once per second (heartbeat with fresh elapsed/eta)."""
    import time
    last, last_t = None, 0.0
    while True:
        try:
            cur = getter()
        except Exception:
            break
        s = json.dumps(cur)
        now = time.time()
        if s != last or now - last_t >= 1.0:
            yield f"data: {s}\n\n"
            last, last_t = s, now
        if cur["status"] in terminal:
            break
        await asyncio.sleep(0.5)


SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


@app.get("/projects/{pid}/events")
def project_events(pid: str):
    get_project(pid)
    return StreamingResponse(sse(lambda: project_json(get_project(pid)), {"ready", "error", "cancelled"}),
                             media_type="text/event-stream", headers=SSE_HEADERS)


@app.post("/projects/{pid}/cancel")
def cancel_project(pid: str):
    p = get_project(pid)
    if p["status"] in ("ready", "error", "cancelled"):
        return project_json(p)
    db.update("projects", pid, cancel=1)
    if p["status"] == "queued":
        db.update("projects", pid, status="cancelled", step="Cancelled")
    return project_json(get_project(pid))


@app.post("/projects/{pid}/retry")
def retry_project(pid: str, body: dict | None = None):
    p = get_project(pid)
    prov = (body or {}).get("ai_provider")
    if prov is not None:
        if prov not in (*providers_mod.ALL, "claude"):
            err(400, "ai_provider must be one of: " + ", ".join(providers_mod.ALL) + ".")
        check_provider(prov)
        o = json.loads(p["options"])
        o["ai_provider"] = prov
        db.update("projects", pid, options=o)
    if p["status"] not in ("error", "cancelled", "ready"):
        err(409, "Project is still running.")
    db.update("projects", pid, status="queued", step="Queued", progress=0, error="", error_code="", cancel=0,
              mashup_url="", mashup_segments=0, split_parts=[])
    jobs.project_q.put(pid)
    return project_json(get_project(pid))


@app.post("/projects/{pid}/repick")
def repick_project(pid: str, body: dict):
    p = get_project(pid)
    if p["status"] not in ("error", "cancelled", "ready"):
        err(409, "Project is still running.")
    prov = providers_mod.canon(body.get("ai_provider"))
    if not prov:
        err(400, "ai_provider is required.")
    check_provider(prov)
    o = json.loads(p["options"])
    o["ai_provider"] = prov
    if body.get("clip_length") is not None:
        if body["clip_length"] not in ("15-30", "30-60", "60-90", "auto"):
            err(400, "clip_length must be 15-30, 30-60, 60-90 or auto.")
        o["clip_length"] = body["clip_length"]
    if body.get("max_clips") is not None:
        mc = body["max_clips"]
        if not isinstance(mc, int) or not 1 <= mc <= 20:
            err(400, "max_clips must be between 1 and 20.")
        o["max_clips"] = mc
    db.update("projects", pid, options=o, status="queued", step="Queued", progress=0, error="", error_code="",
              cancel=0, tasks=[])
    jobs.project_q.put(pid)
    return project_json(get_project(pid))


@app.delete("/projects/{pid}")
def delete_project(pid: str):
    get_project(pid)
    db.update("projects", pid, cancel=1)
    for c in db.q("SELECT id FROM clips WHERE project_id=?", (pid,)):
        delete_clip_files(c["id"])
    db.ex("DELETE FROM clips WHERE project_id=?", (pid,))
    db.ex("DELETE FROM projects WHERE id=?", (pid,))
    shutil.rmtree(paths.DATA / "projects" / pid, ignore_errors=True)
    (paths.DATA / "thumbs" / f"p_{pid}.jpg").unlink(missing_ok=True)
    return {"ok": True}


def delete_clip_files(cid):
    for r in db.q("SELECT id FROM renders WHERE clip_id=?", (cid,)):
        for ext in ("mp4", "srt"):
            (paths.DATA / "renders" / f"{r['id']}.{ext}").unlink(missing_ok=True)
    db.ex("DELETE FROM renders WHERE clip_id=?", (cid,))
    (paths.DATA / "thumbs" / f"{cid}.jpg").unlink(missing_ok=True)
    shutil.rmtree(paths.DATA / "thumbs" / f"{cid}-suggestions", ignore_errors=True)


@app.get("/projects/{pid}/transcript")
def transcript(pid: str):
    get_project(pid)
    f = paths.DATA / "projects" / pid / "transcript.json"
    if not f.exists():
        err(404, "Transcript is not ready yet.")
    j = transcribe.load(f)
    return {"language": j["language"], "words": j["words"]}


# ------------------------------------------------------------------ clips
def clip_json(c, with_spec=False):
    out = {"id": c["id"], "project_id": c["project_id"], "start_s": c["start_s"], "end_s": c["end_s"],
           "title": c["title"], "hook": c["hook"], "score": c["score"], "reason": c["reason"],
           "hashtags": json.loads(c["hashtags"] or "[]"), "description": c["description"],
           "thumbnail_url": c["thumbnail_url"], "seo": json.loads(c.get("seo") or "{}") or None,
           "original": json.loads(c.get("original") or "{}") or None}
    if with_spec:
        out["edit_spec"] = jobs.merged_spec(c)
    return out


def get_clip(cid):
    c = db.one("SELECT * FROM clips WHERE id=?", (cid,))
    if not c:
        err(404, "Clip not found.")
    return c


@app.get("/projects/{pid}/clips")
def project_clips(pid: str):
    get_project(pid)
    return [clip_json(c) for c in db.q("SELECT * FROM clips WHERE project_id=? ORDER BY score DESC", (pid,))]


@app.get("/defaults")
def defaults(clip_id: str | None = None):
    """Default edit_spec for a clip (app defaults + template + default brand kit): what 'reset' means."""
    return jobs.default_spec(get_clip(clip_id) if clip_id else None)


@app.get("/clips/{cid}")
def clip(cid: str):
    return clip_json(get_clip(cid), True)


@app.post("/clips/{cid}/thumbnail-suggestions")
def thumbnail_suggestions(cid: str):
    c = get_clip(cid)
    start, end = float(c["start_s"]), float(c["end_s"])
    if start < 0 or end - start < 1:
        err(400, "This clip needs a valid trim range before thumbnail suggestions can be generated.")
    source = paths.DATA / "projects" / c["project_id"] / "source.mp4"
    if not source.is_file():
        err(404, "The source video is unavailable.")

    count = 6
    directory = paths.DATA / "thumbs" / f"{cid}-suggestions"
    directory.mkdir(parents=True, exist_ok=True)
    suggestions = []
    for index in range(count):
        at = start + (end - start) * (index + 1) / (count + 1)
        output = directory / f"{index}.jpg"
        try:
            result = subprocess.run(
                [paths.FFMPEG, "-y", "-loglevel", "error", "-ss", f"{at:.3f}", "-i", str(source),
                 "-frames:v", "1", "-vf", "scale=480:-2", str(output)],
                capture_output=True, text=True, timeout=30,
            )
        except FileNotFoundError:
            err(503, "ffmpeg is unavailable; install or configure ffmpeg to generate thumbnails.")
        except subprocess.TimeoutExpired:
            err(504, "Timed out while generating thumbnail suggestions.")
        if result.returncode or not output.is_file() or output.stat().st_size == 0:
            detail = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "ffmpeg produced no image."
            err(500, f"Could not generate thumbnail suggestion {index + 1}: {detail}")
        suggestions.append({
            "index": index,
            "time_s": round(at, 2),
            "url": f"/media/thumbs/{cid}-suggestions/{index}.jpg?v={output.stat().st_mtime_ns}",
        })
    return {"suggestions": suggestions}


@app.post("/clips/{cid}/thumbnail")
def select_thumbnail(cid: str, body: dict):
    get_clip(cid)
    index = body.get("index")
    if type(index) is not int or not 0 <= index < 6:
        err(400, "Thumbnail index must be an integer from 0 to 5.")
    source = paths.DATA / "thumbs" / f"{cid}-suggestions" / f"{index}.jpg"
    if not source.is_file():
        err(409, "Generate thumbnail suggestions before selecting one.")
    destination = paths.DATA / "thumbs" / f"{cid}.jpg"
    try:
        shutil.copyfile(source, destination)
    except OSError as e:
        err(500, f"Could not save the selected thumbnail: {e}")
    db.update("clips", cid, thumbnail_url=f"/media/thumbs/{cid}.jpg?v={destination.stat().st_mtime_ns}")
    return clip_json(get_clip(cid))


def generate_openai_thumbnail(reference: Path, prompt: str) -> bytes:
    import openai

    client = openai.OpenAI(api_key=settings.openai_key(), timeout=180)
    try:
        with reference.open("rb") as image:
            response = client.images.edit(
                image=(reference.name, image, "image/jpeg"),
                prompt=prompt,
                model="gpt-image-2.6-sunburst",
                size="1024x1536",
                quality="medium",
                output_format="jpeg",
            )
    except openai.APIError as e:
        err(502, f"OpenAI image generation failed: {e}")
    if not response.data or not response.data[0].b64_json:
        err(502, "OpenAI did not return a generated thumbnail.")
    try:
        return base64.b64decode(response.data[0].b64_json, validate=True)
    except (binascii.Error, ValueError):
        err(502, "OpenAI returned an invalid image response.")


def generate_gemini_thumbnail(reference: Path, prompt: str) -> bytes:
    from google import genai
    from google.genai import errors as genai_errors
    from google.genai import types

    client = genai.Client(api_key=settings.gemini_key(), http_options={"timeout": 180000})
    try:
        response = client.models.generate_content(
            model="gemini-3.1-flash-image",
            contents=[
                types.Part.from_bytes(data=reference.read_bytes(), mime_type="image/jpeg"),
                prompt,
            ],
            config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
        )
    except genai_errors.APIError as e:
        err(502, f"Gemini image generation failed: {e}")
    for candidate in response.candidates or []:
        for part in (candidate.content.parts if candidate.content else []) or []:
            if part.inline_data and part.inline_data.data:
                return part.inline_data.data
    err(502, "Gemini did not return a generated thumbnail.")


@app.post("/clips/{cid}/thumbnail/generate")
def generate_clip_thumbnail(cid: str, body: dict):
    c = get_clip(cid)
    provider = body.get("provider")
    if provider not in ("openai", "gemini"):
        err(400, "Choose OpenAI or Gemini to generate a thumbnail.")
    prompt = body.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 2000:
        err(400, "Thumbnail prompt must contain 1-2000 characters.")
    index = body.get("index")
    if type(index) is not int or not 0 <= index < 6:
        err(400, "Thumbnail index must be an integer from 0 to 5.")

    key = settings.openai_key() if provider == "openai" else settings.gemini_key()
    if not key:
        err(400, f"No {provider.title()} API key set. Add it in Settings before generating an image.")
    reference = paths.DATA / "thumbs" / f"{cid}-suggestions" / f"{index}.jpg"
    if not reference.is_file():
        err(409, "Generate thumbnail suggestions and select a frame before generating an image.")

    generated = generate_openai_thumbnail(reference, prompt.strip()) if provider == "openai" \
        else generate_gemini_thumbnail(reference, prompt.strip())

    try:
        with Image.open(io.BytesIO(generated)) as image:
            if image.width < 64 or image.height < 64:
                err(502, "The generated thumbnail image is too small to use.")
            image_bytes = io.BytesIO()
            image.convert("RGB").save(image_bytes, format="JPEG", quality=92)
    except (Image.UnidentifiedImageError, OSError):
        err(502, "The image provider returned an invalid thumbnail.")

    destination = paths.DATA / "thumbs" / f"{cid}.jpg"
    temporary = paths.DATA / "thumbs" / f"{cid}-generated.tmp"
    try:
        temporary.write_bytes(image_bytes.getvalue())
        os.replace(temporary, destination)
    except OSError as e:
        temporary.unlink(missing_ok=True)
        err(500, f"Could not save the generated thumbnail: {e}")
    db.update("clips", cid, thumbnail_url=f"/media/thumbs/{cid}.jpg?v={destination.stat().st_mtime_ns}")
    return clip_json(get_clip(cid))


def apply_template(saved: dict, tid: str) -> dict:
    """Switch template: drop saved overrides of the keys the template defines."""
    tpl = get_template(tid)
    if not tpl:
        err(400, f"Unknown caption template '{tid}'.")
    saved = json.loads(json.dumps(saved))
    caps = saved.setdefault("captions", {})
    for k in tpl["spec"]:
        caps.pop(k, None)
    if tpl.get("hook"):
        for k in tpl["hook"]:
            saved.get("hook", {}).pop(k, None)
    caps["template_id"] = tid
    return saved


@app.patch("/clips/{cid}")
def patch_clip(cid: str, body: dict):
    c = get_clip(cid)
    fields = {}
    if "title" in body:
        fields["title"] = seomod.clean_title(body["title"])[:200]
    if "hook" in body:
        fields["hook"] = str(body["hook"])[:200]
    if "seo" in body or "selected_title" in body:
        seo = json.loads(c.get("seo") or "{}")
        if not seo:
            err(400, "This clip has no SEO data yet. Use POST /clips/:id/seo first.")
        if isinstance(body.get("seo"), dict):
            incoming = body["seo"]
            seo = seomod.normalize_seo({**seo, **incoming}, c["title"], c["hook"], seo.get("selected_title", 0),
                                       incoming.get("trend_sources", seo.get("trend_sources")))
        if "selected_title" in body:
            st = body["selected_title"]
            if not isinstance(st, int) or not 0 <= st < len(seo["titles"]):
                err(400, "selected_title must be an index 0-4.")
            seo["selected_title"] = st
        fields["seo"] = seo
        fields["title"] = seomod.clean_title(seo["titles"][seo["selected_title"]]["text"])
    if body.get("edit_spec") is not None:
        patch = body["edit_spec"]
        if not isinstance(patch, dict):
            err(400, "edit_spec must be an object.")
        saved = json.loads(c["edit_spec"] or "{}")
        cur_tid = jobs.merged_spec(c)["captions"]["template_id"]
        new_tid = (patch.get("captions") or {}).get("template_id")
        if new_tid and new_tid != cur_tid:
            saved = apply_template(saved, new_tid)
        word_edits = (patch.get("captions") or {}).get("word_edits")
        saved = deep_merge(saved, patch)
        if word_edits is not None:
            saved["captions"]["word_edits"] = word_edits
        s, e = float(saved.get("start", c["start_s"])), float(saved.get("end", c["end_s"]))
        if e - s < 1.0:
            err(400, "Clip must be at least 1 second long.")
        if "start" in patch or "end" in patch:
            fields["start_s"], fields["end_s"] = s, e
        else:
            saved.pop("start", None)
            saved.pop("end", None)
        # start/end live in columns; keep spec free of stale copies
        saved.pop("start", None)
        saved.pop("end", None)
        fields["edit_spec"] = saved
    db.update("clips", cid, **fields)
    return clip_json(get_clip(cid), True)


@app.get("/clips/{cid}/croppath")
def clip_croppath(cid: str):
    c = get_clip(cid)
    try:
        return jobs.crop_path(c)
    except Exception as e:
        err(500, f"Could not compute the crop path: {e}")


@app.post("/clips/{cid}/seo")
def regenerate_seo(cid: str, body: dict | None = None):
    c = get_clip(cid)
    body = body or {}
    tone = body.get("tone", "neutral")
    if tone not in ("neutral", "hype", "funny", "educational"):
        err(400, "tone must be neutral, hype, funny or educational.")
    cfg = settings.get_settings()
    prov = providers_mod.canon(body.get("ai_provider")) or cfg["ai_provider"]
    if body.get("ai_provider"):
        check_provider(prov)
    tf = paths.DATA / "projects" / c["project_id"] / "transcript.json"
    text = ""
    if tf.exists():
        ws = capmod.build_clip_words(transcribe.load(tf)["words"], c["start_s"], c["end_s"])
        text = " ".join(w["w"] for w in ws)
    old = json.loads(c.get("seo") or "{}")
    try:
        new = pick.regenerate_seo(c["title"], c["hook"], text, tone, body.get("language"), prov, cfg,
                                  settings.anthropic_key(), settings.ollama_url(),
                                  project_title=(db.one("SELECT title FROM projects WHERE id=?", (c["project_id"],)) or {}).get("title", ""),
                                  video_meta=json.loads((db.one("SELECT meta FROM projects WHERE id=?", (c["project_id"],)) or {}).get("meta") or "{}"))
    except pick.PickError as e:
        err(400, str(e))
    db.update("clips", cid, seo=new)
    return new


@app.delete("/clips/{cid}")
def delete_clip(cid: str, force: int = 0):
    get_clip(cid)
    busy = db.q("SELECT id FROM renders WHERE clip_id=? AND status IN ('queued','rendering')", (cid,))
    if busy and not force:
        err(409, "This clip has an export in progress. Cancel it first (or use ?force=1).")
    for r in busy:
        jobs.cancel_render(r["id"])
    delete_clip_files(cid)
    for f in (paths.DATA / "projects").glob(f"*/crop_{cid}.json"):
        f.unlink(missing_ok=True)
    for f in (paths.DATA / "projects").glob(f"*/faces_{cid}_*.json"):
        f.unlink(missing_ok=True)
    db.ex("DELETE FROM clips WHERE id=?", (cid,))
    return {"ok": True}


@app.post("/clips/{cid}/duplicate")
def duplicate_clip(cid: str):
    c = get_clip(cid)
    nid = db.new_id()
    db.insert("clips", id=nid, project_id=c["project_id"], start_s=c["start_s"], end_s=c["end_s"],
              title=c["title"] + " (copy)", hook=c["hook"], score=c["score"], reason=c["reason"],
              hashtags=c["hashtags"], description=c["description"], thumbnail_url="", seo=c.get("seo") or "{}",
              original=c.get("original") or "{}",
              edit_spec=c["edit_spec"], created_at=db.now())
    src = paths.DATA / "thumbs" / f"{cid}.jpg"
    if src.exists():
        shutil.copy(src, paths.DATA / "thumbs" / f"{nid}.jpg")
        db.update("clips", nid, thumbnail_url=f"/media/thumbs/{nid}.jpg")
    return clip_json(get_clip(nid), True)


# ------------------------------------------------------------------ renders
def render_json(r):
    c = db.one("SELECT * FROM clips WHERE id=?", (r["clip_id"],))
    if not c:  # clip was replaced by a re-pick: fall back to the snapshot taken at that time
        snap = json.loads(r.get("snapshot") or "{}")
        c = {"title": snap.get("title", ""), "hashtags": json.dumps(snap.get("hashtags", [])),
             "description": snap.get("description", ""), "thumbnail_url": "", "seo": json.dumps(snap.get("seo") or {})}
    return {"id": r["id"], "clip_id": r["clip_id"], "status": r["status"], "progress": r["progress"],
            "output_url": r["output_url"], "srt_url": r["srt_url"], "error": r["error"],
            "created_at": r["created_at"], "clip_title": c.get("title", ""),
            "hashtags": json.loads(c.get("hashtags") or "[]"), "description": c.get("description", ""),
            "thumbnail_url": c.get("thumbnail_url", ""), "seo": json.loads(c.get("seo") or "{}") or None}


def get_render(rid):
    r = db.one("SELECT * FROM renders WHERE id=?", (rid,))
    if not r:
        err(404, "Render not found.")
    return r


@app.post("/clips/{cid}/render")
def render_clip(cid: str, body: dict | None = None):
    c = get_clip(cid)
    ov = (body or {}).get("edit_spec")
    rid = jobs.enqueue_render(c, ov)
    return render_json(get_render(rid))


@app.post("/renders/batch")
def render_batch(body: dict):
    ids = body.get("clip_ids") or []
    if not ids:
        err(400, "clip_ids is required.")
    kit = jobs.get_kit(body.get("brand_kit_id")) if body.get("brand_kit_id") else None
    if body.get("brand_kit_id") and not kit:
        err(404, "Brand kit not found.")
    out = []
    for cid in ids:
        c = get_clip(cid)
        if body.get("template_id"):
            c = dict(c)
            c["edit_spec"] = json.dumps(apply_template(json.loads(c["edit_spec"] or "{}"), body["template_id"]))
        rid = jobs.enqueue_render(c, None, kit)
        out.append(render_json(get_render(rid)))
    return out


@app.get("/renders")
def list_renders():
    return [render_json(r) for r in db.q("SELECT * FROM renders ORDER BY created_at DESC")]


@app.get("/renders/{rid}")
def one_render(rid: str):
    return render_json(get_render(rid))


@app.delete("/renders/{rid}")
def delete_render(rid: str, force: int = 0):
    r = get_render(rid)
    try:
        _delete_render(r, bool(force))
    except RenderBusy:
        err(409, "This export is still rendering. Cancel it first (or use ?force=1).")
    return {"ok": True}


class RenderBusy(Exception):
    pass


def _delete_render(r, force=False):
    if r["status"] in ("queued", "rendering"):
        if not force:
            raise RenderBusy()
        jobs.cancel_render(r["id"])
    for ext in ("mp4", "srt"):
        (paths.DATA / "renders" / f"{r['id']}.{ext}").unlink(missing_ok=True)
    shutil.rmtree(paths.DATA / "tmp" / r["id"], ignore_errors=True)
    db.ex("DELETE FROM renders WHERE id=?", (r["id"],))


@app.post("/renders/delete")
def delete_renders(body: dict):
    deleted, failed = [], []
    for rid in body.get("ids") or []:
        r = db.one("SELECT * FROM renders WHERE id=?", (rid,))
        if not r:
            failed.append({"id": rid, "reason": "not found"})
            continue
        try:
            _delete_render(r, bool(body.get("force")))
            deleted.append(rid)
        except RenderBusy:
            failed.append({"id": rid, "reason": "still rendering"})
        except Exception as e:  # noqa: BLE001
            failed.append({"id": rid, "reason": str(e)[:100]})
    return {"deleted": deleted, "failed": failed}


@app.get("/renders/{rid}/events")
def render_events(rid: str):
    get_render(rid)
    return StreamingResponse(sse(lambda: render_json(get_render(rid)), {"done", "error"}),
                             media_type="text/event-stream", headers=SSE_HEADERS)


# ------------------------------------------------------------------ media
@app.get("/media/{path:path}")
def media(path: str):
    top = path.split("/")[0]
    if top not in ("projects", "renders", "assets", "thumbs"):
        err(404, "Not found.")
    f = (paths.DATA / path).resolve()
    if paths.DATA.resolve() not in f.parents or not f.is_file():
        err(404, "File not found.")
    return FileResponse(f)


# ------------------------------------------------------------------ brand kits
def kit_row_fields(body, partial=False):
    f = {}
    for k in ("name", "handle", "platform", "logo_asset_id"):
        if k in body:
            f[k] = body[k]
    for k in ("fonts", "colors", "defaults"):
        if k in body:
            f[k] = body[k]
    if "is_default" in body:
        f["is_default"] = 1 if body["is_default"] else 0
    if body.get("platform") not in (None, "youtube", "tiktok", "instagram", "x", "none"):
        err(400, "platform must be youtube, tiktok, instagram, x or none.")
    return f


@app.get("/brand-kits")
def kits():
    return [jobs.kit_json(k) for k in db.q("SELECT * FROM brand_kits ORDER BY created_at")]


@app.post("/brand-kits")
def create_kit(body: dict):
    if not (body.get("name") or "").strip():
        err(400, "Brand kit needs a name.")
    kid = db.new_id()
    f = kit_row_fields(body)
    if f.get("is_default"):
        db.ex("UPDATE brand_kits SET is_default=0")
    db.insert("brand_kits", id=kid, created_at=db.now(), **{"handle": "", "platform": "youtube", **f})
    return jobs.get_kit(kid)


@app.get("/brand-kits/{kid}")
def get_kit(kid: str):
    k = jobs.get_kit(kid)
    if not k:
        err(404, "Brand kit not found.")
    return k


@app.patch("/brand-kits/{kid}")
def patch_kit(kid: str, body: dict):
    get_kit(kid)
    f = kit_row_fields(body, True)
    if f.get("is_default"):
        db.ex("UPDATE brand_kits SET is_default=0")
    db.update("brand_kits", kid, **f)
    return jobs.get_kit(kid)


@app.delete("/brand-kits/{kid}")
def delete_kit(kid: str):
    get_kit(kid)
    db.ex("DELETE FROM brand_kits WHERE id=?", (kid,))
    return {"ok": True}


# ------------------------------------------------------------------ assets
KINDS = ("music", "logo", "broll", "sticker", "sfx")


@app.get("/assets")
def list_assets(kind: str | None = None):
    rows = db.q("SELECT * FROM assets WHERE kind=? ORDER BY created_at", (kind,)) if kind else \
        db.q("SELECT * FROM assets ORDER BY created_at")
    return [assets.asset_json(r) for r in rows]


@app.post("/assets")
async def upload_asset(file: UploadFile = File(...), kind: str = Form(...)):
    if kind not in KINDS:
        err(400, f"kind must be one of {', '.join(KINDS)}.")
    name = file.filename or "upload"
    safe = re.sub(r"[^\w.\-]+", "_", name)[-80:]
    ext = Path(safe).suffix.lower()
    allowed = {"music": {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac"}, "sfx": {".mp3", ".m4a", ".wav", ".ogg"},
               "logo": {".png", ".jpg", ".jpeg", ".webp", ".gif"}, "sticker": {".png", ".jpg", ".jpeg", ".webp", ".gif"},
               "broll": {".mp4", ".mov", ".webm", ".png", ".jpg", ".jpeg"}}
    if ext not in allowed[kind]:
        err(400, f"Unsupported file type '{ext}' for {kind}.")
    fid = db.new_id()
    rel = f"assets/{kind}/{fid}_{safe}"
    dest = paths.DATA / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as out:
        while chunk := await file.read(1 << 20):
            out.write(chunk)
    return assets.add_asset(kind, name, rel, "user upload")


@app.delete("/assets/{aid}")
def delete_asset(aid: str):
    r = db.one("SELECT * FROM assets WHERE id=?", (aid,))
    if not r:
        err(404, "Asset not found.")
    (paths.DATA / r["path"]).unlink(missing_ok=True)
    db.ex("DELETE FROM assets WHERE id=?", (aid,))
    return {"ok": True}


# ------------------------------------------------------------------ setup & dependencies
from . import setup_mgr  # noqa: E402


@app.get("/setup")
def setup_checklist():
    return setup_mgr.checklist()


@app.post("/setup/tasks")
def setup_create_task(body: dict):
    try:
        return setup_mgr.create_task(body).json()
    except ValueError as e:
        err(400, str(e))


@app.get("/setup/tasks")
def setup_tasks():
    return setup_mgr.list_tasks()


def _task(tid):
    t = setup_mgr.get_task(tid)
    if not t:
        err(404, "Task not found.")
    return t


@app.get("/setup/tasks/{tid}")
def setup_task(tid: str):
    return _task(tid).json()


@app.get("/setup/tasks/{tid}/events")
def setup_task_events(tid: str):
    t = _task(tid)
    return StreamingResponse(sse(lambda: t.json(), {"done", "error", "cancelled"}), media_type="text/event-stream",
                             headers=SSE_HEADERS)


@app.post("/setup/tasks/{tid}/cancel")
def setup_cancel(tid: str):
    t = _task(tid)
    t.cancel = True
    return t.json()


@app.post("/setup/ollama/start")
def setup_ollama_start():
    try:
        return setup_mgr.ollama_start()
    except RuntimeError as e:
        err(400, str(e), "provider_not_ready", {"item": "ollama", "action": "install_help"})


@app.get("/setup/ollama/models")
def setup_ollama_models():
    return setup_mgr.ollama_models()


@app.delete("/setup/ollama/models/{name:path}")
def setup_ollama_delete(name: str):
    try:
        setup_mgr.ollama_delete(name)
    except Exception as e:
        err(400, str(e))
    return {"ok": True}


@app.get("/setup/whisper/models")
def setup_whisper_models():
    return setup_mgr.whisper_models()


@app.post("/setup/{provider}/test")
def setup_provider_test(provider: str, body: dict | None = None):
    if provider == "claude":
        return setup_mgr.claude_test((body or {}).get("api_key"))
    if provider not in ("claude_code", "openai", "gemini"):
        err(404, "Unknown provider.")
    return setup_mgr.provider_test(provider, (body or {}).get("api_key"))


@app.post("/setup/claude/test")
def setup_claude_test(body: dict | None = None):
    return setup_mgr.claude_test((body or {}).get("api_key"))


# ------------------------------------------------------------------ providers (Round 6)
from . import providers_api  # noqa: E402


def _prov(pid):
    if pid not in providers_mod.ALL:
        err(404, "Unknown provider.")
    return pid


@app.get("/providers")
def providers_list():
    return providers_api.list_all()


@app.get("/providers/{pid}")
def providers_get(pid: str):
    return providers_api.detail(_prov(pid))


@app.put("/providers/{pid}")
def providers_put(pid: str, body: dict):
    return providers_api.save_config(_prov(pid), body)


@app.delete("/providers/{pid}/key")
def providers_delete_key(pid: str):
    try:
        return providers_api.delete_key(_prov(pid))
    except ValueError as e:
        err(400, str(e))


@app.post("/providers/{pid}/test")
def providers_test(pid: str, body: dict | None = None):
    return providers_api.run_test(_prov(pid), (body or {}).get("api_key"))
