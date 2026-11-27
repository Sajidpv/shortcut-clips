"""Caption word handling: clip word list, edits, grouping, emoji, keywords, SRT."""
import re

FILLERS = {"um", "uh", "erm", "hmm", "umm", "uhh", "uh-huh", "hm", "mm"}
STOP = set("""a an the and or but so if then than that this these those is are was were be been being am do does did
have has had i you he she it we they me him her us them my your his its our their to of in on at for with from by as
about into over after before not no yes just very really like get got can could would should will shall may might
what which who whom when where why how all any some more most other such only own same too s t don now there here
up out off again once also oh well okay ok yeah going gonna""".split())

EMOJI_MAP = {
    "money": "💰", "dollar": "💵", "cash": "💵", "rich": "🤑", "fire": "🔥", "hot": "🔥", "love": "❤️",
    "heart": "❤️", "laugh": "😂", "funny": "😂", "haha": "😂", "crazy": "🤯", "mind": "🤯", "wow": "😮",
    "amazing": "🤩", "awesome": "🤩", "star": "⭐", "win": "🏆", "winner": "🏆", "trophy": "🏆",
    "time": "⏰", "clock": "⏰", "idea": "💡", "think": "🤔", "question": "❓", "secret": "🤫",
    "danger": "⚠️", "warning": "⚠️", "stop": "🛑", "sad": "😢", "cry": "😭", "angry": "😡",
    "happy": "😀", "smile": "😊", "party": "🎉", "celebrate": "🎉", "music": "🎵", "song": "🎵",
    "food": "🍔", "eat": "🍽️", "coffee": "☕", "car": "🚗", "phone": "📱", "computer": "💻",
    "game": "🎮", "rocket": "🚀", "fast": "⚡", "power": "⚡", "strong": "💪", "sleep": "😴",
    "scary": "😱", "shock": "😱", "dead": "💀", "die": "💀", "eyes": "👀", "look": "👀", "watch": "👀",
    "100": "💯", "perfect": "💯", "yes": "✅", "no": "❌", "wrong": "❌", "right": "✅", "brain": "🧠",
    "smart": "🧠", "world": "🌍", "earth": "🌍", "sun": "☀️", "rain": "🌧️", "gold": "🥇", "first": "🥇",
}


def clean_word(w: str) -> str:
    return re.sub(r"[^\w']", "", w.lower())


def merge_tokens(words: list) -> list:
    """Merge Whisper tokens that start with '-' or an apostrophe ("-nighters", "'s") into the previous word."""
    out = []
    for w in words:
        t = w["w"].strip()
        if out and t[:1] in ("-", "'", "\u2019") and len(t) > 0:
            out[-1] = {**out[-1], "w": out[-1]["w"] + t, "e": w["e"]}
        else:
            out.append({**w, "w": t})
    for i, w in enumerate(out):
        w["i"] = i
    return out


def build_clip_words(words: list, start: float, end: float) -> list:
    """Words overlapping [start,end], times relative to the clip start, index i within the clip."""
    out = []
    for w in words:
        if w["e"] <= start or w["s"] >= end:
            continue
        out.append({"i": len(out), "w": w["w"].strip(), "s": max(0.0, w["s"] - start),
                    "e": min(end - start, w["e"] - start)})
    return out


def apply_edits(words: list, edits: dict, uppercase: bool) -> list:
    """Return words with replacements applied; hidden ("") words are dropped (keep i)."""
    out = []
    for w in words:
        t = w["w"]
        e = (edits or {}).get(str(w["i"]))
        if e is not None:
            t = e
        if t == "":
            continue
        out.append({**w, "w": t.upper() if uppercase else t})
    return out


def is_keyword(word: str) -> bool:
    c = clean_word(word)
    if not c or c in STOP or c in FILLERS:
        return False
    if any(ch.isdigit() for ch in c):
        return True
    if word.strip().isupper() and len(c) > 2 and word.strip().isalpha():
        return True
    return len(c) >= 7


def group_words(words: list, per_line: int, max_gap: float = 0.9) -> list:
    """Group into caption groups of <= per_line words; break on sentence punctuation or long gaps."""
    per_line = max(1, int(per_line))
    groups, cur = [], []
    for w in words:
        if cur and (len(cur) >= per_line or w["s"] - cur[-1]["e"] > max_gap):
            groups.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?]$", w["w"]) and len(cur) >= 1:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def emoji_for_group(group: list):
    for w in group:
        e = EMOJI_MAP.get(clean_word(w["w"]))
        if e:
            return e
    return None


def _ts(t: float) -> str:
    t = max(0.0, t)
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def make_srt(words: list, per_line: int = 3) -> str:
    out = []
    for n, g in enumerate(group_words(words, per_line), 1):
        out.append(f"{n}\n{_ts(g[0]['s'])} --> {_ts(max(g[-1]['e'], g[0]['s'] + 0.2))}\n"
                   f"{' '.join(w['w'] for w in g)}\n")
    return "\n".join(out)
