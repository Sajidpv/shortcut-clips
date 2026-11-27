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


class Progress:
    """Smooth, monotonic overall progress from weighted stages, written to the DB at most 4x per second."""
    W = {"dl": 0.25, "tr": 0.35, "an": 0.25, "seo": 0.13, "th": 0.02}

    def __init__(self, pid):
        self.pid = pid
        self.v = {k: 0.0 for k in self.W}
        self.overall = 0.0
        self.step, self.status = "", None
        self.dl_label, self.dl_detail = "Downloading video", ""
        self.tr_label, self.tr_detail = "Transcribing", ""
        self.last = 0.0
        self.lock = threading.Lock()

    def set(self, force=False, status=None, **kw):
        with self.lock:
            for k, val in kw.items():
                if k in self.v:
                    self.v[k] = max(self.v[k], min(1.0, val))  # a stage never goes backwards
                else:
                    setattr(self, k, val)
            if status:
                self.status = status
            self.overall = max(self.overall, min(0.999, sum(self.W[k] * self.v[k] for k in self.W)))
            now = time.time()
            if not force and now - self.last < 0.25:
                return
            self.last = now
            fields = {"progress": round(self.overall, 4), "step": self.step,
                      "tasks": [{"id": "download", "label": self.dl_label, "progress": round(self.v["dl"], 4),
                                 "detail": self.dl_detail},
                                {"id": "transcribe", "label": self.tr_label, "progress": round(self.v["tr"], 4),
                                 "detail": self.tr_detail}]}
            if self.status:
                fields["status"] = self.status
                self.status = None
            db.update("projects", self.pid, **fields)

    def analysis(self, f, text=None):
        """f: 0..0.66 scanning, 0.66..1 SEO (as reported by pick_clips)."""
        if f < 0.66:
            self.set(an=f / 0.66, step=text or self.step)
        else:
            self.set(an=1.0, seo=(f - 0.66) / 0.34, step=text or self.step)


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
        db.update("projects", pid, cancel=0, error="", error_code="", started_at=time.time(), finished_at=None)
        P = Progress(pid)
        # --- download
        if not (d / "source.mp4").exists():
            P.set(True, "downloading", step="Fetching video info", dl=0.01)
            box = {}

            def _info():
                try:
                    box["info"] = dl.fetch_info(p["youtube_url"])
                except Exception as e:  # noqa: BLE001
                    box["err"] = e

            ith = threading.Thread(target=_info, daemon=True)
            ith.start()
            tick = 0.01
            while ith.is_alive():  # keep the bar alive while yt-dlp reads the video info
                ith.join(0.4)
                tick = min(0.028, tick + 0.002)
                P.set(dl=tick)
                check()
            if "err" in box:
                raise box["err"]
            info = box["info"]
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
            P.set(True, step="Starting download", dl=0.03)
            check()
        # --- audio + video in parallel: transcription starts as soon as the audio is down
        st = {"fa": 0.0, "fv": 0.0, "phase": "", "vtext": "", "atext": "", "ttext": "", "merging": False}
        if (d / "source.mp4").exists():
            P.set(dl=1.0)
        if (d / "audio.wav").exists():
            st["fa"] = 1.0

        def report(force=False, status=None):
            if st["phase"] == "audio":
                step = f"Downloading audio: {st['atext']}".rstrip(": ")
            elif st["phase"] == "transcribe":
                step = st["ttext"] + (f" · video {st['vtext']}" if st["vtext"] and st["fv"] < 1 else "")
            else:
                step = st["vtext"] and f"Downloading video: {st['vtext']}" or "Downloading video"
            if st["merging"]:
                step = "Merging audio and video…"
            dtxt = ("Merging audio and video…" if st["merging"] else st["vtext"] or st["atext"])
            P.set(force, status, step=step, dl_detail=dtxt, dl=0.15 * st["fa"] + 0.85 * st["fv"])

        def vcb(f, text=""):
            st["fv"] = f * 0.97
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
            st["atext"] = "extracting audio"
            report(True)
            dl.extract_audio(d)
        st["fa"] = 1.0
        check()
        # --- transcribe
        tpath = d / "transcript.json"
        if not tpath.exists():
            cfg = settings.get_settings()
            eng = transcribe.resolve_engine(cfg["whisper_engine"], cfg["whisper_model"])
            st["phase"], st["ttext"] = "transcribe", f"Transcribing ({cfg['whisper_model']}, {eng})"
            P.set(True, "transcribing", tr_label=st["ttext"])
            report(True)
            t0 = time.time()

            def tcb(f):
                P.set(tr=f, tr_detail=f"{int(f * 100)}% · {int(time.time() - t0)}s")
                report()

            transcribe.transcribe(d / "audio.wav", tpath, cfg["whisper_model"], opts.get("language", "auto"),
                                  tcb, cancelled, cfg["whisper_engine"])
        P.set(True, tr=1.0, tr_detail="done")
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
        P.set(True, dl=1.0, dl_detail="done")
        tr = transcribe.load(tpath)
        # --- analyze
        cfg = settings.get_settings()
        provider = opts.get("ai_provider") or cfg["ai_provider"]
        P.set(True, "analyzing", step=f"Finding the best moments ({provider})")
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
            P.analysis(f, text)

        from .pipeline import providers as prov_mod
        used = prov_mod.canon(opts.get("ai_provider") or cfg["ai_provider"])
        db.update("projects", pid, ai_provider=used, ai_model=("" if used == "basic" else
                  cfg.get(prov_mod.model_key(used)) or prov_mod.DEFAULT_MODELS[used]))
        picks = pick.pick_clips(tr["words"], pr["duration_s"] or tr.get("duration", 0), d / "audio.wav", opts, cfg,
                                settings.anthropic_key(), settings.ollama_url(), acb, prow.get("title", ""),
                                d / "source.mp4", json.loads(prow.get("meta") or "{}"))
        check()
        if not picks:
            raise RuntimeError("The AI did not return any usable clips. Try again or change the clip length.")
        for old in db.q("SELECT id FROM clips WHERE project_id=?", (pid,)):
            snapshot_renders(old["id"])  # exports already made are kept, with their title/SEO snapshot
            (paths.DATA / "thumbs" / f"{old['id']}.jpg").unlink(missing_ok=True)
        db.ex("DELETE FROM clips WHERE project_id=?", (pid,))
        P.set(True, an=1.0, seo=1.0, step="Generating thumbnails")
        for ci, c in enumerate(picks):
            P.set(th=ci / len(picks))
            cid = db.new_id()
            th = thumb_for(cid, d / "source.mp4", (c["start"] + c["end"]) / 2)
            db.insert("clips", id=cid, project_id=pid, start_s=c["start"], end_s=c["end"], title=c["title"],
                      hook=c["hook"], score=c["score"], reason=c["reason"], hashtags=c["hashtags"],
                      description=c["description"], thumbnail_url=th, edit_spec={}, seo=c["seo"],
                      original={"start_s": c["start"], "end_s": c["end"], "title": c["title"], "hook": c["hook"],
                                "seo": c["seo"]}, created_at=db.now())
        setp("ready", "Done", 1.0, finished_at=time.time(), tasks=[])
    except (_Cancel, dl.Cancelled, transcribe.Cancelled):
        setp("cancelled", "Cancelled", finished_at=time.time())
    except pick.PickError as e:
        setp("error", "Analyzing", error=str(e), error_code="provider_failed", finished_at=time.time())
    except Exception as e:
        traceback.print_exc()
        setp("error", None, error=str(e)[:500] or e.__class__.__name__, finished_at=time.time())


