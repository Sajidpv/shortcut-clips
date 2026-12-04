import ipaddress
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from .. import paths

URL_RE = re.compile(
    r"^https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?(?:.*&)?v=[\w-]{6,}|shorts/[\w-]{6,}|live/[\w-]{6,})|youtu\.be/[\w-]{6,})",
    re.I)
MAX_DURATION = 3 * 3600


def valid_url(url: str) -> bool:
    value = (url or "").strip()
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        return False
    if parsed.scheme.lower() not in ("http", "https") or not host or parsed.username or parsed.password:
        return False
    if port not in (None, 80, 443):
        return False
    host = host.rstrip(".").lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".test", ".invalid")):
        return False
    try:
        if not ipaddress.ip_address(host).is_global:
            return False
    except ValueError:
        pass
    try:
        return any(extractor.suitable(value) for extractor in _video_extractors())
    except ImportError:
        return bool(URL_RE.match(value))


@lru_cache(maxsize=1)
def _video_extractors():
    from yt_dlp.extractor import gen_extractor_classes

    return tuple(extractor for extractor in gen_extractor_classes()
                 if extractor.IE_NAME.lower() != "generic")


class Cancelled(Exception):
    pass


def fmt_bytes(n: float) -> str:
    if n >= 1e9:
        return f"{n / 1e9:.1f} GB"
    if n >= 1e6:
        return f"{n / 1e6:.0f} MB" if n >= 1e8 else f"{n / 1e6:.1f} MB"
    if n >= 1e3:
        return f"{n / 1e3:.0f} KB"
    return f"{int(n)} B"


def fmt_eta(sec) -> str:
    if sec is None:
        return ""
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def progress_from_hook(d: dict):
    """yt-dlp progress dict -> (fraction 0..1 | None, human text). Falls back from total_bytes to the estimate to
    fragment_index/fragment_count (DASH/HLS downloads often have no byte total)."""
    done = d.get("downloaded_bytes") or 0
    total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
    frac = None
    if total:
        frac = min(1.0, done / total)
    elif d.get("fragment_count"):
        frac = min(1.0, (d.get("fragment_index") or 0) / d["fragment_count"])
        total = (done / frac) if frac > 0.02 else 0
    if d.get("status") == "finished":
        frac = 1.0
    parts = []
    if total and done:
        parts.append(f"{fmt_bytes(done)} of {fmt_bytes(total)}")
    elif done:
        parts.append(fmt_bytes(done))
    if d.get("speed"):
        parts.append(f"{fmt_bytes(d['speed'])}/s")
    eta = d.get("eta")
    if eta is None and total and d.get("speed") and done:
        eta = (total - done) / d["speed"]
    if eta is not None and frac is not None and frac < 1.0:
        parts.append(f"{fmt_eta(eta)} left")
    return frac, " · ".join(parts)


def _make_hook(progress_cb, cancelled):
    state = {}  # per file, so a two-stream download (video then audio) accumulates

    def hook(d):
        if cancelled():
            raise Cancelled()
        if not progress_cb or d.get("status") not in ("downloading", "finished"):
            return
        frac, text = progress_from_hook(d)
        state[d.get("filename", "")] = (d.get("downloaded_bytes") or 0,
                                        d.get("total_bytes") or d.get("total_bytes_estimate") or 0)
        if len(state) > 1:
            done = sum(v[0] for v in state.values())
            tot = sum(v[1] for v in state.values())
            if tot:
                frac = min(1.0, done / tot)
        if frac is not None:
            progress_cb(frac, text)

    return hook


def _make_pp_hook(progress_cb):
    def pp(d):
        if progress_cb and d.get("status") == "started" and "Merg" in str(d.get("postprocessor")):
            progress_cb(1.0, "Merging audio and video…")
    return pp


def _net_opts() -> dict:
    """Optional cloud settings: cookies file (written from YTDLP_COOKIES at startup) and proxy."""
    o = {}
    ck = paths.DATA / "cookies.txt"
    if ck.exists() and ck.stat().st_size > 0:
        o["cookiefile"] = str(ck)
    if os.environ.get("YTDLP_PROXY", "").strip():
        o["proxy"] = os.environ["YTDLP_PROXY"].strip()
    return o


