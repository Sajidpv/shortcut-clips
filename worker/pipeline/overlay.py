"""Pillow overlay track: timeline of visual states rendered to transparent PNGs + ffconcat list."""
import functools
import hashlib
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from .. import paths
from . import captions as cap

FONT_FILES = {
    "Montserrat-ExtraBold": ("Montserrat-ExtraBold.ttf", {"wght": 800}),
    "Bebas-Neue": ("Bebas-Neue.ttf", {}),
    "Anton": ("Anton.ttf", {}),
    "Poppins-Bold": ("Poppins-Bold.ttf", {}),
    "Inter-Bold": ("Inter-Bold.ttf", {"wght": 700, "opsz": 14}),
    "Permanent-Marker": ("Permanent-Marker.ttf", {}),
}
FALLBACKS = ["/System/Library/Fonts/Supplemental/Impact.ttf",
             "/System/Library/Fonts/Supplemental/Arial Black.ttf",
             "/System/Library/Fonts/Helvetica.ttc"]
EXTRA_FONTS = {"Impact": FALLBACKS[0], "Arial-Black": FALLBACKS[1]}
EMOJI_FONT = "/System/Library/Fonts/Apple Color Emoji.ttc"
POP = [0.75, 1.15, 1.05, 1.0]
BOUNCE = [-0.35, -0.2, 0.08, 0.0]
STEP = 0.06


def list_fonts() -> list:
    names = [n for n, (f, _) in FONT_FILES.items() if (paths.FONTS / f).exists()]
    names += [n for n, p in EXTRA_FONTS.items() if os.path.exists(p)]
    return names


@functools.lru_cache(maxsize=128)
def get_font(name: str, px: int):
    px = max(6, int(px))
    path, axes = None, {}
    if name in FONT_FILES and (paths.FONTS / FONT_FILES[name][0]).exists():
        path, axes = str(paths.FONTS / FONT_FILES[name][0]), FONT_FILES[name][1]
    elif name in EXTRA_FONTS and os.path.exists(EXTRA_FONTS[name]):
        path = EXTRA_FONTS[name]
    if path is None:
        for p in FALLBACKS:
            if os.path.exists(p):
                path = p
                break
    if path is None:
        return ImageFont.load_default(px)
    f = ImageFont.truetype(path, px)
    if axes:
        try:
            ax = f.get_variation_axes()
            vals = []
            for a in ax:
                nm = a["name"].decode() if isinstance(a["name"], bytes) else a["name"]
                key = "wght" if "eight" in nm else ("opsz" if "ptical" in nm else nm)
                vals.append(axes.get(key, a["default"]))
            f.set_variation_by_axes(vals)
        except Exception:
            pass
    return f


def parse_color(c, alpha_mul: float = 1.0):
    if not c:
        return (0, 0, 0, 0)
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    a = int(c[6:8], 16) if len(c) >= 8 else 255
    return (r, g, b, int(a * alpha_mul))


@functools.lru_cache(maxsize=512)
def emoji_img(ch: str, size: int):
    try:
        f = ImageFont.truetype(EMOJI_FONT, 160)
        im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((100, 100), ch, font=f, embedded_color=True, anchor="mm")
        bb = im.getbbox()
        if bb:
            im = im.crop(bb)
        s = size / max(im.size)
        return im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    except Exception:
        return Image.new("RGBA", (size, size), (0, 0, 0, 0))


