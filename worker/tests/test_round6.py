import base64
import json
import io
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from worker import db, jobs, main, paths, providers_api, settings
from worker.pipeline import download, pick, providers

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def tmp_env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ENV_FILE", tmp_path / ".env")
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(settings, "load_dotenv", lambda *a, **k: None)
    db.ex("DELETE FROM kv WHERE k LIKE 'provider_test_%'")


def test_list_shape_and_statuses():
    out = client.get("/providers").json()
    assert [p["id"] for p in out] == providers.ALL
    by = {p["id"]: p for p in out}
    for p in out:
        assert {"id", "label", "note", "status", "detail", "needs_key", "key_set", "model", "models_suggested",
                "last_test"} <= set(p)
    assert by["basic"]["status"] == "ready" and not by["basic"]["needs_key"]
    assert by["openai"]["status"] == "needs_key" and by["openai"]["needs_key"] and not by["openai"]["key_set"]
    assert by["gemini"]["model"] == "gemini-3.5-flash" and by["claude_code"]["model"] == "sonnet"
    assert "installed_models" in by["ollama"]
    assert client.get("/providers/nope").status_code == 404
    one = client.get("/providers/openai").json()
    assert one["config"]["model"] == "gpt-4.1-mini"


def test_put_config_model_and_key_never_returned_and_delete_key(tmp_path):
    r = client.put("/providers/openai", json={"model": "gpt-4.1", "api_key": "sk-test-123"}).json()
    assert r["model"] == "gpt-4.1" and r["key_set"] and r["status"] == "untested"
    assert "sk-test-123" not in json.dumps(client.get("/providers").json())
    assert "sk-test-123" not in json.dumps(client.get("/settings").json())
    assert "OPENAI_API_KEY" in (tmp_path / ".env").read_text()
    # only that provider's config changed
    assert client.get("/providers/gemini").json()["model"] == "gemini-3.5-flash"
    # empty key is ignored
    assert client.put("/providers/openai", json={"api_key": "  "}).json()["key_set"]
    d = client.delete("/providers/openai/key").json()
    assert not d["key_set"] and d["status"] == "needs_key"
    assert "OPENAI_API_KEY" not in (tmp_path / ".env").read_text()
    assert client.delete("/providers/basic/key").status_code == 400
    client.put("/providers/openai", json={"model": "gpt-4.1-mini"})


def test_basic_test_stores_last_test():
    r = client.post("/providers/basic/test").json()
    assert r["ok"] and r["latency_ms"] >= 0 and r["error"] == ""
    lt = client.get("/providers/basic").json()["last_test"]
    assert lt["ok"] and lt["at"] > 0


def test_no_key_and_invalid_key_messages(monkeypatch):
    for pid, text in (("openai", "No OpenAI API key"), ("gemini", "No Gemini API key"),
                      ("claude_api", "No Anthropic API key")):
        r = client.post(f"/providers/{pid}/test").json()
        assert not r["ok"] and text in r["error"]
        assert client.get(f"/providers/{pid}").json()["status"] == "needs_key"

    class Auth(pick.PickError):
        pass

    def reject(*a, **k):
        raise pick.PickError("OpenAI rejected the API key. Check it in Settings.")
    monkeypatch.setattr(providers, "openai_json", reject)
    r = client.post("/providers/openai/test", json={"api_key": "sk-fake"}).json()
    assert not r["ok"] and "rejected" in r["error"]
    # the fake key is not saved, and the failure shows up as status error once a key exists
    assert not client.get("/providers/openai").json()["key_set"]
    client.put("/providers/openai", json={"api_key": "sk-fake"})
    client.post("/providers/openai/test")
    p = client.get("/providers/openai").json()
    assert p["status"] == "error" and "rejected" in p["detail"] and p["last_test"]["ok"] is False
    client.delete("/providers/openai/key")


def test_valid_key_in_test_body_is_saved(monkeypatch):
    monkeypatch.setattr(providers, "gemini_json", lambda *a, **k: {"clips": [{"topic": "quit job"}]})
    r = client.post("/providers/gemini/test", json={"api_key": "AIza-good"}).json()
    assert r["ok"] and r["sample"] == "quit job"
    p = client.get("/providers/gemini").json()
    assert p["key_set"] and p["status"] == "ready"
    client.delete("/providers/gemini/key")


def test_claude_code_not_installed(monkeypatch):
    monkeypatch.setattr(providers, "find_claude_bin", lambda: None)
    p = client.get("/providers/claude_code").json()
    assert p["status"] == "not_installed" and p["install_help"]["npm"].startswith("npm install")


