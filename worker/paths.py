import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("SC_DATA_DIR", ROOT / "data"))
FONTS = Path(__file__).resolve().parent / "fonts"
TEMPLATES = Path(__file__).resolve().parent / "templates"
PY = ROOT / ".venv" / "bin" / "python"
if not PY.exists():  # container / system install: no project venv
    PY = Path(sys.executable)
FFMPEG = os.environ.get("FFMPEG") or (Path("/opt/homebrew/bin/ffmpeg").exists() and "/opt/homebrew/bin/ffmpeg") or shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FFPROBE = os.environ.get("FFPROBE") or (Path("/opt/homebrew/bin/ffprobe").exists() and "/opt/homebrew/bin/ffprobe") or shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"


def ensure_dirs():
    for p in ["projects", "renders", "thumbs", "assets/music", "assets/logo", "assets/broll",
              "assets/sticker", "assets/sfx", "tmp"]:
        (DATA / p).mkdir(parents=True, exist_ok=True)
