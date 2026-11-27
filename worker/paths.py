import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("SC_DATA_DIR", ROOT / "data"))
FONTS = Path(__file__).resolve().parent / "fonts"
TEMPLATES = Path(__file__).resolve().parent / "templates"
PY = ROOT / ".venv" / "bin" / "python"
FFMPEG = os.environ.get("FFMPEG", "/opt/homebrew/bin/ffmpeg")
FFPROBE = os.environ.get("FFPROBE", "/opt/homebrew/bin/ffprobe")


def ensure_dirs():
    for p in ["projects", "renders", "thumbs", "assets/music", "assets/logo", "assets/broll",
              "assets/sticker", "assets/sfx", "tmp"]:
        (DATA / p).mkdir(parents=True, exist_ok=True)
