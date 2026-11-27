"""SEO pack: validation/normalisation, YouTube-autocomplete trend grounding, template fallback, regeneration."""
import json
import re
import threading
import time

STYLES = ["simple", "hook", "clickbait", "question", "number"]
MAX_TITLE = 70
DEFAULT_TAGS = ["#shorts", "#viral", "#fyp", "#trending", "#youtubeshorts", "#foryou", "#explore",
                "#mustwatch", "#learnontiktok", "#fun"]
SEO_PROPS = {
    "titles": {"type": "array", "items": {"type": "object", "properties": {
        "style": {"type": "string", "enum": STYLES}, "text": {"type": "string"}}, "required": ["style", "text"]}},
    "description": {"type": "string"},
    "hashtags": {"type": "array", "items": {"type": "string"}},
    "keywords": {"type": "array", "items": {"type": "string"}},
}
SEO_SCHEMA = {"type": "object", "properties": SEO_PROPS, "required": ["titles", "description", "hashtags", "keywords"]}

SEO_INSTRUCTIONS = (
    "For each clip also write an `seo` object: (1) `titles`: exactly 5 options with styles simple, hook, clickbait, "
    "question, number; each at most 70 characters INCLUDING exactly 2 trending hashtags at the end (e.g. 'He Quit His "
    "Job For This #shorts #money'); (2) `description`: 150-300 words, hook first line, keyword-rich natural summary in "
    "2-3 short paragraphs, a call to action (like/subscribe/comment question), then a final line with the hashtags, no "
    "keyword stuffing; (3) `hashtags`: exactly 10, lowercase, no spaces, mix of popular and niche; (4) `keywords`: "
    "exactly 10 YouTube tags/search phrases including long-tail ones. Prefer the 'currently searched phrases' when "
    "they fit the clip.")


def norm_tag(t) -> str:
    t = re.sub(r"[^0-9a-z_]", "", str(t).lower().replace(" ", ""))
    return "#" + t if t else ""


def _lst(x):
    return list(x) if isinstance(x, (list, tuple)) else []


def norm_tags(tags, n=10, pad=()) -> list:
    tags = _lst(tags)
    out = []
    for t in list(tags or []) + list(pad) + (DEFAULT_TAGS if not pad else []):
        t = norm_tag(t)
        if t and t not in out:
            out.append(t)
        if len(out) == n:
            break
    return out


def norm_keywords(kws, n=10, pad=()) -> list:
    kws = _lst(kws)
    out = []
    for k in list(kws or []) + list(pad):
        k = re.sub(r"\s+", " ", str(k).replace("#", "")).strip().lower()
        if k and k not in out:
            out.append(k)
        if len(out) == n:
            break
    fillers = ["shorts", "viral video", "trending now", "must watch", "best moments", "youtube shorts",
               "short video", "funny moments", "learn something new", "daily shorts"]
    for f in fillers:
        if len(out) >= n:
            break
        if f not in out:
            out.append(f)
    return out[:n]


def clean_title(t) -> str:
    """Card/clip title: no hashtags anywhere, single spaces."""
    t = re.sub(r"\s*#\w+", "", str(t or ""))
    return re.sub(r"\s{2,}", " ", t).strip(" -–—:,")


def fix_number_title(t: str) -> str:
    """'5: The Most Chaotic Heist' -> '5 Most Chaotic Heist' (no bare leading 'N:')."""
    m = re.match(r"^\s*(\d+)\s*[:\-–—]\s*(.+)$", str(t or ""), re.S)
    if not m:
        return t
    rest = re.sub(r"^(the|these|those)\s+", "", m.group(2).strip(), flags=re.I)
    return f"{m.group(1)} {rest}"


def fit_title(text: str, tags: list) -> str:
    """Body + exactly 2 hashtags, total <= 70 chars."""
    body = re.sub(r"(\s*#\w+)+\s*$", "", str(text or "")).strip()
    t2 = " ".join(tags[:2])
    room = MAX_TITLE - len(t2) - 1
    if len(body) > room:
        cut = body[:room]
        if " " in cut and body[room] != " ":
            cut = cut.rsplit(" ", 1)[0]
        body = cut.rstrip(" ,;:-–—.")
    return f"{body} {t2}".strip()


