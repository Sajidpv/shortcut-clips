"""FastAPI app: uvicorn worker.main:app --port 8787"""
import asyncio
import json
import os
import re
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from . import assets, db, jobs, paths, settings
from .pipeline import download as dl
from .pipeline import overlay, pick, transcribe
from .pipeline import seo as seomod
from .pipeline import captions as capmod
from .spec import deep_merge, get_template, load_templates


@asynccontextmanager
async def lifespan(app):
    db.init()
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


def err(code, msg):
    raise HTTPException(code, msg)


# ------------------------------------------------------------------ health / settings
def whisper_models():
    out = []
    for base in (Path.home() / ".cache/huggingface/hub", Path(os.environ.get("HF_HOME", "/nonexistent")) / "hub"):
        if base.exists():
            for p in base.glob("models--*faster-whisper-*"):
                out.append(p.name.split("faster-whisper-")[-1])
    return sorted(set(out))


@app.get("/health")
def health():
    av = settings.providers_available()
    up = "ollama" in av
    return {"providers_available": av, "ok": True, "ffmpeg": Path(paths.FFMPEG).exists(), "whisper_models": whisper_models(),
            "ollama_up": up, "anthropic_key_set": bool(settings.anthropic_key())}


@app.get("/settings")
def get_settings():
    return settings.get_settings()


@app.put("/settings")
def put_settings(body: dict):
    if body.get("ai_provider") not in (None, "claude", "ollama", "basic"):
        err(400, "ai_provider must be 'claude', 'ollama' or 'basic'.")
    if body.get("whisper_model") not in (None, "tiny", "base", "small", "medium", "large-v3", "large-v2",
                                         "distil-large-v3", "turbo", "tiny.en", "base.en", "small.en", "medium.en"):
        err(400, "Unknown whisper model.")
    return settings.put_settings(body)


@app.get("/templates")
def templates():
    return [{"id": t["id"], "name": t["name"], "preview_text": t["preview_text"], "spec": t["spec"],
             **({"hook": t["hook"]} if t.get("hook") else {})} for t in load_templates()]


@app.get("/fonts")
def fonts():
    return overlay.list_fonts()


# ------------------------------------------------------------------ projects
def project_json(p):
    n = db.one("SELECT COUNT(*) c FROM clips WHERE project_id=?", (p["id"],))["c"]
    return {"id": p["id"], "youtube_url": p["youtube_url"], "title": p["title"], "thumbnail_url": p["thumbnail_url"],
            "duration_s": p["duration_s"], "status": p["status"], "step": p["step"], "progress": p["progress"],
            "error": p["error"], "created_at": p["created_at"], "clip_count": n}


def get_project(pid):
    p = db.one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        err(404, "Project not found.")
    return p


@app.post("/projects")
def create_project(body: dict):
    url = (body.get("url") or "").strip()
    if not dl.valid_url(url):
        err(400, "That doesn't look like a YouTube link. Use a youtube.com/watch, youtu.be, /shorts or /live URL.")
    cl = body.get("clip_length", "auto")
    if cl not in ("15-30", "30-60", "60-90", "auto"):
        err(400, "clip_length must be 15-30, 30-60, 60-90 or auto.")
    mc = body.get("max_clips", 5)
    if not isinstance(mc, int) or not 1 <= mc <= 20:
        err(400, "max_clips must be between 1 and 20.")
    prov = body.get("ai_provider")
    if prov not in (None, "claude", "ollama", "basic"):
        err(400, "ai_provider must be 'claude', 'ollama' or 'basic'.")
    eff = prov or settings.get_settings()["ai_provider"]
    if eff == "claude" and not settings.anthropic_key():
        err(400, "No Anthropic API key set. Add ANTHROPIC_API_KEY in Settings, or choose Basic (no AI).")
    if eff == "ollama":
        try:
            httpx.get(f"{settings.ollama_url()}/api/tags", timeout=1.5)
        except Exception:
            err(400, f"Ollama is not running at {settings.ollama_url()}. Install and start Ollama, or choose Basic (no AI).")
    pid = db.new_id()
    opts = {"clip_length": cl, "max_clips": mc, "language": body.get("language", "auto"), "ai_provider": prov}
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
    last = None
    while True:
        try:
            cur = getter()
        except Exception:
            break
        s = json.dumps(cur)
        if s != last:
            yield f"data: {s}\n\n"
            last = s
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
def retry_project(pid: str):
    p = get_project(pid)
    if p["status"] not in ("error", "cancelled", "ready"):
        err(409, "Project is still running.")
    db.update("projects", pid, status="queued", step="Queued", progress=0, error="", cancel=0)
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
           "thumbnail_url": c["thumbnail_url"], "seo": json.loads(c.get("seo") or "{}") or None}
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


@app.get("/clips/{cid}")
def clip(cid: str):
    return clip_json(get_clip(cid), True)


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
        fields["title"] = str(body["title"])[:200]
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
        fields["title"] = seomod.strip_tags(seo["titles"][seo["selected_title"]]["text"])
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
    tf = paths.DATA / "projects" / c["project_id"] / "transcript.json"
    text = ""
    if tf.exists():
        ws = capmod.build_clip_words(transcribe.load(tf)["words"], c["start_s"], c["end_s"])
        text = " ".join(w["w"] for w in ws)
    old = json.loads(c.get("seo") or "{}")
    try:
        new = pick.regenerate_seo(c["title"], c["hook"], text, tone, body.get("language"), cfg["ai_provider"], cfg,
                                  settings.anthropic_key(), settings.ollama_url(),
                                  project_title=(db.one("SELECT title FROM projects WHERE id=?", (c["project_id"],)) or {}).get("title", ""))
    except pick.PickError as e:
        err(400, str(e))
    db.update("clips", cid, seo=new)
    return new


@app.post("/clips/{cid}/duplicate")
def duplicate_clip(cid: str):
    c = get_clip(cid)
    nid = db.new_id()
    db.insert("clips", id=nid, project_id=c["project_id"], start_s=c["start_s"], end_s=c["end_s"],
              title=c["title"] + " (copy)", hook=c["hook"], score=c["score"], reason=c["reason"],
              hashtags=c["hashtags"], description=c["description"], thumbnail_url="", seo=c.get("seo") or "{}",
              edit_spec=c["edit_spec"], created_at=db.now())
    src = paths.DATA / "thumbs" / f"{cid}.jpg"
    if src.exists():
        shutil.copy(src, paths.DATA / "thumbs" / f"{nid}.jpg")
        db.update("clips", nid, thumbnail_url=f"/media/thumbs/{nid}.jpg")
    return clip_json(get_clip(nid), True)


# ------------------------------------------------------------------ renders
def render_json(r):
    c = db.one("SELECT * FROM clips WHERE id=?", (r["clip_id"],)) or {}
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
