"""python -m worker.cli <url> [--clips 3] [--provider claude|ollama|heuristic]"""
import argparse
import json
import sys
import time

from . import assets, db, jobs, paths, settings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url", nargs="?")
    ap.add_argument("--repick", metavar="PROJECT_ID", help="re-run moment picking + SEO on an existing project")
    ap.add_argument("--clips", type=int, default=3)
    ap.add_argument("--length", default="auto")
    ap.add_argument("--provider", default=None, help="claude | ollama | basic (no AI)")
    a = ap.parse_args()
    a.clips_given = "--clips" in sys.argv
    db.init()
    assets.ensure_bundled_music()
    if a.repick:
        p = db.one("SELECT * FROM projects WHERE id=?", (a.repick,))
        if not p:
            sys.exit("No such project")
        o = json.loads(p["options"])
        if a.provider:
            o["ai_provider"] = a.provider
        if a.clips_given:
            o["max_clips"] = a.clips
        db.update("projects", a.repick, options=o, status="queued", progress=0, error="", cancel=0)
        import threading
        th = threading.Thread(target=jobs.run_project, args=(a.repick,))
        t0 = time.time()
        th.start()
        lastl = None
        while th.is_alive():
            q = db.one("SELECT status,step,progress FROM projects WHERE id=?", (a.repick,))
            line = f"{time.time() - t0:6.1f}s {q['progress'] * 100:5.1f}% {q['step']}"
            if q["step"] != (lastl or ("", ""))[1] if False else line.split("%")[1] != (lastl or "").split("%")[-1]:
                print(line, flush=True)
            lastl = line
            time.sleep(0.5)
        print(f"total {time.time() - t0:.1f}s")
        p = db.one("SELECT status,error FROM projects WHERE id=?", (a.repick,))
        if p["status"] != "ready":
            sys.exit(f"Failed: {p['error']}")
        for c in db.q("SELECT * FROM clips WHERE project_id=? ORDER BY score DESC", (a.repick,)):
            seo = json.loads(c["seo"])
            print(f"{c['id']} {c['start_s']:.0f}-{c['end_s']:.0f}s ({c['end_s'] - c['start_s']:.0f}s) | {c['title']} | {' '.join(seo['hashtags'][:6])}")
        return
    if not a.url:
        sys.exit("url or --repick required")
    pid = db.new_id()
    opts = {"clip_length": a.length, "max_clips": a.clips, "language": "auto", "ai_provider": a.provider}
    if a.provider in ("heuristic", "basic"):
        print("NOTE: using the Basic (no AI) picker (audio energy + hook words, no LLM).", file=sys.stderr)
    db.insert("projects", id=pid, youtube_url=a.url, status="queued", step="Queued", options=opts, created_at=db.now())
    last = None
    import threading
    t = threading.Thread(target=jobs.run_project, args=(pid,))
    t.start()
    while t.is_alive():
        p = db.one("SELECT status,step,progress FROM projects WHERE id=?", (pid,))
        line = f"{p['status']:<12} {p['progress'] * 100:5.1f}%  {p['step']}"
        if line != last:
            print(line, flush=True)
            last = line
        time.sleep(0.5)
    p = db.one("SELECT * FROM projects WHERE id=?", (pid,))
    if p["status"] != "ready":
        sys.exit(f"Failed: {p['status']}: {p['error']}")
    clips = db.q("SELECT * FROM clips WHERE project_id=? ORDER BY score DESC", (pid,))
    for c in clips:
        print(f"clip {c['id']} {c['start_s']:.1f}-{c['end_s']:.1f}s score={c['score']} {c['title']!r}")
    top = clips[0]
    rid = db.new_id()
    db.insert("renders", id=rid, clip_id=top["id"], status="queued", progress=0,
              spec=jobs.merged_spec(top), created_at=db.now())
    jobs.run_render(rid)
    r = db.one("SELECT * FROM renders WHERE id=?", (rid,))
    if r["status"] != "done":
        sys.exit(f"Render failed: {r['error']}")
    print(paths.DATA / "renders" / f"{rid}.mp4")


if __name__ == "__main__":
    main()