@functools.lru_cache(maxsize=2048)
def word_tile(text, font_name, px, color, stroke_color, sw):
    font = get_font(font_name, px)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    bb = d.textbbox((0, 0), text, font=font, stroke_width=sw)
    pad = 2
    tile = Image.new("RGBA", (bb[2] - bb[0] + 2 * pad, bb[3] - bb[1] + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(tile).text((-bb[0] + pad, -bb[1] + pad), text, font=font, fill=color,
                              stroke_width=sw, stroke_fill=stroke_color)
    return tile


def paste_center(img: Image.Image, tile: Image.Image, cx: float, cy: float, scale: float = 1.0, alpha: float = 1.0):
    if scale != 1.0:
        tile = tile.resize((max(1, int(tile.width * scale)), max(1, int(tile.height * scale))), Image.LANCZOS)
    if alpha < 1.0:
        tile = tile.copy()
        a = tile.getchannel("A").point(lambda v: int(v * alpha))
        tile.putalpha(a)
    x, y = int(round(cx - tile.width / 2)), int(round(cy - tile.height / 2))
    # clip
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1, sy1 = min(tile.width, img.width - x), min(tile.height, img.height - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    crop = tile.crop((sx0, sy0, sx1, sy1))
    img.alpha_composite(crop, dest=(x + sx0, y + sy0))


def rounded_box(w, h, color, radius=None):
    t = Image.new("RGBA", (max(1, int(w)), max(1, int(h))), (0, 0, 0, 0))
    ImageDraw.Draw(t).rounded_rectangle((0, 0, t.width - 1, t.height - 1),
                                        radius=radius if radius is not None else h * 0.25, fill=color)
    return t


def anim_steps(t, start, anim):
    """Quantised animation phase index 0..3 (3 = settled)."""
    if anim in ("pop", "bounce", "fade"):
        return min(3, int(max(0.0, t - start) / STEP))
    return 3


def anim_breaks(start, anim):
    if anim in ("pop", "bounce", "fade"):
        return [start + STEP * k for k in range(4)]
    return [start]


def wrap_text(text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if cur and font.getlength(trial) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines or [""]


# ---------------------------------------------------------------- elements
class CaptionEl:
    def __init__(self, cfg, words, W, H):
        self.c, self.W, self.H = cfg, W, H
        words = cap.apply_edits(words, cfg.get("word_edits"), cfg.get("uppercase", True))
        self.groups = cap.group_words(words, cfg.get("words_per_line", 3))
        self.anim = cfg.get("animation", "pop")
        self.spans = []
        for gi, g in enumerate(self.groups):
            nxt = self.groups[gi + 1][0]["s"] if gi + 1 < len(self.groups) else 1e9
            self.spans.append((g[0]["s"], min(nxt, g[-1]["e"] + 0.5)))
        self.px = max(8, int(cfg.get("size", 0.06) * H))

    def breaks(self):
        out = []
        for g, (a, b) in zip(self.groups, self.spans):
            out += [a, b]
            for w in g:
                out += anim_breaks(w["s"], self.anim) if self.anim in ("pop", "bounce") else [w["s"]]
        return out

    def params(self, t):
        for gi, (a, b) in enumerate(self.spans):
            if a <= t < b:
                g = self.groups[gi]
                ai = 0
                for k, w in enumerate(g):
                    if w["s"] <= t:
                        ai = k
                return ("cap", gi, ai, anim_steps(t, g[ai]["s"], self.anim))
        return None

    def _layout(self, g, font, px=None):
        px = px or self.px
        sw = int(round(self.c.get("stroke_width", 0) * self.H * px / self.px))
        # slot = glyph advance + stroke on both sides + tile padding, so strokes of neighbours never touch
        widths = [font.getlength(w["w"]) + 2 * sw + px * 0.06 for w in g]
        space = px * 0.22 + 2 * sw
        maxw = self.W * 0.9
        total = sum(widths) + space * (len(g) - 1)
        if total <= maxw or len(g) < 2:
            return [list(range(len(g)))], widths, space
        half = (len(g) + 1) // 2
        return [list(range(half)), list(range(half, len(g)))], widths, space

    def draw(self, img, p):
        _, gi, ai, ph = p
        g, c = self.groups[gi], self.c
        px = self.px
        font = get_font(c["font"], px)
        lines, widths, space = self._layout(g, font, px)
        widest = max(sum(widths[i] for i in l) + space * (len(l) - 1) for l in lines)
        if widest > self.W * 0.88:
            px = max(8, int(px * self.W * 0.88 / widest))
            font = get_font(c["font"], px)
            lines, widths, space = self._layout(g, font, px)
        sw = int(round(c.get("stroke_width", 0) * self.H * px / px))
        base = parse_color(c["color"])
        hi = parse_color(c["highlight_color"])
        stroke = parse_color(c["stroke_color"])
        lh = px * 1.3
        total_h = lh * len(lines)
        cy0 = c["y"] * self.H - total_h / 2 + lh / 2
        for li, idxs in enumerate(lines):
            lw = sum(widths[i] for i in idxs) + space * (len(idxs) - 1)
            cy = cy0 + li * lh
            if c.get("bg_box"):
                box = rounded_box(lw + px * 0.8, lh * 1.0, parse_color(c.get("bg_color", "#000000AA")),
                                  radius=px * 0.35)
                paste_center(img, box, c["x"] * self.W, cy)
            x = c["x"] * self.W - lw / 2
            for i in idxs:
                w = g[i]
                wcx = x + widths[i] / 2
                x += widths[i] + space
                if self.anim == "typewriter" and i > ai:
                    continue
                col, scale, dy = base, 1.0, 0.0
                if c.get("keyword_highlight") and cap.is_keyword(w["w"]):
                    col = hi
                if self.anim in ("pop", "bounce") and i == ai:
                    col = hi
                    if self.anim == "pop":
                        scale = POP[ph]
                    else:
                        dy = BOUNCE[ph] * px
                elif self.anim == "karaoke" and i <= ai:
                    col = hi
                tile = word_tile(w["w"], c["font"], px, col, stroke, sw)
                paste_center(img, tile, wcx, cy + dy, scale)
        if c.get("auto_emoji"):
            e = cap.emoji_for_group(g)
            if e:
                paste_center(img, emoji_img(e, int(px * 1.8)), c["x"] * self.W,
                             cy0 - lh * 0.5 - px * 1.1)


class BoxTextEl:
    """Hook title and text layers."""
    def __init__(self, cfg, W, H, start, end, anim="none", kind="text"):
        self.c, self.W, self.H, self.s, self.e, self.anim, self.kind = cfg, W, H, start, end, anim, kind

    def breaks(self):
        return [self.s, self.e] + anim_breaks(self.s, self.anim)

    def params(self, t):
        if self.s <= t < self.e:
            return (self.kind, id(self), anim_steps(t, self.s, self.anim))
        return None

    def tile(self):
        c = self.c
        px = max(8, int(c.get("size", 0.05) * self.H))
        font = get_font(c.get("font", "Anton"), px)
        style = c.get("style", "bar") if self.kind == "hook" else "box"
        lines = wrap_text(c.get("text", ""), font, self.W * 0.84)
        lh = px * 1.25
        tw = max(font.getlength(l) for l in lines)
        padx, pady = px * 0.6, px * 0.35
        bg = parse_color(c.get("bg_color")) if c.get("bg_color") else None
        w, h = int(tw + padx * 2), int(lh * len(lines) + pady * 2)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        if bg and bg[3] > 0 and style != "plain":
            radius = h / 2 if style == "pill" else px * 0.25
            out.alpha_composite(rounded_box(w, h, bg, radius))
        d = ImageDraw.Draw(out)
        col = parse_color(c.get("color", "#FFFFFF"))
        sw = max(0, int(px * 0.08)) if (style == "plain" or not bg or bg[3] == 0) else 0
        for i, l in enumerate(lines):
            d.text((w / 2, pady + lh * i + lh / 2), l, font=font, fill=col, anchor="mm",
                   stroke_width=sw, stroke_fill=(0, 0, 0, 255))
        return out

    def draw(self, img, p):
        ph = p[2]
        scale = POP[ph] if self.anim == "pop" else 1.0
        dy = BOUNCE[ph] * self.H * 0.04 if self.anim == "bounce" else 0
        alpha = (0.25, 0.5, 0.8, 1.0)[ph] if self.anim == "fade" else 1.0
        paste_center(img, self._t or self.tile(), self.c["x"] * self.W, self.c["y"] * self.H + dy, scale, alpha)

    _t = None


class StickerEl:
    def __init__(self, st, W, H, s, e, asset_path):
        self.st, self.W, self.H, self.s, self.e, self.path = st, W, H, s, e, asset_path

    def breaks(self):
        return [self.s, self.e] + anim_breaks(self.s, "pop")

    def params(self, t):
        return ("st", id(self), anim_steps(t, self.s, "pop")) if self.s <= t < self.e else None

    def draw(self, img, p):
        size = max(8, int(self.st.get("size", 0.1) * self.H))
        tile = None
        if self.path and os.path.exists(self.path):
            im = Image.open(self.path).convert("RGBA")
            s = size / max(im.size)
            tile = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
        elif self.st.get("emoji"):
            tile = emoji_img(self.st["emoji"], size)
        if tile:
            paste_center(img, tile, self.st["x"] * self.W, self.st["y"] * self.H, POP[p[2]])


def draw_platform_icon(platform: str, s: int) -> Image.Image:
    """Original simple glyphs (not brand artwork)."""
    S = s * 4
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if platform == "youtube":
        d.rounded_rectangle((0, S * 0.18, S, S * 0.82), radius=S * 0.22, fill=(230, 30, 30, 255))
        d.polygon([(S * 0.4, S * 0.35), (S * 0.4, S * 0.65), (S * 0.68, S * 0.5)], fill=(255, 255, 255, 255))
    elif platform == "tiktok":
        d.rounded_rectangle((0, 0, S, S), radius=S * 0.22, fill=(15, 15, 15, 255))
        for off, col in ((-0.03, (37, 244, 238, 255)), (0.03, (254, 44, 85, 255)), (0, (255, 255, 255, 255))):
            ox = S * off
            d.ellipse((S * 0.28 + ox, S * 0.55, S * 0.5 + ox, S * 0.77), fill=col)
            d.rectangle((S * 0.46 + ox, S * 0.2, S * 0.54 + ox, S * 0.66), fill=col)
            d.polygon([(S * 0.54 + ox, S * 0.2), (S * 0.74 + ox, S * 0.34), (S * 0.54 + ox, S * 0.34)], fill=col)
    elif platform == "instagram":
        d.rounded_rectangle((0, 0, S, S), radius=S * 0.28, fill=(214, 41, 118, 255))
        d.rounded_rectangle((0, S * 0.5, S, S), radius=S * 0.28, fill=(250, 126, 30, 255))
        d.rounded_rectangle((0, 0, S, S * 0.55), radius=S * 0.28, fill=(150, 47, 191, 255))
        d.rounded_rectangle((S * 0.18, S * 0.18, S * 0.82, S * 0.82), radius=S * 0.2, outline="white", width=int(S * 0.07))
        d.ellipse((S * 0.34, S * 0.34, S * 0.66, S * 0.66), outline="white", width=int(S * 0.07))
        d.ellipse((S * 0.66, S * 0.24, S * 0.74, S * 0.32), fill="white")
    elif platform == "x":
        d.rounded_rectangle((0, 0, S, S), radius=S * 0.22, fill=(15, 15, 15, 255))
        d.line((S * 0.27, S * 0.27, S * 0.73, S * 0.73), fill="white", width=int(S * 0.09))
        d.line((S * 0.73, S * 0.27, S * 0.27, S * 0.73), fill="white", width=int(S * 0.09))
    else:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    return im.resize((s, s), Image.LANCZOS)


class HandleEl:
    def __init__(self, cfg, W, H, dur, logo_path):
        self.c, self.W, self.H, self.dur, self.logo = cfg, W, H, dur, logo_path

    def breaks(self):
        return [0.0, self.dur]

    def params(self, t):
        return ("handle",)

    def draw(self, img, p):
        c = self.c
        px = max(8, int(c.get("size", 0.03) * self.H))
        font = get_font("Poppins-Bold", px)
        text = c.get("text", "")
        icon = None
        if self.logo and os.path.exists(self.logo):
            im = Image.open(self.logo).convert("RGBA")
            s = px * 1.5 / im.height
            icon = im.resize((max(1, int(im.width * s)), int(px * 1.5)), Image.LANCZOS)
        elif c.get("platform", "none") != "none":
            icon = draw_platform_icon(c["platform"], int(px * 1.5))
        gap = px * 0.4
        tw = font.getlength(text) if text else 0
        iw = icon.width if icon else 0
        total = iw + (gap if icon and text else 0) + tw
        h = int(px * 1.7)
        tile = Image.new("RGBA", (int(total + 8), h), (0, 0, 0, 0))
        x = 4
        if icon:
            tile.alpha_composite(icon, (x, (h - icon.height) // 2))
            x += iw + gap
        if text:
            ImageDraw.Draw(tile).text((x, h / 2), text, font=font, fill=parse_color(c.get("color", "#FFFFFF")),
                                      anchor="lm", stroke_width=max(1, px // 14), stroke_fill=(0, 0, 0, 200))
        paste_center(img, tile, c["x"] * self.W, c["y"] * self.H, 1.0, float(c.get("opacity", 0.85)))


# ---------------------------------------------------------------- timeline
def build_elements(spec, words, dur, W, H, asset_path=lambda aid: None, remap=lambda t: t):
    """words: output-timeline caption words. Returns list of elements."""
    els = []
    c = spec["captions"]
    if c.get("enabled") and words:
        els.append(CaptionEl(c, words, W, H))
    h = spec["hook"]
    if h.get("enabled") and h.get("text"):
        hc = dict(h, x=0.5, y=h.get("y", 0.12))
        hc["text"] = h["text"]
        els.append(BoxTextEl(hc, W, H, 0.0, min(dur, float(h.get("duration", 3.0))), "pop", "hook"))
    for t in spec.get("texts", []):
        s, e = remap(float(t.get("start", 0))), remap(float(t.get("end", dur)))
        if e > s and t.get("text"):
            els.append(BoxTextEl(t, W, H, s, e, t.get("animation", "none"), "text"))
    for st in spec.get("stickers", []):
        s, e = remap(float(st.get("start", 0))), remap(float(st.get("end", dur)))
        if e > s:
            els.append(StickerEl(st, W, H, s, e, asset_path(st.get("asset_id")) if st.get("asset_id") else None))
    hd = spec["handle"]
    if hd.get("enabled") and (hd.get("text") or hd.get("logo_asset_id")):
        els.append(HandleEl(hd, W, H, dur, asset_path(hd.get("logo_asset_id")) if hd.get("logo_asset_id") else None))
    for el in els:
        if isinstance(el, BoxTextEl):
            el._t = el.tile()
    return els


def timeline(els, dur, min_step=0.03):
    pts = {0.0, dur}
    for el in els:
        for b in el.breaks():
            if 0 < b < dur:
                pts.add(round(b, 3))
    pts = sorted(pts)
    clean = [pts[0]]
    for p in pts[1:]:
        if p - clean[-1] >= min_step or p == dur:
            if p == dur and p - clean[-1] < min_step and len(clean) > 1:
                clean[-1] = p
            else:
                clean.append(p)
    if clean[-1] != dur:
        clean.append(dur)
    states = []
    for a, b in zip(clean, clean[1:]):
        mid = (a + b) / 2
        key = tuple(el.params(mid) for el in els)
        states.append((a, b, key, mid))
    return states


_G = {}


def _init_worker(els, W, H):
    _G.update(els=els, W=W, H=H)


def _draw_state(args):
    """Render one state to PNG (runs in a worker process)."""
    key, f = args
    img = Image.new("RGBA", (_G["W"], _G["H"]), (0, 0, 0, 0))
    for el, p in zip(_G["els"], key):
        if p is not None:
            el.draw(img, p)
    img.save(f, compress_level=1)
    return f


def render_track(els, dur, W, H, workdir: Path, parallel: bool = True):
    """Write PNG states + ffconcat. Identical states share one PNG, equal neighbours are merged, states are
    drawn in a process pool. Returns concat path (None if nothing to draw)."""
    if not els:
        return None
    workdir.mkdir(parents=True, exist_ok=True)
    states = timeline(els, dur)
    blank = workdir / "blank.png"
    entries = []  # [file, duration]
    todo = {}
    for a, b, key, mid in states:
        if all(k is None for k in key):
            f = blank
        else:
            hk = hashlib.md5(repr(key).encode()).hexdigest()[:12]
            f = workdir / f"s_{hk}.png"
            if f not in todo:
                todo[f] = key
        if entries and entries[-1][0] == f:
            entries[-1][1] += b - a
        else:
            entries.append([f, b - a])
    if any(e[0] == blank for e in entries):
        Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(blank, compress_level=1)
    jobs = [(k, f) for f, k in todo.items()]
    import os
    workers = min(6, max(1, (os.cpu_count() or 2) - 2))
    if parallel and len(jobs) >= 24 and workers > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(els, W, H)) as ex:
            list(ex.map(_draw_state, jobs, chunksize=max(1, len(jobs) // (workers * 4))))
    else:
        _init_worker(els, W, H)
        for j in jobs:
            _draw_state(j)
    lines = ["ffconcat version 1.0"]
    for f, d in entries:
        lines.append(f"file '{f}'\nduration {d:.3f}")
    lines.append(f"file '{entries[-1][0]}'")
    out = workdir / "overlay.ffconcat"
    out.write_text("\n".join(lines) + "\n")
    return out
