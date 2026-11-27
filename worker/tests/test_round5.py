import json
import stat
import sys
import types

import pytest
from fastapi.testclient import TestClient

from worker import db, jobs, main, paths, settings, setup_mgr
from worker.pipeline import pick, providers

client = TestClient(main.app)


def mk_render(rid, clip="c5", status="done"):
    db.insert("renders", id=rid, clip_id=clip, status=status, progress=1.0, spec={}, created_at=db.now())
    (paths.DATA / "renders").mkdir(parents=True, exist_ok=True)
    for ext in ("mp4", "srt"):
        (paths.DATA / "renders" / f"{rid}.{ext}").write_text("x")


def mk_clip(cid, pid="p5"):
    if not db.one("SELECT 1 FROM projects WHERE id=?", (pid,)):
        db.insert("projects", id=pid, youtube_url="u", status="ready", created_at=db.now())
    db.insert("clips", id=cid, project_id=pid, start_s=0, end_s=30, title="t", hook="h", score=1, reason="",
              hashtags=[], description="", edit_spec={}, seo={}, created_at=db.now())


def test_delete_render_and_busy_409_and_force():
    mk_render("r_done")
    assert client.delete("/renders/r_done").json() == {"ok": True}
    assert not (paths.DATA / "renders" / "r_done.mp4").exists()
    assert not db.one("SELECT 1 FROM renders WHERE id='r_done'")
    mk_render("r_busy", status="rendering")
    assert client.delete("/renders/r_busy").status_code == 409
    assert client.delete("/renders/r_busy?force=1").status_code == 200
    assert "r_busy" in jobs._cancelled_renders
    jobs._cancelled_renders.discard("r_busy")
    assert client.delete("/renders/nope").status_code == 404


def test_bulk_delete_renders():
    mk_render("b1")
    mk_render("b2", status="queued")
    out = client.post("/renders/delete", json={"ids": ["b1", "b2", "ghost"]}).json()
    assert out["deleted"] == ["b1"]
    assert {f["id"] for f in out["failed"]} == {"b2", "ghost"}
    out = client.post("/renders/delete", json={"ids": ["b2"], "force": True}).json()
    assert out["deleted"] == ["b2"]
    jobs._cancelled_renders.discard("b2")


def test_delete_clip_removes_renders_and_files():
    mk_clip("c5x")
    mk_render("rc1", clip="c5x")
    (paths.DATA / "thumbs").mkdir(parents=True, exist_ok=True)
    (paths.DATA / "thumbs" / "c5x.jpg").write_text("x")
    assert client.delete("/clips/c5x").json() == {"ok": True}
    assert not db.one("SELECT 1 FROM clips WHERE id='c5x'")
    assert not db.one("SELECT 1 FROM renders WHERE id='rc1'")
    assert not (paths.DATA / "thumbs" / "c5x.jpg").exists()
    assert not (paths.DATA / "renders" / "rc1.mp4").exists()
    assert client.delete("/clips/c5x").status_code == 404
    mk_clip("c5y")
    mk_render("rc2", clip="c5y", status="rendering")
    assert client.delete("/clips/c5y").status_code == 409
    assert client.delete("/clips/c5y?force=1").status_code == 200
    jobs._cancelled_renders.discard("rc2")


def test_provider_aliases_and_validation():
    assert providers.canon("claude") == "claude_api" and providers.canon("heuristic") == "basic"
    assert set(providers.ALL) == {"basic", "ollama", "claude_api", "claude_code", "openai", "gemini"}
    assert client.put("/settings", json={"ai_provider": "nonsense"}).status_code == 400
    assert client.put("/settings", json={"ai_provider": "openai"}).json()["ai_provider"] == "openai"
    assert client.put("/settings", json={"ai_provider": "claude"}).json()["ai_provider"] == "claude_api"
    client.put("/settings", json={"ai_provider": "basic"})
    st = client.get("/settings").json()
    assert st["openai_model"] == "gpt-4.1-mini" and st["gemini_model"] == "gemini-3.5-flash"
    assert st["claude_code_model"] == "sonnet" and "openai_key_set" in st and "gemini_key_set" in st
    assert not any("api_key" in k and not k.endswith("_set") for k in st)