def title_tags(text: str, hashtags: list) -> list:
    found = [norm_tag(m) for m in re.findall(r"#\w+", str(text or ""))]
    out = []
    for t in found + hashtags:
        if t and t not in out:
            out.append(t)
    return out[:2] if len(out) >= 2 else (out + DEFAULT_TAGS)[:2]


def word_count(s: str) -> int:
    return len(re.findall(r"\S+", s))


def fit_description(desc: str, hashtags: list, keywords: list, title: str) -> str:
    desc = re.sub(r"\n[ \t]*(#\w+[ \t]*)+\s*$", "", str(desc or "").strip()).strip()
    sents = re.split(r"(?<=[.!?])\s+", desc)
    # trim to <= 290 body words at a sentence boundary
    kept, n = [], 0
    for s in sents:
        w = word_count(s)
        if n + w > 290 and kept:
            break
        kept.append(s)
        n += w
    body = " ".join(kept)
    if word_count(body) > 290:
        body = " ".join(body.split()[:290])
    pads = [
        f"If you enjoyed this, hit like and subscribe for more short videos about {keywords[0] if keywords else 'this topic'}.",
        f"This clip covers {', '.join(keywords[:3])} and shows why people keep searching for it." if keywords else "",
        "Watch the full video for the complete story and every detail you might have missed.",
        "Share it with a friend who needs to see this, and tell us in the comments what you would do differently.",
        f"New short clips are posted regularly, so follow along for more about {keywords[1] if len(keywords) > 1 else 'this'}.",
        "Save this video so you can come back to it later, and let us know your thoughts below.",
    ]
    i = 0
    while word_count(body) < 150 and i < 60:
        p = pads[i % len(pads)]
        if p and p not in body:
            body += ("\n\n" if i == 0 else " ") + p
        elif word_count(body) < 150:
            body += f" More about {keywords[(i % max(1, len(keywords)))] if keywords else title}."
        i += 1
    return body.strip() + "\n\n" + " ".join(hashtags)


def _clip_tag(text, hashtags, anchors, generic):
    taken = set(anchors[:1])
    for m in re.findall(r"#\w+", str(text or "")):
        t = norm_tag(m)
        if t and t not in taken and t not in generic:
            return t
    for t in hashtags:
        if t not in taken and t not in generic and t not in anchors:
            return t
    for t in anchors[1:] + list(generic):
        if t not in taken:
            return t
    return "#shorts"


def normalize_seo(raw, clip_title="", clip_hook="", selected=1, trend_sources=None, kw_hint=(),
                  anchors=None, generic=None) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    anchors = [a for a in (anchors or []) if a]
    gen = list(generic or DEFAULT_TAGS)
    hashtags = norm_tags(anchors[:3] + _lst(raw.get("hashtags")), 10, gen)
    anchor_kw = [a[1:] for a in anchors[:3]]
    keywords = norm_keywords(anchor_kw + _lst(raw.get("keywords")), 10, kw_hint)
    by_style = {}
    ordered = []
    for t in _lst(raw.get("titles")):
        if isinstance(t, dict) and t.get("text"):
            ordered.append(t)
            by_style.setdefault(str(t.get("style", "")).lower(), t)
    titles, used = [], set()
    base = clip_title or clip_hook or "Watch this"
    for idx, st in enumerate(STYLES):
        t = by_style.get(st)
        if t is None:
            spare = [o for o in ordered if id(o) not in used and o not in by_style.values()]
            t = spare[0] if spare else None
        if t is not None:
            used.add(id(t))
        text = t["text"] if t else {"simple": base, "hook": clip_hook or base,
                                    "clickbait": f"You Won't Believe This: {base}",
                                    "question": f"Why Does This Matter? {base}",
                                    "number": f"3 Things To Know: {base}"}[st]
        text = fix_number_title(text)
        tg = [anchors[0], _clip_tag(text, hashtags, anchors, set(gen))] if anchors else title_tags(text, hashtags)
        titles.append({"style": st, "text": fit_title(text, tg)})
    sel = selected if isinstance(selected, int) and 0 <= selected < 5 else 1
    return {"titles": titles, "selected_title": sel,
            "description": fit_description(raw.get("description", ""), hashtags, keywords, base),
            "hashtags": hashtags, "keywords": keywords,
            "trend_sources": [str(x) for x in (trend_sources or [])]}


