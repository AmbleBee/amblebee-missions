"""Search every text field of every mission (and the Ideas list), for "do we already have this?" and "the one where you
climb to the old lookout…".

How a search reads (case, accents and curly quotes don't matter):
    lighthouse dusk        both words, anywhere in the mission (any fields)
    "covered bridge"       those words together, in that order
    light*                 a word starting with "light" (lighthouse, lights); * inside a word is any letters
    about * long           a * on its own is words you don't remember: one to five ("about a mile long")
A query with a * on its own is read as one phrase, as if it were in quotes.
"""
import re
import unicodedata

GAP = r"(?:\S+\W+){0,4}\S+"     # a lone *: one to five words

_FOLD = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " "}


def fold(s):
    """Lowercase, accents off, curly quotes straight. Keeps the length, so a match's place is its place in the original."""
    s = str(s)
    if s.isascii():
        return s.lower()
    out = []
    for ch in s:
        ch = _FOLD.get(ch, ch)
        base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c)).lower()
        out.append(base[0] if base else ch)
    return "".join(out)


def _piece(tok):
    if tok == "*":
        return GAP
    return r"\w*".join(re.escape(part) for part in tok.split("*"))


def _phrase(words):
    words = [w for w in words if w.strip("*") or w == "*"]
    while words and words[0] == "*":      # a lone * at either end adds nothing
        words.pop(0)
    while words and words[-1] == "*":
        words.pop()
    if not words:
        return None
    return re.compile(r"(?<!\w)" + r"\W+".join(_piece(w) for w in words) + r"(?!\w)")


def parse(q):
    """The query as a list of patterns; a mission matches when every one is found (each in any field)."""
    q = fold(q).strip()
    if not q:
        return []
    words = lambda t: re.findall(r"[\w*]+", t)      # "covered-bridge", "don't": words, read as a phrase
    quoted = re.findall(r'"([^"]*)"', q)
    rest = re.sub(r'"[^"]*"?', " ", q).split()
    pats = [_phrase(words(p)) for p in quoted]
    if "*" in rest:                        # "about * long": one phrase
        pats.append(_phrase(words(" ".join(rest))))
    else:
        pats += [_phrase(words(w)) for w in rest]
    return [p for p in pats if p]


LABELS = {"name": "Name", "short": "Short", "description": "Description", "about": "About", "steps": "Step",
          "tips": "Tip", "place": "Place", "address": "Address", "caution": "Caution", "tags": "Tag", "credit": "Credit", "reminder": "Reminder",
          "text": "Idea", "notes": "Notes"}
SKIP = {"themes", "id", "pack", "number", "draft", "checked", "released", "remind_date", "added", "edited", "lat", "lng", "lon",
        "latitude", "longitude", "coords", "url", "website", "suggestion", "skip"}
RANK = ["name", "text", "short", "description", "about", "steps", "tips", "notes"]


def fields(data, path=()):
    """(label, key, text) for every text value, steps numbered: ("Step 3", "steps", "Climb…")."""
    if isinstance(data, dict):
        for k, v in data.items():
            if str(k) not in SKIP:
                yield from fields(v, path + (str(k),))
    elif isinstance(data, list):
        for n, v in enumerate(data, 1):
            yield from fields(v, path + (n,))
    elif isinstance(data, (str, int, float)) and not isinstance(data, bool) and path:
        top = path[0]
        label = LABELS.get(top, top.replace("_", " ").capitalize())
        nums = [str(p) for p in path[1:] if isinstance(p, int)]
        subs = [LABELS.get(p, p.replace("_", " ")) for p in path[1:] if isinstance(p, str)]
        if subs:
            label += " · " + " · ".join(subs)
        if nums and top in ("steps", "tips"):
            label += " " + nums[0]
        text = str(data).strip()
        if text:
            yield label, top, text


_cache = {}   # key: (stamp, [(label, top, text, folded)])


def prepared(key, stamp, data):
    """A mission's fields, folded once per change of its file."""
    got = _cache.get(key)
    if not got or got[0] != stamp:
        got = (stamp, [(lb, top, t, fold(t)) for lb, top, t in fields(data)])
        _cache[key] = got
    return got[1]


def snippet(text, start, end, width=70):
    a, b = max(0, start - width), min(len(text), end + width)
    if a:
        a = text.find(" ", a, start) + 1 or a
    if b < len(text):
        b = text.rfind(" ", end, b) if text.rfind(" ", end, b) > end else b
    return [("…" if a else "") + text[a:start], text[start:end], text[end:b] + ("…" if b < len(text) else "")]


def score(pats, prep):
    """(how many patterns are found, where the first found one matched: {"field", "snip", "rank"} or None)."""
    n, first = 0, None
    for p in pats:
        hits = [(lb, top, t, m) for lb, top, t, f in prep for m in [p.search(f)] if m]
        if not hits:
            continue
        n += 1
        if first is None:
            lb, top, t, m = min(hits, key=lambda h: RANK.index(h[1]) if h[1] in RANK else len(RANK))
            first = {"field": lb, "snip": snippet(t, m.start(), m.end()),
                     "rank": RANK.index(top) if top in RANK else len(RANK)}
    return n, first


