import json
import time
from contextlib import contextmanager

from worker import db, jobs
from worker.pipeline import pick, transcribe


def test_progress_weights_monotonic_and_tasks(monkeypatch):
    db.insert("projects", id="pg1", youtube_url="u", status="queued", created_at=db.now())
    P = jobs.Progress("pg1")
    P.last = -10
    P.set(True, "downloading", dl=0.5, dl_detail="10 MB of 20 MB")
    row = db.one("SELECT * FROM projects WHERE id='pg1'")
    assert abs(row["progress"] - 0.125) < 1e-6 and row["status"] == "downloading"
    tasks = json.loads(row["tasks"])
    assert [t["id"] for t in tasks] == ["download", "transcribe"] and tasks[0]["detail"] == "10 MB of 20 MB"
    P.set(True, dl=0.2)  # a stage never goes backwards
    assert P.v["dl"] == 0.5
    P.set(True, dl=1.0, tr=1.0)
    assert abs(P.overall - 0.6) < 1e-6
    P.analysis(0.66, "Scanning")
    assert abs(P.overall - 0.85) < 1e-6
    P.analysis(1.0, "SEO")
    P.set(True, th=1.0)
    assert 0.99 <= P.overall < 1.0


def test_progress_db_writes_throttled_to_4_per_second():
    db.insert("projects", id="pg2", youtube_url="u", status="queued", created_at=db.now())
    P = jobs.Progress("pg2")
    writes = []
    orig = db.update
    import worker.jobs as J
    J.db.update = lambda *a, **k: writes.append(1) or orig(*a, **k)
    try:
        t0 = time.time()
        while time.time() - t0 < 1.0:
            P.set(dl=min(1.0, (time.time() - t0)))
            time.sleep(0.005)
    finally:
        J.db.update = orig
    assert 2 <= len(writes) <= 5


def test_smooth_progress_never_ahead_or_backwards():
    seen = []
    sp = transcribe.SmoothProgress(lambda f: seen.append((time.time(), f)), dur=600.0, tick=0.05, window_s=30.0).start()
    time.sleep(0.4)
    sp.checkpoint(0.05)  # first real window done
    time.sleep(0.4)
    sp.checkpoint(0.10)
    time.sleep(0.3)
    sp.stop()
    vals = [v for _, v in seen]
    assert vals == sorted(vals)  # never backwards
    assert len(vals) >= 8  # moves between checkpoints
    assert max(vals) < 0.10 + 0.05 * 0.96 + 1e-9  # capped below the next expected checkpoint
    assert any(0.0 < v < 0.05 for v in vals) and any(0.05 < v < 0.10 for v in vals)


def test_timing_and_heartbeat():
    from worker import main
    p = {"status": "transcribing", "started_at": time.time() - 50, "finished_at": None, "progress": 0.25}
    t = main._timing(p)
    assert 49 <= t["elapsed_s"] <= 52 and 140 <= t["eta_s"] <= 160
    assert main._timing({**p, "status": "ready", "finished_at": p["started_at"] + 60, "progress": 1.0})["eta_s"] is None
    assert main._timing({"status": "queued", "started_at": None, "progress": 0})["eta_s"] is None


def test_sse_emits_at_least_once_per_second():
    import asyncio
    from worker import main

    state = {"n": 0}

    def getter():
        state["n"] += 1
        return {"status": "running" if state["n"] < 6 else "ready", "progress": 0.5}

    async def run():
        stamps = []
        async for _ in main.sse(getter, {"ready"}):
            stamps.append(time.time())
        return stamps
    stamps = asyncio.run(run())
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    assert len(stamps) >= 3 and max(gaps) < 1.6  # heartbeat even though the payload never changed


def test_ollama_streaming_reports_tokens_and_rate(monkeypatch):
    lines = [json.dumps({"message": {"content": "x"}, "done": False}) for _ in range(40)]
    lines.append(json.dumps({"message": {"content": "}"}, "done": True, "eval_count": 41}))
    lines[0] = json.dumps({"message": {"content": '{"clips": ['}, "done": False})
    body = ['{"clips": []}']

    class R:
        status_code = 200
        def iter_lines(self):
            for i, l in enumerate(lines):
                time.sleep(0.02)
                yield l
        def __enter__(self): return self
        def __exit__(self, *a): return False

    import httpx
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: R())
    seen = []
    # content is not valid JSON on purpose -> soft error, but progress must have been reported before that
    try:
        pick.ollama_json("p", "m", "http://x", pick.PICK_SCHEMA, 100, "10m", prog=lambda f, t: seen.append((f, t)))
    except pick.LlmSoftError:
        pass
    assert seen and all(0 <= f <= 1 for f, _ in seen)
    fr = [f for f, _ in seen]
    assert fr == sorted(fr) and "tokens" in seen[0][1] and "tok/s" in seen[0][1]


def test_ollama_stream_deadline(monkeypatch):
    class R:
        status_code = 200
        def iter_lines(self):
            while True:
                time.sleep(0.05)
                yield json.dumps({"message": {"content": "x"}, "done": False})
        def __enter__(self): return self
        def __exit__(self, *a): return False
    import httpx
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: R())
    import pytest
    with pytest.raises(pick.LlmSoftError):
        pick.ollama_json("p", "m", "http://x", pick.PICK_SCHEMA, 100, "10m", timeout=0.3)
