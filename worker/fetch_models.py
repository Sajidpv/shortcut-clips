"""First-run model fetch: python -m worker.fetch_models [--check]

--check  exit 1 if the Whisper model or the face model is missing (no download)
default  download what is missing, with progress on the terminal
"""
import sys

import httpx

from . import db, settings, setup_mgr
from .pipeline import transcribe


def status():
    db.init()
    cfg = settings.get_settings()
    name = cfg["whisper_model"]
    eng = transcribe.resolve_engine(cfg["whisper_engine"], name)
    repo = setup_mgr.whisper_repo(name, eng)
    return {"whisper": (name, eng, repo, setup_mgr._hf_cached(repo)), "face": setup_mgr.FACE_MODEL.exists()}


def main():
    st = status()
    name, eng, repo, have = st["whisper"]
    if "--check" in sys.argv:
        sys.exit(0 if have and st["face"] else 1)
    if not st["face"]:
        print("Downloading the face detection model (0.2 MB)...", flush=True)
        setup_mgr.FACE_MODEL.parent.mkdir(parents=True, exist_ok=True)
        r = httpx.get(setup_mgr.FACE_MODEL_URL, follow_redirects=True, timeout=60)
        r.raise_for_status()
        setup_mgr.FACE_MODEL.write_bytes(r.content)
    if not have:
        print(f"Downloading the speech model '{name}' ({eng}) from Hugging Face. This happens once...", flush=True)
        from huggingface_hub import snapshot_download
        snapshot_download(repo)
    print("Models ready.")


if __name__ == "__main__":
    main()