NAMES = ("name", "text")     # a mission's name, an idea's text: what it's called


def name_tier(q, pats, prep):
    """How well the name matches, so names come first and a look-alike phrase in another mission's description can't
    push them down: (tier, words): tier 0 the name is the search, 1 the whole search is in the name (in order),
    2 every word is in the name, 3 some are, 4 none; words: how many of the search's words are in the name."""
    names = [f for lb, top, t, f in prep if top in NAMES]
    if not names:
        return 4, 0
    n = sum(1 for p in pats if any(p.search(f) for f in names))
    whole = _phrase(re.findall(r"[\w*]+", fold(q or "")))
    if whole:
        for f in names:
            m = whole.search(f)
            if m:
                return (0 if not re.search(r"\w", f[:m.start()] + f[m.end():]) else 1), n
    return (2 if n == len(pats) else 3 if n else 4), n


def match(pats, prep, need=None, q=None):
    """None, or where it matched (see score), with how well the name matches (name_tier: "tier", "nameWords").
    Every pattern must be found, or at least `need` of them."""
    if not pats:
        return None
    n, first = score(pats, prep)
    if n < (len(pats) if need is None else need):
        return None
    tier, words = name_tier(q, pats, prep)
    return {**first, "found": n, "tier": tier, "nameWords": words}


def order(h):
    """The sort key for search results: the most words found, then names first (name_tier), then the best field."""
    return (-h["found"], h.get("tier", 4), -h.get("nameWords", 0), h.get("rank", len(RANK)), str(h.get("name") or "").lower())


# ---------- "Is this already a mission?" (the Ideas page, while typing a new idea) ----------
# Ranked, not every-word: each word counts by how rare it is across all missions, so "Creek", "River" or "Falls" (in
# dozens of names) count for little and "Multnomah" counts for a lot. Only the name, the place and the short line are
# compared, the parts that say what and where a mission is, not the About text, where any word turns up.
DUPE_STOP = {"a", "an", "and", "at", "by", "for", "in", "of", "on", "or", "the", "to", "with", "from", "near", "our", "your"}
DUPE_FIELDS = {"name": 1.0, "place": 1.0, "short": 0.6, "text": 1.0, "notes": 0.6}
DUPE_MIN = 0.4          # the share of the idea's weight a mission must match to be shown
DUPE_SHOWN = 5


def dupe_words(q):
    """The idea's words worth comparing, each with a pattern that also takes a plural (creek, creeks)."""
    out, seen = [], set()
    for w in re.findall(r"\w+", fold(q)):
        if len(w) < 3 or w in DUPE_STOP or w.isdigit() or w in seen:
            continue
        seen.add(w)
        stem = w[:-1] if w.endswith("s") and len(w) > 3 else w
        out.append((w, re.compile(r"(?<!\w)" + re.escape(stem) + r"(?:s|es)?(?!\w)")))
    return out


def dupe_where(words, prep):
    """{word: (weight of the best field it's in, (label, text, match))} for the words found in the fields that count."""
    found = {}
    for lb, top, t, f in prep:
        wt = DUPE_FIELDS.get(top)
        if not wt:
            continue
        for w, p in words:
            m = p.search(f)
            if m and (w not in found or wt > found[w][0]):
                found[w] = (wt, (lb, t, m))
    return found


def dupe_rank(words, preps, keep):
    """Rank `keep` (keys of preps) by how much of the idea they share, each word weighted by its rarity over all of
    `preps`: [(key, score 0..1, where)] best first. A mission is shown only when it shares at least one RARE word (in
    no more than 2 missions, or 1% of them) and DUPE_MIN of the weight: "Creek" or "Beach" alone never does. Words
    no mission uses count against a match at half weight."""
    import math
    n = len(preps)
    df = {w: 0 for w, _ in words}
    found_in = {}
    for key, prep in preps.items():
        got = dupe_where(words, prep)
        found_in[key] = got
        for w in got:
            df[w] += 1
    rare = max(2, math.ceil(n * 0.01))
    idf = {w: math.log((n + 1) / (df[w] + 1)) + 0.1 for w in df if df[w]}
    # a word no mission uses is either what the idea adds (picnic, sunset) or a sign it's somewhere new (Rainier):
    # it counts against a match at half the weight of the rarest word shared
    absent = sum(1 for w in df if not df[w]) * 0.5 * max(idf.values(), default=math.log(n + 1))
    total = (sum(idf.values()) + absent) or 1
    out = []
    for key in keep:
        got = found_in.get(key) or {}
        if not any(df[w] <= rare for w in got):
            continue
        score = sum(idf[w] * wt for w, (wt, _) in got.items()) / total
        if score >= DUPE_MIN:
            best = max(got, key=lambda w: idf[w])            # show the rarest word it shares
            lb, t, m = got[best][1]
            out.append((key, round(min(score, 1), 2), {"field": lb, "snip": snippet(t, m.start(), m.end())}))
    out.sort(key=lambda x: -x[1])
    return out[:DUPE_SHOWN]
