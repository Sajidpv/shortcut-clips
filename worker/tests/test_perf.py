import hashlib
from pathlib import Path

from worker import settings, spec as sp
from worker.pipeline import overlay, render, transcribe

WORDS = [{"i": i, "w": w, "s": 0.2 + i * 0.4, "e": 0.5 + i * 0.4}
         for i, w in enumerate("this is a really amazing test of the system with many words to render".split())]


def test_engine_resolution(monkeypatch):
    monkeypatch.setattr(transcribe, "mlx_available", lambda: True)
    assert transcribe.resolve_engine("auto", "small") == "mlx"
    assert transcribe.resolve_engine("faster", "small") == "faster"
    assert transcribe.resolve_engine("auto", "distil-large-v3") == "faster"  # no mlx repo for it
    monkeypatch.setattr(transcribe, "mlx_available", lambda: False)
    assert transcribe.resolve_engine("auto", "small") == "faster" and transcribe.resolve_engine("mlx", "small") == "faster"
    assert transcribe.engines_available() == ["faster"]
    assert transcribe.MLX_REPOS["small"] == "mlx-community/whisper-small-mlx"


def test_encoder_args_and_swap(tmp_path):
    s = sp.build_spec({"start": 0, "end": 3, "captions": {"enabled": False}, "layout": {"mode": "center"}})
    ctx = render.Ctx(s, "src.mp4", 1920, 1080, WORDS, str(tmp_path / "o.mp4"), tmp_path, True, encoder="videotoolbox")
    cmd, *_ = render.prepare(ctx)
    assert "h264_videotoolbox" in cmd and "-allow_sw" in cmd and "libx264" not in cmd
    sw = render.swap_encoder(cmd, "x264")
    assert "libx264" in sw and "h264_videotoolbox" not in sw and "-allow_sw" not in sw and sw[-1] == cmd[-1]
    assert render.encoder_for("x264") == "x264"
    assert render.encoder_for("auto") in ("x264", "videotoolbox")


def test_settings_defaults():
    st = settings.get_settings()
    assert st["whisper_engine"] == "auto" and st["encoder"] == "auto"
    assert 1 <= st["render_concurrency"] <= 3


def test_parallel_overlay_matches_serial(tmp_path):
    s = sp.build_spec({"start": 0, "end": 6, "hook": {"enabled": True, "text": "Hook"}})
    W, H = 360, 640
    els = overlay.build_elements(s, WORDS, 6.0, W, H)
    a = overlay.render_track(els, 6.0, W, H, tmp_path / "a", parallel=False)
    b = overlay.render_track(els, 6.0, W, H, tmp_path / "b", parallel=True)
    la = [l.split("/")[-1] for l in a.read_text().splitlines()]
    lb = [l.split("/")[-1] for l in b.read_text().splitlines()]
    assert la == lb
    for f in (tmp_path / "a").glob("*.png"):
        assert hashlib.md5(f.read_bytes()).digest() == hashlib.md5((tmp_path / "b" / f.name).read_bytes()).digest()
    assert len(la) < 2 * len(overlay.timeline(els, 6.0)) + 3  # equal neighbours merged
