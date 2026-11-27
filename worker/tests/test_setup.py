from worker import setup_mgr as sm, settings

BASE = {"ffmpeg_ver": "8.1", "ytdlp_ver": "2026.11.23", "whisper_ok": True, "face_ok": True, "key_set": False,
        "claude_invalid": False, "music_ok": True,
        "claude_code": {"bin": "/x/claude", "status": "ok", "version": "2.1"}, "openai_key": True, "gemini_key": True,
        "ollama": {"installed": True, "up": True, "models": ["qwen2.5:7b"], "model": "qwen2.5:7b"}}


def item(cl, i):
    return next(x for x in cl["items"] if x["id"] == i)


def cl(**over):
    env = {**BASE, **over}
    return sm.checklist(env)


def test_all_ready():
    c = cl(key_set=True)
    assert all(i["status"] == "ok" for i in c["items"])
    assert set(c["ready_providers"]) >= {"basic", "claude_api", "claude_code", "openai", "gemini", "ollama"} and c["can_start"]


def test_ollama_states():
    o = lambda **k: {**BASE["ollama"], **k}
    assert item(cl(ollama=o(installed=False, up=False, models=[])), "ollama")["status"] == "not_installed"
    ni = item(cl(ollama=o(installed=False, up=False, models=[])), "ollama")
    assert ni["actions"] == ["install_help"] and ni["install_help"]["brew"] == "brew install ollama"
    assert item(cl(ollama=o(up=False, models=[])), "ollama")["status"] == "not_running"
    mm = cl(ollama=o(models=[]))
    assert item(mm, "ollama")["status"] == "model_missing" and item(mm, "ollama")["actions"] == ["pull"]
    assert "ollama" not in mm["ready_providers"] and mm["can_start"]
    assert item(cl(ollama=o(models=["qwen2.5:7b-instruct-q4_K_M"])), "ollama")["status"] == "ok"


def test_ollama_downloading_shows_running_task():
    t = sm.Task("ollama_pull", "qwen2.5:7b")
    t.progress = 0.4
    sm._tasks[t.id] = t
    try:
        c = cl(ollama={**BASE["ollama"], "models": []})
        o = item(c, "ollama")
        assert o["status"] == "downloading" and o["progress"] == 0.4 and o["task_id"] == t.id
    finally:
        del sm._tasks[t.id]


def test_missing_things_and_can_start():
    c = cl(ffmpeg_ver="", whisper_ok=False, face_ok=False, music_ok=False, claude_invalid=True, key_set=True)
    assert item(c, "ffmpeg")["status"] == "missing" and not c["can_start"]
    assert item(c, "whisper")["status"] == "missing" and "download" in item(c, "whisper")["actions"]
    assert "downloads on first use" in item(c, "whisper")["detail"]
    assert item(c, "face_model")["actions"] == ["download"] and item(c, "music")["actions"] == ["generate"]
    assert item(c, "claude")["status"] == "invalid" and "claude" not in c["ready_providers"]
    assert item(cl(key_set=False), "claude")["status"] == "missing"


def test_ytdlp_outdated():
    assert item(cl(ytdlp_ver="2025.01.01"), "ytdlp")["status"] == "outdated"
    assert item(cl(ytdlp_ver="2026.11.23"), "ytdlp")["status"] == "ok"


def test_one_task_per_kind_and_target():
    import threading
    gate = threading.Event()
    t1 = sm.start_task("music_generate", "x-test", lambda t: gate.wait(5))
    t2 = sm.start_task("music_generate", "x-test", lambda t: None)
    assert t1.id == t2.id and t1.status == "running"
    gate.set()
    t1_thread_done = False
    for _ in range(50):
        import time
        time.sleep(0.05)
        if t1.status != "running":
            t1_thread_done = True
            break
    assert t1_thread_done and t1.status == "done" and t1.progress == 1.0
    t3 = sm.start_task("music_generate", "x-test", lambda t: (_ for _ in ()).throw(RuntimeError("boom")))
    for _ in range(50):
        time.sleep(0.05)
        if t3.status != "running":
            break
    assert t3.status == "error" and "boom" in t3.error


def test_task_detail_text():
    t = sm.Task("x", "y")
    t._last = (t._last[0] - 2, 0)
    t.set_bytes(1.2e9, 4.7e9)
    assert "1.2 GB of 4.7 GB" in t.detail and "/s" in t.detail and "left" in t.detail
    assert abs(t.progress - 1.2 / 4.7) < 1e-6


def test_install_help_and_models_recommended():
    assert sm.INSTALL_HELP["url"] == "https://ollama.com/download"
    assert {m["name"] for m in sm.RECOMMENDED} >= {"qwen2.5:7b", "qwen2.5:3b", "llama3.1:8b", "qwen2.5:14b"}
