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
          "tips": "Tip", "place": "Place", "address": "Address", "caution": "Caution", "tags": "Tag", "credit": "Credit",
          "text": "Idea", "notes": "Notes"}
SKIP = {"themes", "id", "pack", "number", "draft", "checked", "released", "added", "edited", "lat", "lng", "lon",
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


def match(pats, prep, need=None):
    """None, or where it matched (see score). Every pattern must be found, or at least `need` of them."""
    if not pats:
        return None
    n, first = score(pats, prep)
    if n < (len(pats) if need is None else need):
        return None
    return {**first, "found": n}
