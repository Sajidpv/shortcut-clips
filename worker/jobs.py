"""Background workers: project pipeline queue and render queue."""
import json
import queue
import shutil
import subprocess
import threading
import time
import traceback
from pathlib import Path

import httpx

from . import assets, db, paths, settings
from .pipeline import download as dl
from .pipeline import pick, render, transcribe
from .spec import build_spec, deep_merge

project_q: "queue.Queue[str]" = queue.Queue()
render_q: "queue.Queue[str]" = queue.Queue()
_started = False
MAX_RENDER_THREADS = 8


# ------------------------------------------------------------------ helpers
def default_kit():
    s = settings.get_settings()
    if s.get("default_brand_kit_id"):
        k = db.one("SELECT * FROM brand_kits WHERE id=?", (s["default_brand_kit_id"],))
        if k:
            return kit_json(k)
    k = db.one("SELECT * FROM brand_kits WHERE is_default=1 LIMIT 1")
    return kit_json(k) if k else None


def kit_json(k: dict) -> dict:
    return {"id": k["id"], "name": k["name"], "handle": k["handle"], "platform": k["platform"],
            "logo_asset_id": k["logo_asset_id"], "fonts": json.loads(k["fonts"] or "[]"),
            "colors": json.loads(k["colors"] or "{}"), "defaults": json.loads(k["defaults"] or "{}"),
            "is_default": bool(k["is_default"])}


def get_kit(kid):
    k = db.one("SELECT * FROM brand_kits WHERE id=?", (kid,)) if kid else None
    return kit_json(k) if k else None


def merged_spec(clip: dict, kit=None) -> dict:
    saved = json.loads(clip.get("edit_spec") or "{}")
    return build_spec(saved, clip, kit or default_kit())


def thumb_for(clip_id: str, src: Path, mid: float):
    out = paths.DATA / "thumbs" / f"{clip_id}.jpg"
    subprocess.run([paths.FFMPEG, "-y", "-loglevel", "error", "-ss", f"{mid:.2f}", "-i", str(src),
                    "-frames:v", "1", "-vf", "scale=480:-2", str(out)], capture_output=True)
    return f"/media/thumbs/{clip_id}.jpg" if out.exists() else ""


def pdir(pid) -> Path:
    d = paths.DATA / "projects" / pid
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ project pipeline
class _Cancel(Exception):
    pass