def test_default_marker_follows_settings():
    client.put("/settings", json={"ai_provider": "basic"})
    assert [p["id"] for p in client.get("/providers").json() if p["is_default"]] == ["basic"]


def mk_project_with_clip(pid="rp1", cid="rc1x"):
    db.insert("projects", id=pid, youtube_url="u", status="ready", options={"max_clips": 3, "clip_length": "auto"},
              created_at=db.now())
    db.insert("clips", id=cid, project_id=pid, start_s=0, end_s=30, title="Old title", hook="h", score=1, reason="",
              hashtags=["#a"], description="desc", edit_spec={}, seo={"titles": []}, created_at=db.now())


def test_repick_updates_options_and_validates(monkeypatch):
    mk_project_with_clip()
    monkeypatch.setattr(jobs.project_q, "put", lambda x: None)
    assert client.post("/projects/rp1/repick", json={}).status_code == 400
    assert client.post("/projects/rp1/repick", json={"ai_provider": "openai"}).json()["detail"].startswith("No OpenAI")
    r = client.post("/projects/rp1/repick", json={"ai_provider": "basic", "clip_length": "30-60", "max_clips": 4})
    assert r.status_code == 200 and r.json()["status"] == "queued"
    o = json.loads(db.one("SELECT options FROM projects WHERE id='rp1'")["options"])
    assert o["ai_provider"] == "basic" and o["clip_length"] == "30-60" and o["max_clips"] == 4
    assert client.post("/projects/rp1/repick", json={"ai_provider": "basic"}).status_code == 409  # now queued
    db.update("projects", "rp1", status="ready")
    assert client.post("/projects/rp1/repick", json={"ai_provider": "basic", "max_clips": 99}).status_code == 400


def test_renders_survive_repick_with_snapshot():
    mk_project_with_clip("rp2", "rc2x")
    db.insert("renders", id="rr1", clip_id="rc2x", status="done", progress=1.0, output_url="/media/renders/rr1.mp4",
              spec={}, created_at=db.now())
    jobs.snapshot_renders("rc2x")
    db.ex("DELETE FROM clips WHERE id='rc2x'")  # what a re-pick does to the old clips
    r = client.get("/renders/rr1").json()
    assert r["clip_title"] == "Old title" and r["hashtags"] == ["#a"] and r["output_url"].endswith("rr1.mp4")


def test_clip_seo_with_provider_override_validates_key():
    mk_project_with_clip("rp3", "rc3x")
    r = client.post("/clips/rc3x/seo", json={"ai_provider": "gemini"})
    assert r.status_code == 400 and r.json()["error_code"] == "provider_not_ready"
    ok = client.post("/clips/rc3x/seo", json={"ai_provider": "basic"})
    assert ok.status_code == 200 and len(ok.json()["titles"]) == 5


def test_project_json_has_provider_and_model():
    mk_project_with_clip("rp4", "rc4x")
    db.update("projects", "rp4", ai_provider="claude_code", ai_model="sonnet")
    p = client.get("/projects/rp4").json()
    assert p["ai_provider"] == "claude_code" and p["ai_model"] == "sonnet"


def test_create_project_accepts_mashup_mode_and_rejects_unknown_mode(monkeypatch):
    monkeypatch.setattr(jobs.project_q, "put", lambda x: None)
    body = {"url": "https://youtu.be/dQw4w9WgXcQ", "ai_provider": "basic", "output_mode": "mashup"}
    assert client.post("/projects", json={**body, "output_mode": "other"}).status_code == 400
    response = client.post("/projects", json=body)
    assert response.status_code == 200
    project = response.json()
    assert project["output_mode"] == "mashup" and project["mashup_url"] is None
    options = json.loads(db.one("SELECT options FROM projects WHERE id=?", (project["id"],))["options"])
    assert options["output_mode"] == "mashup"


def test_public_platform_urls_and_split_project_mode(monkeypatch):
    assert download.valid_url("https://youtu.be/dQw4w9WgXcQ")
    assert download.valid_url("https://www.facebook.com/reel/12345")
    assert download.valid_url("https://www.instagram.com/reel/abc/")
    assert not download.valid_url("http://127.0.0.1:8787/health")
    assert not download.valid_url("http://localhost/video")
    assert not download.valid_url("https://example.com/video")
    monkeypatch.setattr(jobs.project_q, "put", lambda x: None)
    monkeypatch.setattr(main, "check_provider", lambda *_: pytest.fail("Split mode must not require AI"))
    response = client.post("/projects", json={
        "url": "https://www.instagram.com/reel/abc/", "output_mode": "split", "max_clips": 3,
    })
    assert response.status_code == 200
    project = response.json()
    assert project["output_mode"] == "split" and project["split_count"] == 3 and project["split_parts"] == []