def write_cookies_from_env() -> None:
    """If YTDLP_COOKIES (Netscape cookies.txt contents) is set, write it into the data dir. No-op otherwise."""
    txt = os.environ.get("YTDLP_COOKIES", "")
    if not txt.strip():
        return
    paths.DATA.mkdir(parents=True, exist_ok=True)
    f = paths.DATA / "cookies.txt"
    f.write_text(txt.replace("\r\n", "\n").strip() + "\n")
    try:
        f.chmod(0o600)
    except OSError:
        pass


def _opts(pdir, fmt, name, progress_cb, cancelled):
    return {"quiet": True, "no_warnings": True, "noplaylist": True, "format": fmt,
            "outtmpl": str(pdir / f"{name}.%(ext)s"), "concurrent_fragment_downloads": 8,
            "progress_hooks": [_make_hook(progress_cb, cancelled)],
            "postprocessor_hooks": [_make_pp_hook(progress_cb)],
            "ffmpeg_location": str(Path(paths.FFMPEG).parent), **_net_opts()}


def _clear(pdir, name):
    for f in pdir.glob(f"{name}.*"):
        f.unlink(missing_ok=True)


def fetch_info(url: str) -> dict:
    import yt_dlp
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True, **_net_opts()}) as y:
        try:
            return y.extract_info(url, download=False)
        except Exception as e:
            raise RuntimeError(f"Could not read that video: {str(e)[-300:]}")


def download(url: str, pdir: Path, progress_cb=None, cancelled=lambda: False) -> None:
    """Single combined download (video+audio) into source.mp4. progress_cb(fraction, text)."""
    import yt_dlp
    _clear(pdir, "source")
    fmt = ("bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1080][ext=mp4]+ba[ext=m4a]/"
           "bv*[height<=1080]+ba/b[height<=1080]/b")
    opts = _opts(pdir, fmt, "source", progress_cb, cancelled)
    opts["merge_output_format"] = "mp4"
    with yt_dlp.YoutubeDL(opts) as y:
        y.download([url])
    if not (pdir / "source.mp4").exists():
        cands = [p for p in pdir.glob("source.*") if p.suffix != ".part"]
        if not cands:
            raise RuntimeError("Download finished but no video file was produced")
        subprocess.run([paths.FFMPEG, "-y", "-loglevel", "error", "-i", str(cands[0]), "-c", "copy",
                        str(pdir / "source.mp4")], check=True)


def download_audio(url, pdir: Path, progress_cb=None, cancelled=lambda: False):
    import yt_dlp
    _clear(pdir, "audio_src")
    with yt_dlp.YoutubeDL(_opts(pdir, "bestaudio[ext=m4a]/bestaudio", "audio_src", progress_cb, cancelled)) as y:
        y.download([url])


def download_video_only(url, pdir: Path, progress_cb=None, cancelled=lambda: False):
    import yt_dlp
    _clear(pdir, "video_src")
    fmt = "bv*[height<=1080][vcodec^=avc1]/bv*[height<=1080][ext=mp4]/bv*[height<=1080]"
    with yt_dlp.YoutubeDL(_opts(pdir, fmt, "video_src", progress_cb, cancelled)) as y:
        y.download([url])


def merge_av(pdir: Path):
    """Mux video_src + audio_src into source.mp4 (stream copy; audio re-encoded to AAC if copy fails)."""
    v = next((f for f in pdir.glob("video_src.*") if f.suffix != ".part"), None)
    a = next((f for f in pdir.glob("audio_src.*") if f.suffix != ".part"), None)
    if not v or not a:
        raise RuntimeError("missing split streams")
    out = pdir / "source.mp4"
    for acodec in ("copy", "aac"):
        r = subprocess.run([paths.FFMPEG, "-y", "-loglevel", "error", "-i", str(v), "-i", str(a), "-map", "0:v:0",
                            "-map", "1:a:0", "-c:v", "copy", "-c:a", acodec, "-movflags", "+faststart", str(out)],
                           capture_output=True)
        if r.returncode == 0:
            v.unlink(missing_ok=True)
            return
    raise RuntimeError("merge failed")


def extract_audio(pdir: Path):
    src = next((f for f in pdir.glob("audio_src.*") if f.suffix != ".part"), pdir / "source.mp4")
    subprocess.run([paths.FFMPEG, "-y", "-loglevel", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
                    str(pdir / "audio.wav")], check=True)
