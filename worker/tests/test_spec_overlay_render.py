import itertools
from pathlib import Path
import pytest
from worker import spec as sp
from worker.pipeline import overlay, render

WORDS = [{"i": i, "w": w, "s": 0.2 + i * 0.4, "e": 0.5 + i * 0.4}
         for i, w in enumerate("this is a really amazing test of the system".split())]


def test_deep_merge_preserves_unknown_and_replaces_lists():
    a = {"x": {"y": 1, "z": 2}, "l": [1, 2]}
    out = sp.deep_merge(a, {"x": {"y": 5}, "l": [9], "new": 1})
    assert out == {"x": {"y": 5, "z": 2}, "l": [9], "new": 1}


def test_build_spec_layers():
    kit = {"handle": "@me", "platform": "tiktok", "logo_asset_id": None, "defaults": {"captions": {"color": "#00FF00"}}}
    spec = sp.build_spec({"captions": {"size": 0.09, "template_id": "big_hook"}, "custom": 1},
                         {"start_s": 5, "end_s": 20, "hook": "HOOK"}, kit)
    assert spec["start"] == 5 and spec["handle"]["text"] == "@me" and spec["handle"]["platform"] == "tiktok"
    assert spec["captions"]["size"] == 0.09          # saved wins
    assert spec["captions"]["color"] == "#00FF00"    # kit beats template
    assert spec["captions"]["font"] == "Anton"       # template beats defaults
    assert spec["hook"]["enabled"] is True and spec["hook"]["text"] == "HOOK"
    assert spec["custom"] == 1


def test_eight_templates():
    assert len(sp.load_templates()) == 8


@pytest.mark.parametrize("aspect,res,size", [("9:16", "1080p", (1080, 1920)), ("1:1", "1080p", (1080, 1080)),
                                             ("4:5", "1080p", (1080, 1350)), ("16:9", "1080p", (1920, 1080)),
                                             ("9:16", "720p", (720, 1280))])
def test_output_sizes(aspect, res, size):
    s = sp.build_spec({"aspect": aspect, "export": {"resolution": res}})
    assert sp.output_size(s) == size


def make_spec(**kw):
    s = sp.build_spec({"start": 0, "end": 4, "aspect": "9:16", "hook": {"enabled": True, "text": "Hook"},
                       "handle": {"enabled": True, "text": "@x"},
                       "texts": [{"id": "t", "text": "T", "font": "Bebas-Neue", "size": 0.07, "color": "#fff",
                                  "bg_color": "#E11D48", "x": .5, "y": .3, "start": 0.5, "end": 2.0,
                                  "animation": "pop"}],
                       "stickers": [{"id": "s", "emoji": "🔥", "x": .8, "y": .2, "size": .1, "start": 1, "end": 2}]
                      , **kw})
    return s


def test_overlay_timeline_covers_duration_without_gaps():
    s = make_spec()
    els = overlay.build_elements(s, WORDS, 4.0, 1080, 1920)
    st = overlay.timeline(els, 4.0)
    assert st[0][0] == 0.0 and abs(st[-1][1] - 4.0) < 1e-6
    for a, b in zip(st, st[1:]):
        assert abs(a[1] - b[0]) < 1e-6
    # pop animation adds extra states for a word
    assert len(st) > len(WORDS)


def test_overlay_render_track(tmp_path):
    s = make_spec()
    els = overlay.build_elements(s, WORDS, 4.0, 360, 640)
    f = overlay.render_track(els, 4.0, 360, 640, tmp_path)
    txt = f.read_text()
    assert txt.startswith("ffconcat version 1.0") and "duration" in txt
    assert list(tmp_path.glob("s_*.png"))


@pytest.mark.parametrize("mode,aspect", list(itertools.product(["center", "auto_face", "fit_blur", "split"],
                                                               ["9:16", "1:1", "4:5", "16:9"])))
def test_render_command_builds(mode, aspect, tmp_path):
    s = make_spec(layout={"mode": mode}, aspect=aspect, music={"enabled": True},
                  effects={"progress_bar": True, "auto_zoom": True}, audio={"remove_silence": True})
    faces = {"width": 1920, "height": 1080, "samples": [
        {"t": 0, "faces": [{"cx": 0.3, "cy": 0.4, "w": 0.1}, {"cx": 0.7, "cy": 0.4, "w": 0.1}]},
        {"t": 0.5, "faces": [{"cx": 0.3, "cy": 0.4, "w": 0.1}]}]}
    ctx = render.Ctx(s, "src.mp4", 1920, 1080, WORDS, str(tmp_path / "o.mp4"), tmp_path, True, faces,
                     lambda a: None, music_path="m.m4a")
    cmd, dur, srt, info = render.prepare(ctx)
    assert info["size"] == sp.output_size(s)
    graph = (tmp_path / "graph.txt").read_text()
    assert "[vout]" in graph and "[aout]" in graph and "sidechaincompress" in graph and "loudnorm" in graph
    assert "overlay=x='-w+w*t/" in graph
    assert cmd[-1].endswith("o.mp4") and "+faststart" in cmd


def test_render_no_overlays_no_music(tmp_path):
    s = sp.build_spec({"start": 0, "end": 3, "captions": {"enabled": False}, "layout": {"mode": "center"}})
    ctx = render.Ctx(s, "src.mp4", 1920, 1080, WORDS, str(tmp_path / "o.mp4"), tmp_path, False)
    cmd, dur, srt, _ = render.prepare(ctx)
    assert "anullsrc" in " ".join(cmd) and "concat" not in cmd