def test_mashup_command_concatenates_plain_segments_with_audio():
    cmd, duration = jobs.mashup_command(
        Path("/source.mp4"), Path("/mashup.mp4"),
        [{"start": 2, "end": 7, "score": 9}, {"start": 12, "end": 20, "score": 8}],
        True, "x264",
    )
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert duration == 13
    assert "trim=start=2.000:end=7.000" in graph
    assert "atrim=start=12.000:end=20.000" in graph
    assert "concat=n=2:v=1:a=1" in graph
    assert "drawtext" not in graph and "overlay" not in graph


def test_split_command_adds_a_title_card_at_the_start():
    cmd, duration = jobs.split_part_command(
        Path("/source.mp4"), Path("/title.png"), Path("/part.mp4"), 5, 15, False, "x264",
    )
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert duration == 10
    assert "trim=start=5.000:end=15.000" in graph
    assert "overlay=0:0:format=auto:enable='lt(t,3)'" in graph
    assert "Part" not in graph and "anullsrc" in graph


def test_original_backfill_and_clip_json_and_duplicate():
    mk_project_with_clip("rp5", "rc5x")
    assert client.get("/clips/rc5x").json()["original"] is None  # not yet captured
    assert jobs.backfill_originals() >= 1
    o = client.get("/clips/rc5x").json()["original"]
    assert o["title"] == "Old title" and o["start_s"] == 0 and o["end_s"] == 30 and "seo" in o and o["hook"] == "h"
    assert jobs.backfill_originals() == 0  # idempotent
    client.patch("/clips/rc5x", json={"title": "Edited"})
    assert client.get("/clips/rc5x").json()["original"]["title"] == "Old title"  # edits don't touch it
    dup = client.post("/clips/rc5x/duplicate").json()
    assert dup["original"]["title"] == "Old title"
    listed = client.get("/projects/rp5/clips").json()
    assert all(c["original"] for c in listed)