def _norm_words(s):
    return re.findall(r"[a-z0-9]+", str(s).lower())


def bad_titles(seo: dict, project_title: str) -> list:
    """Indexes of titles whose first 4 words match the video title's, or that contain the whole video title."""
    pw = _norm_words(project_title)
    if len(pw) < 2:
        return []
    bad = []
    for i, t in enumerate(seo.get("titles", [])):
        tw = _norm_words(strip_tags(t["text"]))
        k = min(4, len(pw))
        overlap = len(set(tw) & set(pw)) / max(1, len(set(tw)))
        if tw[:k] == pw[:k] or " ".join(pw) in " ".join(tw) or (len(tw) >= 3 and overlap >= 0.75):
            bad.append(i)
    return bad


def validate_seo(seo: dict) -> list:
    """Return list of problems (empty if valid)."""
    p = []
    ts = seo.get("titles", [])
    if len(ts) != 5:
        p.append("need 5 titles")
    for t in ts:
        txt = t.get("text", "")
        if len(txt) > MAX_TITLE:
            p.append(f"title too long: {txt}")
        if len(re.findall(r"#\w+", txt)) != 2 or not re.search(r"(#\w+\s+#\w+)$", txt):
            p.append(f"title needs exactly 2 trailing hashtags: {txt}")
    h = seo.get("hashtags", [])
    if len(h) != 10 or any(not re.fullmatch(r"#[0-9a-z_]+", x) for x in h):
        p.append("need exactly 10 valid hashtags")
    if len(seo.get("keywords", [])) != 10:
        p.append("need exactly 10 keywords")
    body = re.sub(r"\n\s*(#\w+\s*)+$", "", seo.get("description", ""))
    if not 150 <= word_count(body) <= 300:
        p.append("description must be 150-300 words")
    return p


# ------------------------------------------------------------ trends (YouTube autocomplete)
_rate = {"last": 0.0}
_rate_lock = threading.Lock()
SUGGEST_URL = "https://suggestqueries.google.com/complete/search"


def _cache_get(key):
    from .. import db
    r = db.one("SELECT v, ts FROM seo_cache WHERE k=?", (key,))
    if r and time.time() - r["ts"] < 24 * 3600:
        return json.loads(r["v"])
    return None


def _cache_put(key, val):
    from .. import db
    db.ex("INSERT INTO seo_cache(k,v,ts) VALUES(?,?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v, ts=excluded.ts",
          (key, json.dumps(val), time.time()))