def _project_loop():
    while True:
        pid = project_q.get()
        try:
            run_project(pid)
        except Exception:
            traceback.print_exc()


def backfill_originals() -> int:
    """Idempotent: clips without an `original` get it from their current values."""
    n = 0
    for c in db.q("SELECT id, start_s, end_s, title, hook, seo FROM clips WHERE original IS NULL OR original IN ('', '{}')"):
        try:
            seo = json.loads(c["seo"] or "{}")
        except Exception:
            seo = {}
        db.update("clips", c["id"], original={"start_s": c["start_s"], "end_s": c["end_s"], "title": c["title"],
                                              "hook": c["hook"], "seo": seo})
        n += 1
    return n


def default_spec(clip: dict | None = None) -> dict:
    """App defaults + the clip's template + the default brand kit; no saved edits. start/end = the AI's original."""
    c = None
    if clip:
        orig = json.loads(clip.get("original") or "{}")
        c = dict(clip, start_s=orig.get("start_s", clip["start_s"]), end_s=orig.get("end_s", clip["end_s"]),
                 hook=orig.get("hook", clip.get("hook")))
    return build_spec({}, c, default_kit())


def snapshot_renders(clip_id: str):
    c = db.one("SELECT title, hashtags, description, thumbnail_url, seo FROM clips WHERE id=?", (clip_id,))
    if not c:
        return
    snap = {"title": c["title"], "hashtags": json.loads(c["hashtags"] or "[]"), "description": c["description"],
            "seo": json.loads(c["seo"] or "{}") or None}
    for r in db.q("SELECT id FROM renders WHERE clip_id=?", (clip_id,)):
        db.update("renders", r["id"], snapshot=snap)


