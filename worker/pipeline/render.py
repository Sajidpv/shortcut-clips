"""Builds and runs the ffmpeg command from an edit spec."""
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .. import paths
from ..spec import output_size
from . import audio as aud
from . import captions as cap
from . import cropath, overlay


@dataclass
class Ctx:
    spec: dict
    src_path: str
    src_w: int
    src_h: int
    words: list                      # clip-relative words [{i,w,s,e}]
    out_path: str
    workdir: Path
    has_audio: bool = True
    faces: dict | None = None        # facetrack JSON
    asset_path: callable = lambda aid: None
    asset_kind_path: callable = None  # unused hook
    music_path: str | None = None
    encoder: str = "x264"            # x264 | videotoolbox (already resolved, see encoder_for)
    extra: dict = field(default_factory=dict)


from . import framing
from .framing import crop_geom, even  # noqa: F401  (re-exported for tests)


import functools


@functools.lru_cache(maxsize=1)
def encoders_available() -> list:
    out = ["x264"]
    try:
        r = subprocess.run([paths.FFMPEG, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=20)
        if "h264_videotoolbox" in r.stdout:
            out.append("videotoolbox")
    except Exception:
        pass
    return out


def encoder_for(setting: str) -> str:
    """auto -> videotoolbox when ffmpeg has it, else x264."""
    av = encoders_available()
    if setting == "x264":
        return "x264"
    return "videotoolbox" if "videotoolbox" in av else "x264"


VT_QUALITY = 65


def video_args(encoder: str) -> list:
    if encoder == "videotoolbox":
        return ["-c:v", "h264_videotoolbox", "-q:v", str(VT_QUALITY), "-allow_sw", "1", "-realtime", "0",
                "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "30"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30"]


def swap_encoder(cmd: list, encoder: str) -> list:
    """Replace the video codec arguments of a prepared command (used for the x264 fallback)."""
    i = cmd.index("-c:v")
    j = cmd.index("-c:a")
    return cmd[:i] + video_args(encoder) + cmd[j:]


def _x(pane):
    return cropath.piecewise_expr(pane["keys"]) if len(pane.get("keys", [])) > 1 else f"{pane['x']:.1f}"


def layout_chain(ctx, W, H):
    """Returns filter-graph statements taking [src] to [lay]."""
    lay = ctx.spec["layout"]
    mode = lay.get("mode", "auto_face")
    sw, sh = ctx.src_w, ctx.src_h
    zoom = lay.get("zoom", 1.0)
    dur = float(ctx.spec["end"]) - float(ctx.spec["start"])
    pl = framing.plan(ctx.faces, mode, sw, sh, W, H, zoom, dur)
    ctx.extra["plan"] = pl
    if mode in ("center", "auto_face"):
        p = pl["pane"]
        return [f"[src]crop={p['cw']}:{p['ch']}:x='{_x(p)}':y={p['y']:.1f},scale={W}:{H}:flags=lanczos,setsar=1[lay]"]
    if mode == "fit_blur":
        return [
            "[src]split=2[bgs][fgs]",
            f"[bgs]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:6,eq=brightness=-0.08[bgb]",
            f"[fgs]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos[fgb]",
            "[bgb][fgb]overlay=(W-w)/2:(H-h)/2,setsar=1[lay]",
        ]
    hh = even(H // 2)
    hb = H - hh
    t, b = pl["top"], pl["bottom"]
    g = ["[src]split=2[s1][s2]",
         f"[s1]crop={t['cw']}:{t['ch']}:x='{_x(t)}':y={t['y']:.1f},scale={W}:{hh}:flags=lanczos[top]"]
    if b.get("fit"):  # single speaker: wide shot fitted over a blurred copy
        g += ["[s2]split=2[b1][b2]",
              f"[b1]scale={W}:{hb}:force_original_aspect_ratio=increase,crop={W}:{hb},boxblur=20:5[bbg]",
              f"[b2]scale={W}:{hb}:force_original_aspect_ratio=decrease:flags=lanczos[bfg]",
              "[bbg][bfg]overlay=(W-w)/2:(H-h)/2[bot]"]
    else:
        g.append(f"[s2]crop={b['cw']}:{b['ch']}:x='{_x(b)}':y={b['y']:.1f},scale={W}:{hb}:flags=lanczos[bot]")
    g.append("[top][bot]vstack=inputs=2,setsar=1[lay]")
    return g


def prepare(ctx: Ctx):
    """Returns (cmd, out_duration, srt_text, info)."""
    spec = ctx.spec
    W, H = output_size(spec)
    W, H = even(W), even(H)
    dur = float(spec["end"]) - float(spec["start"])
    if dur <= 0.2:
        raise ValueError("clip duration must be positive")
    a = spec["audio"]
    segs = aud.compute_keep_segments(ctx.words, dur, a.get("remove_silence"), a.get("remove_fillers"))
    ident = aud.is_identity(segs, dur)
    out_dur = aud.kept_duration(segs)
    # caption words: drop fillers when removing them, remap to output timeline
    cwords = ctx.words
    if a.get("remove_fillers"):
        cwords = [w for w in cwords if cap.clean_word(w["w"]) not in cap.FILLERS]
    owords = cwords if ident else aud.remap_words(cwords, segs)
    remap = (lambda t: t) if ident else (lambda t: aud.remap_time(t, segs))

    # --- overlay track
    els = overlay.build_elements(spec, owords, out_dur, W, H, ctx.asset_path, remap)
    concat = overlay.render_track(els, out_dur, W, H, ctx.workdir / "states")

    inputs = ["-ss", f"{spec['start']:.3f}", "-t", f"{dur:.3f}", "-i", ctx.src_path]
    n_in = 1
    g = ["[0:v]setpts=PTS-STARTPTS[src]"]
    g += layout_chain(ctx, W, H)
    vlast = "[lay]"
    g.append(f"{vlast}fps=30[lf]")
    vlast = "[lf]"
    if spec["effects"].get("auto_zoom"):
        z = "(1+0.10*lt(mod(t,6),2.5)*min(1,mod(t,6)/0.3))"
        g.append(f"{vlast}scale=w='{W}*{z}':h='{H}*{z}':eval=frame,crop={W}:{H}:x='(iw-{W})/2':y='(ih-{H})/2'[lz]")
        vlast = "[lz]"
    if not ident:
        g.append(f"{vlast}select='{aud.select_expr(segs)}',setpts=N/FRAME_RATE/TB[lc]")
        vlast = "[lc]"
    g.append(f"{vlast}format=yuv420p[vb]")
    vlast = "[vb]"
    # b-roll
    for bi, b in enumerate(spec.get("broll") or []):
        p = ctx.asset_path(b.get("asset_id"))
        if not p:
            continue
        s, e = remap(float(b["start"])), remap(float(b["end"]))
        if e <= s:
            continue
        if Path(p).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            inputs += ["-loop", "1", "-t", f"{e - s:.3f}", "-i", p]
        else:
            inputs += ["-t", f"{e - s:.3f}", "-i", p]
        g.append(f"[{n_in}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,"
                 f"fps=30,setpts=PTS-STARTPTS+{s:.3f}/TB[br{bi}]")
        g.append(f"{vlast}[br{bi}]overlay=0:0:enable='between(t,{s:.3f},{e:.3f})':eof_action=pass[vbr{bi}]")
        vlast = f"[vbr{bi}]"
        n_in += 1
    if concat:
        inputs += ["-f", "concat", "-safe", "0", "-i", str(concat)]
        g.append(f"[{n_in}:v]format=rgba[ov]")
        g.append(f"{vlast}[ov]overlay=0:0:format=auto:eof_action=repeat[vo]")
        vlast = "[vo]"
        n_in += 1
    if spec["effects"].get("progress_bar"):
        bh = max(4, int(H * 0.008))
        col = spec["effects"].get("progress_color", "#FFE600").lstrip("#")[:6]
        inputs += ["-f", "lavfi", "-t", f"{out_dur:.3f}", "-i", f"color=c=0x{col}:s={W}x{bh}:r=30"]
        g.append(f"{vlast}[{n_in}:v]overlay=x='-w+w*t/{out_dur:.3f}':y={H - bh}:eof_action=pass[vp]")
        vlast = "[vp]"
        n_in += 1
    g.append(f"{vlast}null[vout]")

    # --- audio
    if ctx.has_audio:
        ag = "[0:a]asetpts=PTS-STARTPTS"
        if not ident:
            ag += f",aselect='{aud.select_expr(segs)}',asetpts=N/SR/TB"
        g.append(ag + "[a_in]")
    else:
        inputs += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        g.append(f"[{n_in}:a]asetpts=PTS-STARTPTS" +
                 (f",aselect='{aud.select_expr(segs)}',asetpts=N/SR/TB" if not ident else "") + "[a_in]")
        n_in += 1
    music = spec["music"]
    has_music = bool(music.get("enabled") and ctx.music_path)
    midx = n_in
    if has_music:
        inputs += ["-stream_loop", "-1", "-ss", f"{float(music.get('offset', 0)):.2f}", "-i", ctx.music_path]
        n_in += 1
    g.append(aud.music_audio_graph(has_music, music, out_dur, a.get("normalize", True), "[a_in]", midx))

    script = ctx.workdir / "graph.txt"
    ctx.workdir.mkdir(parents=True, exist_ok=True)
    script.write_text(";\n".join(g))
    cmd = [paths.FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *inputs,
           "-filter_complex_script", str(script), "-map", "[vout]", "-map", "[aout]",
           *video_args(ctx.encoder),
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-t", f"{out_dur:.3f}",
           "-progress", "pipe:1", "-nostats", ctx.out_path]
    srt_words = cap.apply_edits(owords, spec["captions"].get("word_edits"), spec["captions"].get("uppercase", False))
    srt = cap.make_srt(srt_words, spec["captions"].get("words_per_line", 3))
    return cmd, out_dur, srt, {"size": (W, H), "segments": segs, "states": len(overlay.timeline(els, out_dur)) if els else 0}


def run(cmd, out_dur, progress_cb=None, cancelled=lambda: False):
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    err_buf = []
    import threading
    t = threading.Thread(target=lambda: err_buf.append(p.stderr.read()), daemon=True)
    t.start()
    for line in p.stdout:
        m = re.match(r"out_time_(?:us|ms)=(\d+)", line)
        if m and progress_cb:
            progress_cb(min(0.99, int(m.group(1)) / 1e6 / max(out_dur, 0.1)))
        if cancelled():
            p.kill()
            raise RuntimeError("cancelled")
    p.wait()
    t.join(2)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + (err_buf[0] if err_buf else "")[-800:])


def probe(path: str) -> dict:
    out = subprocess.run([paths.FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                         capture_output=True, text=True).stdout
    j = json.loads(out)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    return {"w": int(v["width"]), "h": int(v["height"]), "duration": float(j["format"].get("duration", 0)),
            "has_audio": any(s["codec_type"] == "audio" for s in j["streams"])}


def run_facetrack(video: str, start: float, end: float, out_json: str, timeout=300) -> dict | None:
    try:
        subprocess.run([str(paths.PY), "-m", "worker.pipeline.facetrack", video, str(start), str(end), out_json],
                       check=True, capture_output=True, timeout=timeout, cwd=str(paths.ROOT))
        return json.loads(Path(out_json).read_text())
    except Exception:
        return None
