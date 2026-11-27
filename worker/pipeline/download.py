import re
import subprocess
from pathlib import Path

from .. import paths

URL_RE = re.compile(
    r"^https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?(?:.*&)?v=[\w-]{6,}|shorts/[\w-]{6,}|live/[\w-]{6,})|youtu\.be/[\w-]{6,})",
    re.I)
MAX_DURATION = 3 * 3600


def valid_url(url: str) -> bool:
    return bool(URL_RE.match((url or "").strip()))


class Cancelled(Exception):
    pass


def fetch_info(url: str) -> dict:
    import yt_dlp
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True}) as y:
        try:
            return y.extract_info(url, download=False)
        except Exception as e:
            raise RuntimeError(f"Could not read that video: {str(e)[-300:]}")


def download(url: str, pdir: Path, progress_cb=None, cancelled=lambda: False) -> None:
    import yt_dlp

    def hook(d):
        if cancelled():
            raise Cancelled()
        if d.get("status") == "downloading" and progress_cb:
            tot = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if tot:
                progress_cb(d.get("downloaded_bytes", 0) / tot)

    for stale in pdir.glob("source.*"):
        stale.unlink(missing_ok=True)
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True,
            "format": "bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
            "merge_output_format": "mp4", "outtmpl": str(pdir / "source.%(ext)s"),
            "progress_hooks": [hook], "ffmpeg_location": str(Path(paths.FFMPEG).parent)}
    with yt_dlp.YoutubeDL(opts) as y:
        y.download([url])
    if not (pdir / "source.mp4").exists():
        cands = [p for p in pdir.glob("source.*") if p.suffix != ".part"]
        if not cands:
            raise RuntimeError("Download finished but no video file was produced")
        subprocess.run([paths.FFMPEG, "-y", "-loglevel", "error", "-i", str(cands[0]), "-c", "copy",
                        str(pdir / "source.mp4")], check=True)


def extract_audio(pdir: Path):
    subprocess.run([paths.FFMPEG, "-y", "-loglevel", "error", "-i", str(pdir / "source.mp4"), "-vn", "-ac", "1",
                    "-ar", "16000", str(pdir / "audio.wav")], check=True)