def run_project(pid: str):
    def cancelled():
        r = db.one("SELECT cancel FROM projects WHERE id=?", (pid,))
        return bool(r and r["cancel"])

    def setp(status=None, step=None, progress=None, **kw):
        f = dict(kw)
        if status:
            f["status"] = status
        if step is not None:
            f["step"] = step
        if progress is not None:
            f["progress"] = round(progress, 4)
        db.update("projects", pid, **f)

    def check():
        if cancelled():
            raise _Cancel()

    p = db.one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p or p["status"] == "cancelled":
        return
    opts = json.loads(p["options"])
    d = pdir(pid)
    try:
        db.update("projects", pid, cancel=0, error="", error_code="")
        # --- download
        if not (d / "source.mp4").exists():
            setp("downloading", "Fetching video info", 0.01)
            info = dl.fetch_info(p["youtube_url"])
            dur = float(info.get("duration") or 0)
            if dur > dl.MAX_DURATION:
                raise RuntimeError(f"This video is {dur / 3600:.1f} hours long. Videos over 3 hours are not supported.")
            if info.get("is_live"):
                raise RuntimeError("This is a live stream that is still running. Try again after it has ended.")
            thumb = ""
            if info.get("thumbnail"):
                try:
                    r = httpx.get(info["thumbnail"], timeout=20, follow_redirects=True)
                    (paths.DATA / "thumbs" / f"p_{pid}.jpg").write_bytes(r.content)
                    thumb = f"/media/thumbs/p_{pid}.jpg"
                except Exception:
                    thumb = info["thumbnail"]
            meta = {"channel": info.get("channel") or info.get("uploader") or "",
                    "tags": (info.get("tags") or [])[:20], "categories": info.get("categories") or [],
                    "description": (info.get("description") or "")[:500]}
            setp(title=info.get("title") or "Untitled", duration_s=dur, thumbnail_url=thumb, meta=meta)
            check()
        # --- audio + video in parallel: transcription starts as soon as the audio is down
        st = {"fa": 0.0, "fx": 0.0, "ft": 0.0, "fv": 0.0, "phase": "", "vtext": "", "atext": "", "ttext": ""}
        last = [0.0]

        def report(force=False, status=None):
            now = time.time()
            if not force and now - last[0] < 0.5:  # ~2 DB writes / s
                return
            last[0] = now
            if st["phase"] == "audio":
                step = f"Downloading audio: {st['atext']}".rstrip(": ")
            elif st["phase"] == "transcribe":
                step = st["ttext"] + (f" · video {st['vtext']}" if st["vtext"] and st["fv"] < 1 else "")
            else:
                step = st["vtext"] and f"Downloading video: {st['vtext']}" or "Downloading video"
            if st.get("merging"):
                step = "Merging audio and video…"
            setp(status, step, 0.02 + 0.04 * st["fa"] + 0.02 * st["fx"] + 0.45 * st["ft"] + 0.2 * st["fv"])

        def vcb(f, text=""):
            st["fv"] = f * 0.95
            st["vtext"] = text
            report()

        vthread, verr = None, []
        if not (d / "source.mp4").exists():
            split = not (d / "audio.wav").exists()

            def video_job():
                try:
                    (dl.download_video_only if split else dl.download)(p["youtube_url"], d, vcb, cancelled)
                except BaseException as e:  # noqa: BLE001 - reported after join
                    verr.append(e)

            st["phase"] = "video"
            report(True, "downloading")
            vthread = threading.Thread(target=video_job, daemon=True, name="video-dl")
            vthread.start()
        if not (d / "audio.wav").exists():
            st["phase"] = "audio"

            def acb(f, text=""):
                st["fa"], st["atext"] = f, text
                report()

            dl.download_audio(p["youtube_url"], d, acb, cancelled)
            st["fa"] = 1.0
            st["atext"] = "extracting"
            report(True)
            dl.extract_audio(d)
        st["fa"] = st["fx"] = 1.0
        check()
        # --- transcribe
        tpath = d / "transcript.json"
        if not tpath.exists():
            cfg = settings.get_settings()
            eng = transcribe.resolve_engine(cfg["whisper_engine"], cfg["whisper_model"])
            st["phase"], st["ttext"] = "transcribe", f"Transcribing ({cfg['whisper_model']}, {eng})"
            report(True, "transcribing")

            def tcb(f):
                st["ft"] = f
                report()

            transcribe.transcribe(d / "audio.wav", tpath, cfg["whisper_model"], opts.get("language", "auto"),
                                  tcb, cancelled, cfg["whisper_engine"])
        st["ft"] = 1.0
        check()
        if vthread is not None:
            st["phase"] = "video"
            report(True, "downloading")
            while vthread.is_alive():  # keep reporting while the video finishes
                vthread.join(0.5)
                report()
                check()
            if verr and isinstance(verr[0], (dl.Cancelled, transcribe.Cancelled)):
                raise verr[0]
            if not (d / "source.mp4").exists():
                st["merging"] = True
                report(True)
                try:
                    if verr:
                        raise verr[0]
                    dl.merge_av(d)
                except Exception:  # split download/merge failed -> classic single download
                    st["merging"] = False
                    dl.download(p["youtube_url"], d, vcb, cancelled)
        st["fv"] = 1.0
        st["merging"] = False
        tr = transcribe.load(tpath)
        # --- analyze
        cfg = settings.get_settings()
        provider = opts.get("ai_provider") or cfg["ai_provider"]
        setp("analyzing", f"Finding the best moments ({provider})", 0.75)
        pr = db.one("SELECT duration_s FROM projects WHERE id=?", (pid,))
        prow = db.one("SELECT title, meta FROM projects WHERE id=?", (pid,)) or {}
        if (prow.get("meta") or "{}") in ("{}", ""):  # older projects: fetch the video context now
            try:
                info = dl.fetch_info(p["youtube_url"])
                m = {"channel": info.get("channel") or info.get("uploader") or "", "tags": (info.get("tags") or [])[:20],
                     "categories": info.get("categories") or [], "description": (info.get("description") or "")[:500]}
                db.update("projects", pid, meta=m)
                prow = dict(prow, meta=json.dumps(m))
            except Exception:
                pass

        def acb(f, text=None):
            check()
            setp(step=text, progress=0.75 + 0.2 * f)

        picks = pick.pick_clips(tr["words"], pr["duration_s"] or tr.get("duration", 0), d / "audio.wav", opts, cfg,
                                settings.anthropic_key(), settings.ollama_url(), acb, prow.get("title", ""),
                                d / "source.mp4", json.loads(prow.get("meta") or "{}"))
        check()
        if not picks:
            raise RuntimeError("The AI did not return any usable clips. Try again or change the clip length.")
        for old in db.q("SELECT id FROM clips WHERE project_id=?", (pid,)):
            for r in db.q("SELECT id FROM renders WHERE clip_id=?", (old["id"],)):
                for ext in ("mp4", "srt"):
                    (paths.DATA / "renders" / f"{r['id']}.{ext}").unlink(missing_ok=True)
            db.ex("DELETE FROM renders WHERE clip_id=?", (old["id"],))
            (paths.DATA / "thumbs" / f"{old['id']}.jpg").unlink(missing_ok=True)
        db.ex("DELETE FROM clips WHERE project_id=?", (pid,))
        setp(step="Generating thumbnails", progress=0.96)
        for c in picks:
            cid = db.new_id()
            th = thumb_for(cid, d / "source.mp4", (c["start"] + c["end"]) / 2)
            db.insert("clips", id=cid, project_id=pid, start_s=c["start"], end_s=c["end"], title=c["title"],
                      hook=c["hook"], score=c["score"], reason=c["reason"], hashtags=c["hashtags"],
                      description=c["description"], thumbnail_url=th, edit_spec={}, seo=c["seo"], created_at=db.now())
        setp("ready", "Done", 1.0)
    except (_Cancel, dl.Cancelled, transcribe.Cancelled):
        setp("cancelled", "Cancelled")
    except pick.PickError as e:
        setp("error", "Analyzing", error=str(e), error_code="provider_failed")
    except Exception as e:
        traceback.print_exc()
        setp("error", None, error=str(e)[:500] or e.__class__.__name__)