def repair_clip_titles() -> int:
    """Idempotent: strip hashtags from clip titles and fix 'N: ...' number titles (also inside stored SEO)."""
    from .pipeline import seo as seomod
    n = 0
    for c in db.q("SELECT id, title, hook, seo FROM clips"):
        title = seomod.clean_title(seomod.fix_number_title(c["title"]))
        hook = seomod.clean_title(c["hook"])
        fields = {}
        if title != c["title"]:
            fields["title"] = title
        if hook != c["hook"]:
            fields["hook"] = hook
        try:
            sv = json.loads(c["seo"] or "{}")
        except Exception:
            sv = {}
        changed = False
        for t in sv.get("titles", []) if isinstance(sv, dict) else []:
            fixed = seomod.fix_number_title(t["text"])
            if fixed != t["text"]:
                t["text"], changed = fixed, True
        if changed:
            fields["seo"] = sv
        if fields:
            db.update("clips", c["id"], **fields)
            n += 1
    return n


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
_cancelled_renders: set = set()


def cancel_render(rid: str):
    """Cancel a queued/running render (used by delete ?force=1)."""
    _cancelled_renders.add(rid)


def run_render(rid: str):
    r = db.one("SELECT * FROM renders WHERE id=?", (rid,))
    if not r or rid in _cancelled_renders:
        _cancelled_renders.discard(rid)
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
            render.run(cmd, out_dur, prog, lambda: rid in _cancelled_renders)
        except Exception:
            if rid in _cancelled_renders:
                raise
            if enc != "videotoolbox":
                raise
            print("VideoToolbox encode failed, falling back to libx264")
            render.run(render.swap_encoder(cmd, "x264"), out_dur, prog, lambda: rid in _cancelled_renders)
        (paths.DATA / "renders" / f"{rid}.srt").write_text(srt)
        shutil.rmtree(work, ignore_errors=True)
        db.update("renders", rid, status="done", progress=1.0, output_url=f"/media/renders/{rid}.mp4",
                  srt_url=f"/media/renders/{rid}.srt")
    except Exception as e:
        if rid in _cancelled_renders:  # cancelled by a delete: the row/files are removed by the caller
            _cancelled_renders.discard(rid)
            shutil.rmtree(paths.DATA / "tmp" / rid, ignore_errors=True)
            for ext in ("mp4", "srt"):
                (paths.DATA / "renders" / f"{rid}.{ext}").unlink(missing_ok=True)
            return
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