def test_clip_thumbnail_suggestions_can_be_selected_and_are_cleaned(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    db.init()
    mk_project_with_clip("thumb-project", "thumb-clip")
    source = tmp_path / "projects" / "thumb-project" / "source.mp4"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(b"video")

    def fake_ffmpeg(command, **kwargs):
        Path(command[-1]).write_bytes(b"jpeg")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(main.subprocess, "run", fake_ffmpeg)
    response = client.post("/clips/thumb-clip/thumbnail-suggestions")
    assert response.status_code == 200
    suggestions = response.json()["suggestions"]
    assert len(suggestions) == 6
    assert [s["index"] for s in suggestions] == list(range(6))
    assert all(0 < s["time_s"] < 30 for s in suggestions)
    assert client.get(suggestions[2]["url"]).content == b"jpeg"

    assert client.post("/clips/thumb-clip/thumbnail", json={"index": 6}).status_code == 400
    selected = client.post("/clips/thumb-clip/thumbnail", json={"index": 2})
    assert selected.status_code == 200
    assert selected.json()["thumbnail_url"].startswith("/media/thumbs/thumb-clip.jpg?v=")
    assert (tmp_path / "thumbs" / "thumb-clip.jpg").read_bytes() == b"jpeg"
    assert client.get(selected.json()["thumbnail_url"]).content == b"jpeg"

    assert client.delete("/clips/thumb-clip").status_code == 200
    assert not (tmp_path / "thumbs" / "thumb-clip.jpg").exists()
    assert not (tmp_path / "thumbs" / "thumb-clip-suggestions").exists()


@pytest.mark.parametrize(("provider", "key_method", "generator"), [
    ("openai", "openai_key", "generate_openai_thumbnail"),
    ("gemini", "gemini_key", "generate_gemini_thumbnail"),
])
def test_ai_thumbnail_generation_uses_selected_frame_and_saves_result(
    tmp_path, monkeypatch, provider, key_method, generator,
):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    db.init()
    mk_project_with_clip("ai-thumb-project", "ai-thumb-clip")
    reference = tmp_path / "thumbs" / "ai-thumb-clip-suggestions" / "4.jpg"
    reference.parent.mkdir(parents=True, exist_ok=True)
    reference.write_bytes(b"selected frame")
    output = io.BytesIO()
    main.Image.new("RGB", (128, 256), "red").save(output, format="JPEG")
    captured = {}

    def fake_generate(path, prompt):
        captured.update(path=path, prompt=prompt)
        return output.getvalue()

    monkeypatch.setattr(settings, key_method, lambda: "test-key")
    monkeypatch.setattr(main, generator, fake_generate)
    prompt = "Create a viral thumbnail for the selected title."
    response = client.post("/clips/ai-thumb-clip/thumbnail/generate",
                           json={"index": 4, "provider": provider, "prompt": prompt})

    assert response.status_code == 200
    assert captured == {"path": reference, "prompt": prompt}
    assert response.json()["thumbnail_url"].startswith("/media/thumbs/ai-thumb-clip.jpg?v=")
    with main.Image.open(tmp_path / "thumbs" / "ai-thumb-clip.jpg") as image:
        assert image.size == (128, 256)
        assert image.getpixel((0, 0))[0] > 200


def test_ai_thumbnail_generation_requires_key_and_selected_reference(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    db.init()
    mk_project_with_clip("ai-thumb-missing-project", "ai-thumb-missing-clip")
    monkeypatch.setattr(settings, "openai_key", lambda: "")
    no_key = client.post("/clips/ai-thumb-missing-clip/thumbnail/generate",
                         json={"index": 0, "provider": "openai", "prompt": "make a thumbnail"})
    assert no_key.status_code == 400
    monkeypatch.setattr(settings, "openai_key", lambda: "test-key")
    no_reference = client.post("/clips/ai-thumb-missing-clip/thumbnail/generate",
                               json={"index": 0, "provider": "openai", "prompt": "make a thumbnail"})
    assert no_reference.status_code == 409


def test_openai_image_edit_sends_selected_image_and_decodes_result(tmp_path, monkeypatch):
    import openai

    reference = tmp_path / "frame.jpg"
    reference.write_bytes(b"selected jpeg")
    captured = {}

    class FakeImages:
        def edit(self, **kwargs):
            image_name, image, mime_type = kwargs["image"]
            captured.update(kwargs, image_name=image_name, image_bytes=image.read(), mime_type=mime_type)
            return SimpleNamespace(data=[SimpleNamespace(b64_json=base64.b64encode(b"generated jpeg").decode())])

    monkeypatch.setattr(settings, "openai_key", lambda: "test-key")
    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: SimpleNamespace(images=FakeImages()))
    assert main.generate_openai_thumbnail(reference, "prompt") == b"generated jpeg"
    assert captured["image_name"] == "frame.jpg" and captured["image_bytes"] == b"selected jpeg"
    assert captured["mime_type"] == "image/jpeg" and captured["prompt"] == "prompt"
    assert captured["model"] == "gpt-image-2.6-sunburst" and captured["size"] == "1024x1536"


def test_gemini_image_edit_sends_selected_image_and_extracts_output(tmp_path, monkeypatch):
    from google import genai

    reference = tmp_path / "frame.jpg"
    reference.write_bytes(b"selected jpeg")
    captured = {}

    class FakeModels:
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            part = SimpleNamespace(inline_data=SimpleNamespace(data=b"generated png"))
            return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])

    monkeypatch.setattr(settings, "gemini_key", lambda: "test-key")
    monkeypatch.setattr(genai, "Client", lambda **kwargs: SimpleNamespace(models=FakeModels()))
    assert main.generate_gemini_thumbnail(reference, "prompt") == b"generated png"
    assert captured["model"] == "gemini-3.1-flash-image" and captured["contents"][1] == "prompt"
    assert captured["contents"][0].inline_data.data == b"selected jpeg"


def test_defaults_endpoint_uses_original_template_and_kit():
    mk_project_with_clip("rp6", "rc6x")
    jobs.backfill_originals()
    db.update("clips", "rc6x", start_s=5, end_s=12, edit_spec={"captions": {"size": 0.1, "template_id": "neon"},
                                                              "layout": {"mode": "split"}})
    d = client.get("/defaults?clip_id=rc6x").json()
    assert d["start"] == 0 and d["end"] == 30  # the AI's original trim, not the edited one
    assert d["captions"]["template_id"] == "bold_pop" and d["captions"]["size"] == 0.06
    assert d["layout"]["mode"] == "auto_face" and d["captions"]["word_edits"] == {}
    assert d["hook"]["text"] == "h" and d["music"]["enabled"] is False
    kit = client.post("/brand-kits", json={"name": "K", "handle": "@kit", "platform": "tiktok", "is_default": True,
                                           "defaults": {"captions": {"color": "#00FF00"}}}).json()
    d2 = client.get("/defaults?clip_id=rc6x").json()
    assert d2["handle"]["text"] == "@kit" and d2["handle"]["platform"] == "tiktok" and d2["captions"]["color"] == "#00FF00"
    client.delete(f"/brand-kits/{kit['id']}")
    assert client.get("/defaults").json()["layout"]["mode"] == "auto_face"
    assert client.get("/defaults?clip_id=ghost").status_code == 404