def autocomplete(seed: str, fetch=None) -> list:
    seed = seed.strip().lower()[:80]
    if not seed:
        return []
    try:
        c = _cache_get(seed)
    except Exception:
        c = None
    if c is not None:
        return c
    try:
        with _rate_lock:  # 1 request per second
            wait = 1.0 - (time.time() - _rate["last"])
            if wait > 0:
                time.sleep(wait)
            _rate["last"] = time.time()
        if fetch:
            res = fetch(seed)
        else:
            import httpx
            r = httpx.get(SUGGEST_URL, params={"client": "firefox", "ds": "yt", "q": seed}, timeout=5,
                          headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            res = r.json()[1]
        res = [str(x) for x in res][:10]
        try:
            _cache_put(seed, res)
        except Exception:
            pass
        return res
    except Exception:
        return []


STOPW = set("the a an and or but of to in on for with is are was were it this that you your i we they he she at as "
            "be have has had so just like what how why when from by not do does did can will".split())


def seed_phrases(*texts, n=3) -> list:
    seeds = []
    for t in texts:
        t = re.sub(r"[^\w\s']", " ", t or "")
        ws = [w for w in t.split()]
        if len(ws) >= 1:
            seeds.append(" ".join(ws[:5]))
        kws = [w for w in ws if w.lower() not in STOPW and len(w) > 3]
        if len(kws) >= 2:
            seeds.append(" ".join(kws[:3]))
    out = []
    for s in seeds:
        if s.lower() not in [o.lower() for o in out]:
            out.append(s)
    return out[:n]


def trend_context(*texts, fetch=None):
    """Returns (suggestions, trend_sources). Never raises."""
    sugg, sources = [], []
    try:
        for s in seed_phrases(*texts):
            r = autocomplete(s, fetch)
            if r:
                sugg += r
                sources.append(f"youtube autocomplete: {s}")
    except Exception:
        return [], []
    return list(dict.fromkeys(sugg))[:25], sources


def trend_prompt(sugg) -> str:
    if not sugg:
        return ""
    return "\n\nCurrently searched phrases on YouTube (prefer these for keywords, hashtags and titles when relevant):\n" \
        + "\n".join(f"- {s}" for s in sugg)


# ------------------------------------------------------------ basic (no AI) generation
FILLER = set("""yeah yes okay ok oh um uh erm hmm right alright actually basically literally really maybe probably thing
things stuff something anything everything nothing someone anyone everyone people guy guys kind lot lots bit way ways
mean know knew known see saw seen say said says saying go going gone gonna wanna got get gets getting let lets make
makes made making take takes took taken come comes came want wants wanted need needs needed think thinks thought
look looks looked looking little much many one two three first now then there here where while because though through
into onto upon around always never ever every each another other sure time times today tomorrow yesterday day days
year years week thing sort lot different same new old good great bad best better big small long high low whole
real true find found tell told ask asked give gave given put keep kept let seem seems seemed feel feels felt
try tried trying call called use used using work works worked start started end ended turn turned turns turning
happen happened happens finally suddenly already anyway maybe perhaps whatever however yet still quite rather
also even just only very too enough almost already else instead once twice since until unless
would could should might must shall cannot cant wont dont didnt doesnt isnt arent wasnt werent hasnt havent hadnt
thats theres heres whats hes shes its ive youve weve theyve youre were theyre im ill youll well wed
about above across after again against along among before behind below beside between beyond during except inside
outside over under within without toward towards onto off out up down away back front side part parts point
wait waiting hear heard talk talking talked stop stops everybody somebody nobody anybody month months week weeks
minute minutes hour hours second seconds moment moments minute morning night nights later early soon ago
maybe sorry thanks thank please hello hi bye guess case fact idea ideas question questions answer answers
am are be been being was were is do does did done doing have has had having will can may
who whom whose which what when why how that this these those them their theirs our ours your yours mine myself
yourself himself herself itself themselves ourselves him her his hers its they we you she he me us""".split())
BIG_STOP = STOPW | FILLER
ADJ = ["Different", "Wild", "Underrated", "Surprising", "Important", "Powerful", "Tricky", "Sneaky"]

TEMPLATES = {
    "simple": ["{T}: What You Need To Know", "The Real Story Behind {T}", "{T} Explained Fast",
               "Everything To Know About {T}", "A Quick Look At {T}", "{T}: The Short Version",
               "What {T} Really Means", "Understanding {T} In Seconds"],
    "hook": ["Nobody Talks About {T} Like This", "Stop Ignoring {T}", "This Changes How You See {T}",
             "The Part About {T} Everyone Misses", "Here's What {T} Is Really About", "You've Been Wrong About {T}",
             "Wait Until You Hear This About {T}", "The Hidden Side Of {T}"],
    "clickbait": ["The Truth About {T} Will Surprise You", "You Won't Believe This About {T}", "{T} Shocked Everyone",
                  "The {T} Secret Nobody Shares", "This {T} Story Is Insane", "What Happened With {T} Next",
                  "Why {T} Is Blowing Up", "{T} Like You've Never Seen It"],
    "question": ["Why Is {T} So {A}?", "Is {T} Really The Problem?", "What If {T} Isn't What You Think?",
                 "Do You Understand {T}?", "How Does {T} Actually Work?", "Are You Falling For {T}?",
                 "Can {T} Be Fixed?", "Why Does {T} Matter So Much?"],
    "number": ["3 Things About {T}", "5 Truths About {T}", "2 Reasons {T} Matters", "4 Lessons From {T}",
               "3 Signs You Struggle With {T}", "7 Facts About {T}", "3 Ways To Beat {T}", "1 Big Idea About {T}"],
}
GENERIC_TAGS = ["#shorts", "#viral", "#fyp", "#trending", "#youtubeshorts", "#foryou", "#explore", "#mustwatch",
                "#learnontiktok", "#fun", "#storytime", "#didyouknow"]


def _rejected_word(low: str, raw: str, cap_mid: bool) -> bool:
    """Reject contractions, function words, modals/auxiliaries, -ly adverbs and past-tense -ed words."""
    if "'" in low or "\u2019" in low or "-" in low and len(low) < 5:
        return True
    low = low.strip("'-")
    if low in BIG_STOP or len(low) < 3 or low.isdigit():
        return True
    if low.endswith("ly") and len(low) > 4:
        return True
    if low.endswith("ed") and len(low) > 4 and not cap_mid:
        return True
    return False


def _stop(w: str) -> bool:  # kept for callers: lowercase word check
    return _rejected_word(w, w, False)


def _stem(w: str) -> str:
    return w[:6]


def extract_phrases(text: str, n: int = 8, title: str = "", min_count: int = 2) -> list:
    """Rank 1-3 word topic phrases: multi-word + capitalised preferred, boosted when they match the title."""
    sents = [x for x in re.split(r"(?<=[.!?])\s+|\n+", text or "") if x.strip()]
    tstems = {_stem(w.lower()) for w in re.findall(r"[A-Za-z]{4,}", title or "") if w.lower() not in BIG_STOP}
    counts, caps, forms = {}, {}, {}
    for sent in sents:
        toks = re.findall(r"[A-Za-z][A-Za-z'\u2019\-]*", sent)
        if not toks:
            continue
        low = [t.lower() for t in toks]
        bad = [_rejected_word(low[i], toks[i], i > 0 and toks[i][0].isupper()) for i in range(len(toks))]
        for size in (1, 2, 3):
            for i in range(len(toks) - size + 1):
                if bad[i] or bad[i + size - 1]:
                    continue
                if size > 1 and sum(bad[i:i + size]) > 1:
                    continue
                if size > 1 and any("'" in t for t in low[i:i + size]):
                    continue
                if size == 1 and len(low[i]) < 4:
                    continue
                key = " ".join(low[i:i + size])
                counts[key] = counts.get(key, 0) + 1
                forms.setdefault(key, " ".join(toks[i:i + size]))
                if i > 0 and all(t[0].isupper() for t in toks[i:i + size]):
                    caps[key] = caps.get(key, 0) + 1
    scored = []
    for k, c in counts.items():
        size = k.count(" ") + 1
        if c < min_count and not caps.get(k):
            continue
        sc = c * (1 + 0.8 * (size - 1)) + 3 * caps.get(k, 0) + 0.05 * len(k)
        if any(_stem(w) in tstems for w in k.split()):
            sc = sc * 3 + 4
        scored.append((sc, k))
    scored.sort(reverse=True)
    out = []
    for _, k in scored:
        if k in out or any(k in o.split() for o in out if o != k):
            continue
        out = [o for o in out if not (o in k.split())]
        out.append(k)
        if len(out) >= n:
            break
    return out


def _title_case(p: str) -> str:
    return " ".join(w.capitalize() for w in p.split())


def summary_sentences(text: str, phrases: list, k: int = 3) -> list:
    sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", text or "") if len(x.split()) >= 4]
    kw = set(w for p in phrases for w in p.split())
    scored = []
    for i, x in enumerate(sents):
        ws = re.findall(r"[a-z']+", x.lower())
        scored.append((sum(w in kw for w in ws) / max(1, len(ws)) * min(len(ws), 25), i))
    top = sorted(scored, reverse=True)[:k]
    return [sents[i] for _, i in sorted(top, key=lambda t: t[1])]


def strip_tags(t: str) -> str:
    return re.sub(r"(\s*#\w+)+\s*$", "", t or "").strip()


def pick_topic(phrases: list, project_title: str, avoid=()) -> str:
    """Best topic phrase (>=4 letters); skips ones already used by sibling clips; falls back to the title."""
    ok = [p for p in phrases if len(p.replace(" ", "")) >= 4]
    fresh = [p for p in ok if p not in avoid]
    if fresh:
        return fresh[0]
    if ok:
        return ok[0]
    tp = extract_phrases(project_title, 3, min_count=1)
    tp = [p for p in tp if len(p) >= 4]
    return tp[0] if tp else "this story"


NO_SPEECH_TEMPLATES = {
    "simple": ["{T} Moment At {ts}", "{T} Highlights At {ts}", "Inside The {T} Action At {ts}"],
    "hook": ["{T} Chaos At {ts}", "Nobody Expected This In {T} ({ts})", "The Wildest {T} Moment At {ts}"],
    "clickbait": ["This {T} Moment Is Insane ({ts})", "{T} Gets Out Of Hand At {ts}", "You Missed This In {T} ({ts})"],
    "question": ["What Just Happened In {T} At {ts}?", "Can You Survive This {T} Moment ({ts})?",
                 "Is This The Best {T} Moment? ({ts})"],
    "number": ["1 Crazy {T} Moment At {ts}", "3 Seconds That Changed {T} ({ts})", "{T} In 30 Seconds ({ts})"],
}


def basic_seo(title: str, hook: str, text: str, fetch=None, use_trends: bool = True, project_title: str = "",
              rank: int = 0, avoid=(), meta=None, ts: str = "") -> dict:
    """Template-based SEO with keyword extraction and autocomplete grounding. No LLM.

    `rank` rotates the template variants so clips of one project don't repeat titles; `meta` is the video
    context (tags/categories) used for anchor hashtags and gaming-aware generic tags."""
    import os
    phrases = extract_phrases(text, title=project_title)
    anchors = context_tags(project_title, meta)
    aphrase = anchor_phrase(project_title, meta)
    topic = pick_topic(phrases, project_title, avoid) if phrases else (aphrase or pick_topic([], project_title, avoid))
    phrases = [topic] + [p for p in phrases if p != topic and len(p.replace(" ", "")) >= 4]
    if len(phrases) < 2:
        phrases += [p for p in extract_phrases(project_title, 3, min_count=1) if p not in phrases]
    T = _title_case(" ".join(topic.split()[:2])) if len(topic) > 4 or not topic.isalpha() else topic.upper()
    if re.fullmatch(r"[a-z]{2,6} \d{1,2}|[a-z]{3,6}", topic) and topic == aphrase:
        T = topic.upper()
    sugg, sources = ([], [])
    if use_trends and (fetch or not os.environ.get("SC_NO_TRENDS")):
        seeds = ([aphrase] if aphrase else []) + [p for p in phrases[:2] if p != aphrase]
        sugg, sources = trend_context(*seeds[:2], fetch=fetch)
    adj = ADJ[(rank + sum(map(ord, topic))) % len(ADJ)]
    titles = []
    quiet = not (text or "").strip() and ts
    if quiet and aphrase:
        T = aphrase.upper() if len(aphrase) <= 8 else _title_case(aphrase)
    for si, st in enumerate(STYLES):
        tpls = NO_SPEECH_TEMPLATES[st] if quiet else TEMPLATES[st]
        titles.append({"style": st, "text": tpls[(rank + si * 3) % len(tpls)].format(T=T, A=adj, ts=ts)})
    topic_tags = []
    for ph in phrases[:3]:
        t = norm_tag(ph)
        if t and 5 <= len(t) <= 17 and t not in topic_tags and t not in anchors:
            topic_tags.append(t)
    topic_tags = topic_tags[:2]
    gen = generic_tags(meta)
    rot = rank % max(1, len(gen) - 3)
    generics = gen[:3] + gen[3 + rot:] + gen[3:3 + rot]
    kws = list(phrases) + [x for x in sugg if len(x.split()) >= 2][:6]
    kws += [f"{topic} explained", f"{topic} tips", f"{topic} shorts"]
    summ = summary_sentences(text, phrases)
    body = " ".join(summ) if summ else (title or "")
    desc = f"Here is what nobody tells you about {topic}.\n\n" + body + \
        f"\n\nLike this video and subscribe for more about {topic}. What do you think about {topic}? Tell us in the comments."
    raw = {"titles": titles, "description": desc, "hashtags": topic_tags, "keywords": kws}
    out = normalize_seo(raw, strip_tags(titles[0]["text"]), strip_tags(titles[1]["text"]),
                        trend_sources=sources, kw_hint=phrases, anchors=anchors, generic=generics)
    out["_topic"] = T
    return out


def template_seo(title: str, hook: str, transcript_text: str = "", fetch=None) -> dict:
    out = basic_seo(title, hook, transcript_text, fetch)
    out.pop("_topic", None)
    return out


GAMING_TAGS = ["#gaming", "#gameplay", "#gamer", "#gamingshorts", "#shorts", "#videogames", "#letsplay",
               "#gamers", "#games", "#gamingvideos"]
ACR_SKIP = {"TED", "FULL", "LIVE", "OFFICIAL", "HDR", "ASMR", "NEW", "TOP", "BEST"}
CTX_STOP = set("minutes minute hours hour part full episode official video free roam more best new top live "
               "highlights compilation vs and the".split())


def is_gaming(meta) -> bool:
    return any("gaming" in str(c).lower() for c in ((meta or {}).get("categories") or []))


def generic_tags(meta=None) -> list:
    return list(GAMING_TAGS) if is_gaming(meta) else list(DEFAULT_TAGS)


def context_tags(title: str, meta=None, n: int = 4) -> list:
    """Hashtags derived from the video title and its yt-dlp tags (e.g. #gta6 #gta #gtaonline)."""
    meta = meta or {}
    out = []

    def add(t):
        t = norm_tag(t)
        if t and 4 <= len(t) <= 19 and t not in out and t[1:] not in CTX_STOP:
            out.append(t)

    for m in re.finditer(r"\b([A-Za-z]{2,10})[ \-]?(\d{1,2})\b", title or ""):
        if m.group(1).isupper():
            add(m.group(1) + m.group(2))
    for w in re.findall(r"\b[A-Z]{3,6}\b", title or ""):
        if w not in ACR_SKIP:
            add(w)
    for t in (meta.get("tags") or [])[:8]:
        if len(str(t).split()) <= 3:
            add(t)
    for w in re.findall(r"\b[A-Z][a-z]{3,}\b", title or ""):
        if w.lower() not in BIG_STOP:
            add(w)
        if len(out) >= n:
            break
    return out[:n]


def anchor_phrase(title: str, meta=None) -> str:
    """Short topic phrase from the video context, used as autocomplete seed / fallback topic ('gta 6')."""
    t = (title or "")
    m = re.search(r"\b([A-Z]{2,10})[ \-]?(\d{1,2})\b", t)
    if m:
        return f"{m.group(1)} {m.group(2)}".lower()
    tags = (meta or {}).get("tags") or []
    if tags:
        return str(tags[0]).lower()
    ph = extract_phrases(t, 1, min_count=1)
    if ph:
        return ph[0]
    m = re.search(r"\b([A-Z]{3,6})\b", t)
    return m.group(1).lower() if m and m.group(1) not in ACR_SKIP else ""