def _project_loop():
    while True:
        pid = project_q.get()
        try:
            run_project(pid)
        except Exception:
            traceback.print_exc()


# ------------------------------------------------------------------ face tracking / crop path
def get_faces(clip: dict, spec: dict):
    """Face samples for the clip range, cached per clip+range (subprocess, cv2 stays out of this process)."""
    d = pdir(clip["project_id"])
    f = d / f"faces_{clip['id']}_{spec['start']:.2f}_{spec['end']:.2f}.json"
    if f.exists():
        try:
            return json.loads(f.read_text())
        except Exception:
            pass
    return render.run_facetrack(str(d / "source.mp4"), spec["start"], spec["end"], str(f))


def crop_path(clip: dict) -> dict:
    """Editor-preview crop path in source pixels (relative to clip start); cached per clip+layout."""
    from .pipeline import framing
    spec = merged_spec(clip)
    d = pdir(clip["project_id"])
    lay = spec["layout"]
    key = ["v2", lay.get("mode"), lay.get("zoom", 1.0), spec["aspect"], round(spec["start"], 2), round(spec["end"], 2)]
    cf = d / f"crop_{clip['id']}.json"
    if cf.exists():
        try:
            c = json.loads(cf.read_text())
            if c.get("key") == key:
                return c["data"]
        except Exception:
            pass
    info = render.probe(str(d / "source.mp4"))
    from .spec import output_size
    W, H = output_size(spec)
    faces = get_faces(clip, spec) if lay.get("mode") in ("auto_face", "split") else None
    dur = spec["end"] - spec["start"]
    pl = framing.plan(faces, lay.get("mode", "auto_face"), info["w"], info["h"], W, H, lay.get("zoom", 1.0), dur)
    step = (faces or {}).get("step") or 0.25
    data = framing.croppath_json(pl, info["w"], info["h"], step)
    data["detector"] = (faces or {}).get("detector")
    cf.write_text(json.dumps({"key": key, "data": data}))
    return data


