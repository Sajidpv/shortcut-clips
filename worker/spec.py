"""Edit spec defaults, merging, templates."""
import copy
import json
from . import paths

DEFAULT_SPEC = {
    "start": 0.0, "end": 0.0, "aspect": "9:16",
    "layout": {"mode": "auto_face", "bg_color": "#000000", "zoom": 1.0},
    "captions": {
        "enabled": True, "template_id": "bold_pop", "font": "Montserrat-ExtraBold", "size": 0.06,
        "color": "#FFFFFF", "highlight_color": "#FFE600", "stroke_color": "#000000",
        "stroke_width": 0.006, "bg_box": False, "bg_color": "#000000AA", "uppercase": True,
        "words_per_line": 3, "x": 0.5, "y": 0.72, "animation": "pop", "auto_emoji": False,
        "keyword_highlight": True, "word_edits": {},
    },
    "hook": {"enabled": False, "text": "", "duration": 3.0, "style": "bar", "y": 0.12,
             "font": "Anton", "size": 0.05, "color": "#000000", "bg_color": "#FFFFFF"},
    "handle": {"enabled": False, "text": "", "platform": "youtube", "x": 0.5, "y": 0.92,
               "opacity": 0.85, "size": 0.03, "color": "#FFFFFF", "logo_asset_id": None},
    "texts": [], "stickers": [],
    "music": {"enabled": False, "asset_id": None, "volume": 0.15, "duck": True,
              "fade_in": 1.0, "fade_out": 1.5, "offset": 0.0},
    "effects": {"progress_bar": False, "progress_color": "#FFE600", "auto_zoom": False},
    "audio": {"remove_silence": False, "remove_fillers": False, "normalize": True},
    "broll": [],
    "export": {"resolution": "1080p"},
}

ASPECT_SIZES = {"9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350), "16:9": (1920, 1080)}


def deep_merge(base, over):
    """Dicts merge recursively, everything else (lists included) is replaced."""
    if not isinstance(base, dict) or not isinstance(over, dict):
        return copy.deepcopy(over)
    out = copy.deepcopy(base)
    for k, v in over.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_templates() -> list:
    out = []
    for f in sorted(paths.TEMPLATES.glob("*.json")):
        out.append(json.loads(f.read_text()))
    order = ["bold_pop", "karaoke", "minimal", "boxed", "neon", "typewriter", "two_tone", "big_hook"]
    out.sort(key=lambda t: order.index(t["id"]) if t["id"] in order else 99)
    return out


def get_template(tid: str):
    for t in load_templates():
        if t["id"] == tid:
            return t
    return None


def output_size(spec: dict) -> tuple:
    w, h = ASPECT_SIZES.get(spec.get("aspect", "9:16"), ASPECT_SIZES["9:16"])
    if spec.get("export", {}).get("resolution") == "720p":
        w, h = int(round(w * 2 / 3 / 2) * 2), int(round(h * 2 / 3 / 2) * 2)
    return w, h


def build_spec(saved: dict, clip: dict | None = None, brand_kit: dict | None = None) -> dict:
    """defaults + template + brand kit + saved edits."""
    spec = copy.deepcopy(DEFAULT_SPEC)
    saved = saved or {}
    if clip:
        spec["start"], spec["end"] = clip["start_s"], clip["end_s"]
        spec["hook"]["text"] = clip.get("hook") or ""
    if brand_kit:
        kd = copy.deepcopy(brand_kit.get("defaults") or {})
        spec = deep_merge(spec, kd)
        h = spec["handle"]
        if brand_kit.get("handle"):
            h["text"] = brand_kit["handle"]
            h["enabled"] = True
        if brand_kit.get("platform"):
            h["platform"] = brand_kit["platform"]
        if brand_kit.get("logo_asset_id"):
            h["logo_asset_id"] = brand_kit["logo_asset_id"]
        kd_handle = (brand_kit.get("defaults") or {}).get("handle", {})
        if "enabled" in kd_handle:
            h["enabled"] = kd_handle["enabled"]
    tid = (saved.get("captions") or {}).get("template_id") or \
        ((brand_kit or {}).get("defaults") or {}).get("captions", {}).get("template_id") or \
        spec["captions"]["template_id"]
    tpl = get_template(tid)
    if tpl:
        # template sits under brand kit colours? brand kit defaults win over template
        kit_caps = ((brand_kit or {}).get("defaults") or {}).get("captions", {})
        caps = deep_merge(tpl["spec"], kit_caps)
        spec["captions"] = deep_merge(spec["captions"], caps)
        spec["captions"]["template_id"] = tid
        if tpl.get("hook"):
            spec["hook"] = deep_merge(spec["hook"], tpl["hook"])
    spec = deep_merge(spec, saved)
    return spec