def test_no_key_errors_have_codes(monkeypatch):
    monkeypatch.setattr(settings, "openai_key", lambda: "")
    monkeypatch.setattr(settings, "gemini_key", lambda: "")
    for prov in ("openai", "gemini"):
        r = client.post("/projects", json={"url": "https://youtu.be/jNQXAC9IVRw", "ai_provider": prov})
        assert r.status_code == 400 and r.json()["error_code"] == "provider_not_ready"
        assert r.json()["fix"]["item"] == prov
    with pytest.raises(pick.PickError, match="OpenAI API key"):
        providers.openai_json("p", {}, "m", "")
    with pytest.raises(pick.PickError, match="Gemini API key"):
        providers.gemini_json("p", {}, "m", "")
    monkeypatch.setattr(providers, "find_claude_bin", lambda: None)
    r = client.post("/projects", json={"url": "https://youtu.be/jNQXAC9IVRw", "ai_provider": "claude_code"})
    assert r.json()["error_code"] == "provider_not_ready" and r.json()["fix"]["action"] == "install_help"


def test_find_claude_bin_prefers_newest_extension(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.setattr(providers.Path, "home", staticmethod(lambda: tmp_path))
    for v in ("2.1.9", "2.1.332", "2.0.50"):
        d = tmp_path / f".vscode/extensions/anthropic.claude-code-{v}-darwin-arm64/resources/native-binary"
        d.mkdir(parents=True)
        (d / "claude").write_text("#!/bin/sh\n")
    assert "claude-code-2.1.332" in providers.find_claude_bin()


def fake_claude(tmp_path, body):
    f = tmp_path / "claude"
    f.write_text("#!/bin/sh\n" + body)
    f.chmod(f.stat().st_mode | stat.S_IEXEC)
    return str(f)


def test_claude_code_run_flags_env_and_parse(tmp_path, monkeypatch):
    out = tmp_path / "args.txt"
    payload = json.dumps({"type": "result", "is_error": False, "result": '```json\n{"ok": 1}\n```'})
    script = fake_claude(tmp_path, f"echo \"$@\" > {out}\nenv | grep -c KEY >> {out}\ncat <<'XEOF'\n{payload}\nXEOF\n")
    monkeypatch.setattr(providers, "find_claude_bin", lambda: script)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret2")
    assert providers.claude_code_run("hello", {"type": "object"}, "sonnet") == {"ok": 1}
    args = out.read_text()
    assert "-p" in args and "--output-format json" in args and "--model sonnet" in args
    assert "--no-session-persistence" in args and "--tools" in args
    assert args.strip().splitlines()[-1] == "0"  # no *KEY* variables reached the CLI


def test_claude_code_retry_on_bad_json_and_not_signed_in(tmp_path, monkeypatch):
    counter = tmp_path / "n"
    counter.write_text("0")
    good = json.dumps({"result": '{"a": 2}'})
    script = fake_claude(tmp_path, f"n=$(cat {counter}); echo $((n+1)) > {counter}\n"
                                   f"if [ \"$n\" = \"0\" ]; then echo '{{\"result\":\"not json at all\"}}'; "
                                   f"else echo '{good}'; fi\n")
    monkeypatch.setattr(providers, "find_claude_bin", lambda: script)
    assert providers.claude_code_json("p", {"type": "object"}, "sonnet") == {"a": 2}
    assert counter.read_text().strip() == "2"
    bad = fake_claude(tmp_path, "echo 'Not logged in. Please run /login' >&2\nexit 1\n")
    monkeypatch.setattr(providers, "find_claude_bin", lambda: bad)
    with pytest.raises(pick.PickError, match="signed in"):
        providers.claude_code_run("p", None)
    r = setup_mgr.provider_test("claude_code")
    assert not r["ok"] and settings.claude_code_status() == "not_signed_in"
    env = {"ffmpeg_ver": "8", "ytdlp_ver": "2026.11.1", "whisper_ok": True, "face_ok": True, "key_set": False,
           "claude_invalid": False, "music_ok": True,
           "ollama": {"installed": False, "up": False, "models": [], "model": "m"},
           "claude_code": {"bin": bad, "status": "not_signed_in", "version": "2.1"},
           "openai_key": False, "gemini_key": False}
    c = setup_mgr.checklist(env)
    item = next(i for i in c["items"] if i["id"] == "claude_code")
    assert item["status"] == "not_signed_in" and "claude_code" not in c["ready_providers"]
    setup_mgr._set_status("claude_code_status", "ok")
    env["claude_code"] = {"bin": bad, "status": None, "version": ""}
    assert next(i for i in setup_mgr.checklist({**env, "claude_code": {"bin": None, "status": None, "version": ""}})["items"]
                if i["id"] == "claude_code")["status"] == "not_installed"


def test_openai_mocked_stream(monkeypatch):
    chunks = [types.SimpleNamespace(choices=[types.SimpleNamespace(delta=types.SimpleNamespace(content=c))])
              for c in ('{"clips": [', '{"start": 1, "end": 31, "score": 80, "reason": "r", "topic": "t"}', ']}')]
    calls = {}

    class Completions:
        def create(self, **kw):
            calls.update(kw)
            return iter(chunks)

    fake = types.SimpleNamespace(
        OpenAI=lambda **k: types.SimpleNamespace(chat=types.SimpleNamespace(completions=Completions())),
        AuthenticationError=type("A", (Exception,), {}), APITimeoutError=type("T", (Exception,), {}),
        RateLimitError=type("R", (Exception,), {}), InternalServerError=type("I", (Exception,), {}),
        APIConnectionError=type("C", (Exception,), {}), APIError=type("E", (Exception,), {}))
    monkeypatch.setitem(sys.modules, "openai", fake)
    meter = pick.TokenMeter("pick", 100, None)
    out = providers.openai_json("p", pick.PICK_SCHEMA, "gpt-4.1-mini", "k", meter=meter)
    assert out["clips"][0]["topic"] == "t" and meter.n > 0
    assert calls["response_format"]["type"] == "json_schema" and calls["stream"] is True
    assert calls["model"] == "gpt-4.1-mini"
    monkeypatch.setattr(providers, "openai_json", lambda *a, **k: {"clips": []})
    monkeypatch.setattr(settings, "openai_key", lambda: "k")
    assert providers.llm_json("openai", "p", pick.PICK_SCHEMA, {"openai_model": "m"}) == {"clips": []}


def test_gemini_mocked_stream(monkeypatch):
    seen = {}

    class Models:
        def generate_content_stream(self, **kw):
            seen.update(kw)
            return iter([types.SimpleNamespace(text='{"titles": [], "description": "d", '),
                         types.SimpleNamespace(text='"hashtags": [], "keywords": []}')])

    class Client:
        def __init__(self, **k):
            self.models = Models()

    gen = types.ModuleType("google.genai")
    gen.Client = Client
    types_mod = types.SimpleNamespace(HttpOptions=lambda **k: None,
                                      GenerateContentConfig=lambda **k: types.SimpleNamespace(**k),
                                      ThinkingConfig=lambda **k: types.SimpleNamespace(**k),
                                      ThinkingLevel=types.SimpleNamespace(LOW="LOW"))
    errs = types.SimpleNamespace(ClientError=type("CE", (Exception,), {}), APIError=type("AE", (Exception,), {}))
    gen.types, gen.errors = types_mod, errs
    google = types.ModuleType("google")
    google.genai = gen
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", gen)
    out = providers.gemini_json("p", {"type": "object"}, "gemini-3.5-flash", "k")
    assert out["description"] == "d"
    assert seen["model"] == "gemini-3.5-flash" and seen["config"].response_mime_type == "application/json"
    assert seen["config"].thinking_config.thinking_level == "LOW" and seen["config"].max_output_tokens > 1500


def test_provider_used_by_picker_for_seo_and_pick(monkeypatch):
    import numpy as np
    words = [{"i": i, "w": "word.", "s": i * 5.0, "e": i * 5.0 + 0.3} for i in range(200)]
    monkeypatch.setattr(pick, "energy_profile", lambda p: np.random.default_rng(9).random(1000))
    used = []

    def fake(prov, prompt, schema, cfg, kind="pick", max_tokens=1500, prog=None):
        used.append((prov, kind))
        if kind == "pick":
            return {"clips": [{"start": 100, "end": 140, "score": 80, "reason": "r", "topic": "t"}]}
        return {}

    monkeypatch.setattr(providers, "llm_json", fake)
    res = pick.pick_clips(words, 1000.0, "x.wav", {"ai_provider": "gemini", "max_clips": 2, "clip_length": "30-60"},
                          {"gemini_model": "g"}, video_title="T")
    assert res and ("gemini", "pick") in used and ("gemini", "seo") in used


def test_health_and_setup_expose_new_providers(monkeypatch):
    monkeypatch.setattr(settings, "openai_key", lambda: "k")
    h = client.get("/health").json()
    assert "openai" in h["providers_available"] and "basic" in h["providers_available"]
    assert h["provider_labels"]["claude_code"].startswith("Claude (your Claude plan")
    ids = [i["id"] for i in client.get("/setup").json()["items"]]
    assert {"claude_code", "openai", "gemini"} <= set(ids)
    assert client.post("/setup/nothing/test", json={}).status_code == 404
    monkeypatch.setattr(settings, "gemini_key", lambda: "")
    assert client.post("/setup/gemini/test", json={}).json()["ok"] is False