# ------------------------------------------------------------------ renders
def run_render(rid: str):
    r = db.one("SELECT * FROM renders WHERE id=?", (rid,))
    if not r:
        return
    try:
        clip = db.one("SELECT * FROM clips WHERE id=?", (r["clip_id"],))
        spec = json.loads(r["spec"])
        db.update("renders", rid, status="rendering", progress=0.02, error="")
        src = paths.DATA / "projects" / clip["project_id"] / "source.mp4"
        info = render.probe(str(src))
        tr = transcribe.load(src.parent / "transcript.json")
        from .pipeline import captions as cap
        words = cap.build_clip_words(tr["words"], spec["start"], spec["end"])
        work = paths.DATA / "tmp" / rid
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        faces = None
        if spec["layout"]["mode"] in ("auto_face", "split"):
            faces = get_faces(clip, spec)
        db.update("renders", rid, progress=0.05)
        music = assets.asset_abs_path(spec["music"].get("asset_id")) if spec["music"].get("enabled") else None
        out = paths.DATA / "renders" / f"{rid}.mp4"
        enc = render.encoder_for(settings.get_settings()["encoder"])
        ctx = render.Ctx(spec, str(src), info["w"], info["h"], words, str(out), work, info["has_audio"], faces,
                         assets.asset_abs_path, music_path=music, encoder=enc)
        cmd, out_dur, srt, _ = render.prepare(ctx)
        db.update("renders", rid, progress=0.1)
        prog = lambda f: db.update("renders", rid, progress=0.1 + 0.88 * f)
        try:
            render.run(cmd, out_dur, prog)
        except Exception:
            if enc != "videotoolbox":
                raise
            print("VideoToolbox encode failed, falling back to libx264")
            render.run(render.swap_encoder(cmd, "x264"), out_dur, prog)
        (paths.DATA / "renders" / f"{rid}.srt").write_text(srt)
        shutil.rmtree(work, ignore_errors=True)
        db.update("renders", rid, status="done", progress=1.0, output_url=f"/media/renders/{rid}.mp4",
                  srt_url=f"/media/renders/{rid}.srt")
    except Exception as e:
        traceback.print_exc()
        db.update("renders", rid, status="error", error=str(e)[-500:])


_render_cv = threading.Condition()
_render_running = 0


def render_limit() -> int:
    try:
        return max(1, int(settings.get_settings()["render_concurrency"]))
    except Exception:
        return 1


def _render_loop():
    """MAX_RENDER_THREADS threads share the queue; at most `render_concurrency` (live setting) run at once."""
    global _render_running
    while True:
        rid = render_q.get()
        with _render_cv:
            while _render_running >= render_limit():
                _render_cv.wait(1.0)
            _render_running += 1
        try:
            run_render(rid)
        except Exception:
            traceback.print_exc()
        finally:
            with _render_cv:
                _render_running -= 1
                _render_cv.notify_all()


def enqueue_render(clip: dict, override: dict | None = None, kit=None) -> str:
    spec = merged_spec(clip, kit)
    if override:
        spec = deep_merge(spec, override)
    rid = db.new_id()
    db.insert("renders", id=rid, clip_id=clip["id"], status="queued", progress=0, spec=spec, created_at=db.now())
    render_q.put(rid)
    return rid


def start():
    global _started
    if _started:
        return
    _started = True
    # recover interrupted work
    for r in db.q("SELECT id FROM projects WHERE status IN ('queued','downloading','transcribing','analyzing')"):
        db.update("projects", r["id"], status="queued")
        project_q.put(r["id"])
    for r in db.q("SELECT id FROM renders WHERE status IN ('queued','rendering')"):
        db.update("renders", r["id"], status="queued")
        render_q.put(r["id"])
    threading.Thread(target=_project_loop, daemon=True, name="project-worker").start()
    for k in range(MAX_RENDER_THREADS):
        threading.Thread(target=_render_loop, daemon=True, name=f"render-worker-{k}").start()
