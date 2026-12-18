"""Loads and checks a mission catalog. The one set of rules: the mission manager checks every save with it,
its "Scan for problems" button runs it over everything, and the build (check_missions.py, build_catalog.py,
through tools/missions_lib.py) runs the very same file.

Self-contained: needs only PyYAML, so it can be copied into any pack repo (the manager's setup does that).
Bump CHECKER_VERSION whenever a rule changes, so the manager can tell a repo its copy is out of date.

Catalog layout (see missions/SCHEMA.md):
    missions/catalog.yaml           source information
    missions/<pack>/pack.yaml       pack information (none for general/)
    missions/<pack>/<id>.yaml       one mission per file; file name = id, folder = pack
Files starting with "_" (like _template.yaml) are ignored.
"""
import copy
import datetime
import json
import re
from pathlib import Path

import yaml

CHECKER_VERSION = 12  # 2: packs choose whether missions need a place (pack.yaml `places`); 3: optional `suggestion`; 4: optional `min_age`;
                      # 5: optional `skip_check`, square-mile tokens, written-out measurements noted; 6: skip codes for Needs reminders;
                      # 8: optional `reminder` and `remind_date` (a private note to yourself, due on a date);
                      # 9: optional `programs` on missions, and program pages in programs/<id>.md;
                      # 10: a program's `about` paragraph, and room for a longer page; 11: a program's image_x (where phones look)
                      # 12: a live mission for kids can't have a min_age

# pack.yaml `places`: whether this pack's missions are about a real spot.
#   required  every mission needs a place with coords (state packs: Near you and distances use them)
#   optional  a place is welcome but not needed (a themed pack mixing outings and nights in)
#   none      missions work anywhere, so no place (Amble Anywhere)
PLACES = ("required", "optional", "none")

DEFAULTS = {"cost": "$", "setting": "either", "season": "any", "time_of_day": "any",
            "travel": "local", "routine": False, "tags": []}

REQUIRED = ["number", "name", "mode", "short", "description", "duration", "effort"]
ALLOWED = {
    "mode": {"date", "adventure", "both"},
    "duration": {"short", "half-day", "all-day"},
    "effort": {"easy", "moderate", "hard"},
    "cost": {"free", "$", "$$", "$$$"},
    "setting": {"indoor", "outdoor", "either"},
    "time_of_day": {"any", "morning", "daytime", "evening", "night"},
    "travel": {"home", "local", "drive", "day-trip"},
}
LIST_ALLOWED = {
    "who": {"solo", "friends", "family", "kids"},
    "check_ahead": {"hours", "tickets", "reservation", "seasonal", "conditions"},
    "season": {"spring", "summer", "fall", "winter"},
    "discounts": {"senior", "military", "first-responder", "healthcare", "educator", "student", "government", "local", "birthday"},
}
KNOWN = set(REQUIRED) | set(ALLOWED) | set(LIST_ALLOWED) | {"place", "for_kids", "steps", "routine", "tags", "gear", "credit", "suggestion", "skip_check",
                                                              "caution", "caution_until", "draft", "themes", "checked", "released", "about", "min_age",
                                                              "reminder", "remind_date", "programs"}
GEAR = {
    # Water
    "kayak", "canoe", "paddleboard", "life-jackets", "wetsuit", "river-tube", "fishing-gear",
    # Camping
    "tent", "sleeping-bags", "camp-stove", "hammock",
    # Snow
    "snowshoes", "skis", "snowboard", "sled", "traction-spikes",
    # Wheels / cooking / sky / climbing
    "bikes", "roller-skates", "grill", "telescope", "binoculars", "climbing-gear", "headlamps",
    # Games and sport / getting there
    "golf-clubs", "disc-golf-discs", "tennis-rackets", "kite", "high-clearance-vehicle",
}
# Themes: the fixed set of filter chips on the website (and later the Hive). Picked 2026-10-29 from
# the 800-odd free-form tags. Optional on missions for now; tools/suggest_themes.py fills them in from tags.
# Order here is the order the chips show in. Don't add themes that repeat a field (cost, setting, who, season).
THEMES = {
    "views": "Views & lookouts",
    "hiking": "Hiking",
    "walks": "Easy walks & strolls",
    "waterfalls": "Waterfalls",
    "beach": "Beaches & coast",
    "lakes-rivers": "Lakes, rivers & wetlands",
    "mountains": "Mountains",
    "deserts": "Deserts",
    "swimming": "Swimming & springs",
    "boating": "Out on the water",
    "caves": "Caves & underground",
    "rocks-fossils": "Rocks & fossils",
    "forests": "Forests & fall color",
    "parks": "National & state parks",
    "wildlife": "Animals & wildlife",
    "gardens": "Gardens & flowers",
    "stars": "Stars & space",
    "biking": "Biking",
    "picnic": "Picnics",
    "sunsets": "Sunrise & sunset",
    "history": "History",
    "museums": "Museums",
    "science": "Science & discovery",
    "art": "Art",
    "architecture": "Architecture & bridges",
    "vehicles": "Planes, trains & cars",
    "spooky": "Spooky & mysterious",
    "food": "Food & treats",
    "drinks": "Wine, beer & cocktails",
    "markets": "Markets & shopping",
    "movies": "Movies",
    "shows": "Music & shows",
    "games": "Games & arcades",
    "thrills": "Rides & thrills",
    "quirky": "Quirky & roadside",
    "holidays": "Holidays & festivals",
    "road-trips": "Scenic drives & road trips",
    "playful": "Playful & silly",
    "romantic": "Romantic",
    "relaxing": "Calm & cozy",
    "small-towns": "Small towns",
    "make-something": "Make or learn something",
}
# Theme families: how the website's Filters panel groups the theme chips ("Kinds of mission"). Display only: a
# mission still lists themes, never a family. Every theme sits in exactly one family (test_checker.py checks it).
# Published in catalog.json as "theme_families" plus a "family" on each theme. Order here is the order they show in.
THEME_FAMILIES = {
    "trails-views": ("Trails & views", ["views", "hiking", "walks", "mountains", "forests", "deserts", "parks", "sunsets",
                                         "road-trips", "biking"]),
    "water": ("Water", ["waterfalls", "beach", "lakes-rivers", "swimming", "boating"]),
    "nature": ("Nature up close", ["wildlife", "gardens", "stars", "caves", "rocks-fossils"]),
    "culture": ("Culture & learning", ["history", "museums", "science", "art", "architecture", "vehicles", "small-towns",
                                       "make-something"]),
    "food-out": ("Food & going out", ["food", "drinks", "markets", "picnic", "movies", "shows", "games"]),
    "mood": ("Mood", ["romantic", "relaxing", "playful", "quirky", "spooky", "thrills", "holidays"]),
}
THEME_FAMILY = {t: fid for fid, (_, ids) in THEME_FAMILIES.items() for t in ids}   # theme id -> family id
THEMES_MAX = 6          # more than this and a mission shows up under every chip, which makes filtering useless
THEMES_REQUIRED = False  # flip to True once every mission has themes; until then a missing themes line is fine
# A note like "# APPROX: set at the entrance before publishing" means the pin isn't checked yet. Drafts can have
# them. Flip to True once no live mission has one, and a live mission with such a note fails the check.
PIN_NOTES_BLOCK_LIVE = True
PIN_NOTE = re.compile(r"#.*?\b(approx|verify|placeholder|confirm before)", re.I)

# ---------- units ----------
# Measurements in mission text go in tokens: {30 F}, {5 mi}, {200 ft}, {3 in}, {40 yd}, {2 acres}, {35 sq ft},
# {12 sq mi}, {25 mph}, {5 lb}, {8 oz}, {2 gal} (or their metric twins), a range like {3-5 mi}, {10 F diff} for a temperature change
# ("{10 F diff} colder up top"), and adj before a noun ("a {10 mi adj} hike" → a 10-mile hike). Any capitals.
# A token keeps the unit it was typed in and is shown in the reader's units: today every build shows US units
# (UNIT_SYSTEM); the reader's own choice would come with future locale work. Until UNITS_REQUIRED is on,
# units written outside tokens are only a note. Spec: missions/SCHEMA.md, Measurements (Unit Tokens).
UNITS_REQUIRED = False   # flip to True once every mission's measurements are in tokens
UNIT_SYSTEM = "us"       # what the website shows: "us" (°F, miles, feet…) or "metric" (°C, km, m…)

# canonical unit: (spellings accepted in a token, US twin, metric twin, words for display)
# words: (singular, plural, adjective) for word units, or a symbol shown after the number (°F, km, m²…)
UNITS = {
    "F":    (("f", "°f"), "F", "C", "°F"),
    "C":    (("c", "°c"), "F", "C", "°C"),
    "mi":   (("mi", "mile", "miles"), "mi", "km", ("mile", "miles", "mile")),
    "km":   (("km",), "mi", "km", "km"),
    "ft":   (("ft", "foot", "feet"), "ft", "m", ("foot", "feet", "foot")),
    "m":    (("m",), "ft", "m", "m"),
    "yd":   (("yd", "yds", "yard", "yards"), "yd", "m", ("yard", "yards", "yard")),
    "in":   (("in", "inch", "inches"), "in", "cm", ("inch", "inches", "inch")),
    "cm":   (("cm",), "in", "cm", "cm"),
    "mm":   (("mm",), "in", "mm", "mm"),
    "acre": (("acre", "acres", "ac"), "acre", "ha", ("acre", "acres", "acre")),
    "ha":   (("ha", "hectare", "hectares"), "acre", "ha", ("hectare", "hectares", "hectare")),
    "sqft": (("sq ft", "sqft", "ft2", "ft²", "sq feet", "square feet"), "sqft", "m2",
             ("square foot", "square feet", "square-foot")),
    "m2":   (("sq m", "sqm", "m2", "m²"), "sqft", "m2", "m²"),
    "sqmi": (("sq mi", "sqmi", "mi2", "mi²", "sq miles", "square mile", "square miles"), "sqmi", "km2",
             ("square mile", "square miles", "square-mile")),
    "km2":  (("sq km", "sqkm", "km2", "km²"), "sqmi", "km2", "km²"),
    "mph":  (("mph",), "mph", "kmh", "mph"),
    "kmh":  (("km/h", "kmh", "kph"), "mph", "kmh", "km/h"),
    "lb":   (("lb", "lbs", "pound", "pounds"), "lb", "kg", ("pound", "pounds", "pound")),
    "kg":   (("kg",), "lb", "kg", "kg"),
    "oz":   (("oz", "ounce", "ounces"), "oz", "g", ("ounce", "ounces", "ounce")),
    "g":    (("g",), "oz", "g", "g"),
    "gal":  (("gal", "gallon", "gallons"), "gal", "l", ("gallon", "gallons", "gallon")),
    "l":    (("l", "liter", "liters", "litre", "litres"), "gal", "l", "L"),
}
_SPELLING = {sp: key for key, (sps, *_rest) in UNITS.items() for sp in sps}
_FACTOR = {   # how many of the second unit make one of the first
    ("mi", "km"): 1.609344, ("ft", "m"): 0.3048, ("yd", "m"): 0.9144, ("in", "cm"): 2.54, ("in", "mm"): 25.4,
    ("acre", "ha"): 0.40468564, ("sqft", "m2"): 0.09290304, ("sqmi", "km2"): 2.58998811, ("mph", "kmh"): 1.609344, ("lb", "kg"): 0.45359237,
    ("oz", "g"): 28.349523, ("gal", "l"): 3.7854118,
}
PROMOTE = {"g": ("kg", 1000), "cm": ("m", 100), "mm": ("cm", 10)}   # a converted value this big reads better in the next unit up
_UNIT_ALT = "|".join(sorted((re.escape(sp).replace(r"\ ", r"\s*") for sp in _SPELLING), key=len, reverse=True))
UNIT_TOKEN = re.compile(r"\{\s*(?:an?\s+)?(-?\d+(?:\.\d+)?)(?:\s*[-–]\s*(-?\d+(?:\.\d+)?))?(?:\s+(million|billion))?\s*(" + _UNIT_ALT
                        + r")(?:\s+(diff|adj))?\s*\}", re.I)
SCALE = {"million": 1e6, "billion": 1e9}   # {35 million gal}: 35 million gallons, 132 million L
_BRACE = re.compile(r"\{[^{}\n]{1,40}\}")
_NUM = r"\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?"
_N = rf"(?<![\w{{.])(?:{_NUM})(?:\s*[-–]\s*(?:{_NUM}))?(?:\s+(?:million|billion|thousand))?(?:\s*|-)"   # 35 million gallons
LOOSE_UNITS = [   # (what it is, pattern) for measurements written outside a token
    ("temperature", re.compile(rf"(?<![\w{{]){'(?:' + _NUM + ')'}\s*(?:°\s*[FC]\b|º\s*[FC]\b|degrees?(?:\s+(?:F|C|Fahrenheit|Celsius)\b)?)", re.I)),
    ("area", re.compile(_N + r"(?:acres?\b|hectares?\b|square[\s-](?:feet|foot|miles?|met(?:er|re)s?|kilomet(?:er|re)s?)\b|"
                        r"sq\.?\s*(?:ft|feet|mi|miles|km|m)\b|ft²|ft2\b|mi²|mi2\b|km²|km2\b|m²|m2\b)", re.I)),
    ("distance", re.compile(_N + r"(?:miles?\b|mi\b|kilomet(?:er|re)s?\b|km\b|feet\b|foot\b|ft\b|met(?:er|re)s?\b|yards?\b|yds?\b|"
                            r"inch(?:es)?\b|centimet(?:er|re)s?\b|cm\b|millimet(?:er|re)s?\b|mm\b)", re.I)),
    ("speed", re.compile(_N + r"(?:mph\b|km/h\b|kph\b|miles per hour\b|kilomet(?:er|re)s per hour\b)", re.I)),
    ("weight", re.compile(_N + r"(?:pounds?\b|lbs?\b|ounces?\b|oz\b|kilo(?:gram)?s?\b|kg\b|grams?\b)", re.I)),
    ("volume", re.compile(_N + r"(?:gallons?\b|gal\b|lit(?:er|re)s?\b)", re.I)),
]
UNIT_TEXT_FIELDS = ("short", "description", "about", "caution", "steps", "kids", "gear", "check_ahead")   # not names: proper nouns


def _unit_key(raw):
    """The canonical unit for a spelling in a token: "FT" → "ft", "°f" → "F", "sq ft" → "sqft"."""
    return _SPELLING[re.sub(r"\s+", " ", raw.strip().lower()).replace("° ", "°")]


def _convert(v, frm, to, diff=False):
    if frm == to:
        return v
    if (frm, to) == ("F", "C"):
        return v * 5 / 9 if diff else (v - 32) * 5 / 9
    if (frm, to) == ("C", "F"):
        return v * 9 / 5 if diff else v * 9 / 5 + 32
    if (frm, to) in _FACTOR:
        return v * _FACTOR[(frm, to)]
    if (to, frm) in _FACTOR:
        return v / _FACTOR[(to, frm)]
    if frm == "cm" and to == "mm":
        return v * 10
    raise KeyError((frm, to))


def _round(v, unit):
    """A friendly number for a converted value: no false precision."""
    a = abs(v)
    if unit in ("F", "C", "mph", "kmh"):
        return round(v)
    if unit in ("ft", "m", "yd"):
        return round(v, 1) if a < 10 else round(v) if a < 100 else round(v / 10) * 10
    if unit in ("sqft", "m2"):
        return round(v, 1) if a < 10 else round(v) if a < 1000 else round(v / 10) * 10
    if unit == "g":
        return round(v)
    return round(v, 1) if a < 10 else round(v)        # mi, km, in, cm, mm, acre, ha, sqmi, km2, lb, kg, oz, gal, l


def _typed(t):
    """A number exactly as typed, with thousands separators: "4000" → "4,000", "0.25" → "0.25"."""
    whole, _, frac = t.lstrip("-").partition(".")
    return ("-" if t.startswith("-") else "") + f"{int(whole):,}" + (f".{frac}" if frac.strip("0") else "")


def _fmt(v, unit, converted, typed=None):
    if not converted and typed is not None:
        return _typed(typed)
    n = _round(v, unit) if converted else (int(v) if float(v).is_integer() else v)
    if isinstance(n, float) and n.is_integer():
        n = int(n)
    return f"{n:,}" if isinstance(n, int) else f"{n:,.1f}".rstrip("0").rstrip(".")


def render_units(text, system=None):
    """Mission text with every unit token written out in `system`'s units: "{30 F}" → "30°F", "{2 km}" → "1.2 miles"."""
    if not isinstance(text, str) or "{" not in text:
        return text
    twin = 1 if (system or UNIT_SYSTEM) == "us" else 2

    def one(mt):
        b, scale, unit, flag = mt.group(2), (mt.group(3) or "").lower(), _unit_key(mt.group(4)), (mt.group(5) or "").lower()
        to = UNITS[unit][twin]
        typed = [mt.group(1)] + ([b] if b else [])
        raw = [_convert(float(x) * SCALE.get(scale, 1), unit, to, flag == "diff") for x in typed]
        while to != unit and to in PROMOTE and max(abs(v) for v in raw) >= PROMOTE[to][1]:   # 2,041 g → 2 kg
            to, raw = PROMOTE[to][0], [v / PROMOTE[to][1] for v in raw]
        shown = scale
        if scale and to != unit:                         # converted: 132,489,413 L reads as 132 million L
            big = max(abs(v) for v in raw)
            shown = "billion" if big >= 1e9 else "million" if big >= 1e6 else ""
            raw = [v / SCALE.get(shown, 1) for v in raw]
        if scale and to == unit:
            vals = [_typed(t) for t in typed]
        elif shown:
            vals = [_fmt(v, "mi", True) for v in raw]    # 132, 1.6: one decimal under 10, whole numbers above
        else:
            vals = [_fmt(v, to, to != unit, t) for v, t in zip(raw, typed)]
        num, words = "–".join(vals) + (f" {shown}" if shown else ""), UNITS[to][3]
        if isinstance(words, str):                       # a symbol: 30°F, 8 km, 3.3 m², 40 km/h
            return f"{num}{words}" if words.startswith("°") else f"{num} {words}"
        one_, many, adj = words
        if flag == "adj":                                # "a {10 mi adj} hike": a 10-mile hike
            return f"{num.replace(' ', '-')}-{adj}"
        return f"{num} " + (one_ if len(vals) == 1 and vals[0] == "1" and not shown else many)

    def with_article(mt):            # {an 8 ft adj}: the article travels in the token and fits the number shown
        out = one(mt)
        art = TOKEN_ARTICLE.match(mt.group(0))
        return f"{article_for(out, art.group(1))} {out}" if art else out
    return UNIT_TOKEN.sub(with_article, text)


TOKEN_ARTICLE = re.compile(r"\{\s*(an?)\s", re.I)
_SPOKEN_NUMBER = re.compile(r"-?[\d,]+(?:\.\d+)?")


def article_for(shown, typed="a"):
    """"a" or "an" for text that starts with a number as the site prints it, by how it's said: "an" when it's said
    starting with eight, eleven or eighteen (8, 8.5, 80, 800, 8,000, 11, 18, 11,000), "a" otherwise (1, 100, 180,
    1,100 said "one thousand one hundred", 2.4, a minus number). Keeps a capital if one was typed ({An 8 ft adj})."""
    mt = _SPOKEN_NUMBER.match(shown)
    first = mt.group(0).split(",")[0].split(".")[0] if mt else ""
    an = bool(first) and not first.startswith("-") and (first in ("11", "18") or first.startswith("8"))
    word = "an" if an else "a"
    return word.capitalize() if typed[:1].isupper() else word


def render_mission_units(m, system=None):
    """A copy of a mission with unit tokens written out in every piece of text (nested ones too)."""
    def walk(v, key=""):
        if isinstance(v, str):
            return render_units(v, system) if key not in ("id", "pack", "file", "full_id") else v
        if isinstance(v, list):
            return [walk(x, key) for x in v]
        if isinstance(v, dict):
            return {k: walk(x, k) for k, x in v.items()}
        return v
    return walk(m)


def _texts(m):
    """(field, text) for every piece of mission text that can hold units."""
    out = []

    def walk(v, where):
        if isinstance(v, str):
            out.append((where, v))
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, f"{where}[{i + 1}]")
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, f"{where}.{k}")
    for key in UNIT_TEXT_FIELDS:
        if key in m:
            walk(m[key], key)
    place = m.get("place") if isinstance(m.get("place"), dict) else {}
    if isinstance(place.get("notes"), str):
        out.append(("place.notes", place["notes"]))
    return out


def unit_issues(m):
    """[(field, what)] for one mission's raw text: units written outside a token, and braces that look like a token but
    aren't one ("{30F}" is fine; "{30 degrees}" isn't). Read from the file as written, before tokens are rendered.
    Spots turned off with skip_check (check: units) are left out; a brace that isn't a valid token never is."""
    found = []
    for where, text in _texts(m):
        for b in _BRACE.findall(text):
            if re.search(r"\d", b) and not UNIT_TOKEN.fullmatch(b):
                found.append((where, f"{b} isn't a unit token (like {{30 F}}, {{5 mi}}, {{3-5 mi}}, {{10 mi adj}}, {{35 sq ft}} or {{10 F diff}})"))
        bare = UNIT_TOKEN.sub(" ", text)
        for kind, rx in LOOSE_UNITS:
            for mt in rx.finditer(bare):
                if not skipped(m, "units", mt.group(0).strip()):    # a bad brace above can't be skipped
                    found.append((where, f"{kind} \"{mt.group(0).strip()}\" outside a token"))
        # "an {8 ft adj}": right in miles, wrong once it's "an 2.4-metre"; the article goes inside: {an 8 ft adj}
        for mt in ARTICLE_BEFORE_TOKEN.finditer(text):
            spot = " ".join(mt.group(0).split())
            if not skipped(m, "units", spot):
                found.append((where, f"article \"{spot}\" outside a token"))
    return found


ARTICLE_BEFORE_TOKEN = re.compile(r"\b[Aa]n?\s+(?=\{)" + r"\{\s*-?\d[^{}\n]{0,40}\}")


# ---------- measurements written out in words ----------
# "three miles", "two and a half miles", "half a mile", "a mile", "a few feet", "seventy degrees", "in the low forties":
# a number in words can't go in a token, so these are a note (never a failure, even once UNITS_REQUIRED is on).
# Rewrite with digits in a token ("{3 mi}", "{0.5 mi}", "{70 F}"), or skip a spot with skip_check (check: unit_words).
# Unit words must be lowercase, so place names like "Five Mile Road" or "Mile End" aren't flagged.
def _cap(*words):
    """A word as written mid-sentence or at the start of one ("three" or "Three"), with no inline flags, so the very same
    pattern also runs in the browser (Mission Management's Highlight units)."""
    return "(?:" + "|".join(f"[{w[0].upper()}{w[0]}]{w[1:]}" for w in words) + ")"


_NUM_WORD = _cap("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
                 "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty", "fifty",
                 "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million", "billion")
_A = r"[Aa]n?"
_WORD_NUMBER = (rf"(?:{_A}\s+few|{_A}\s+couple(?:\s+of)?|{_cap('several')}|{_cap('hundreds', 'thousands', 'millions', 'billions', 'dozens')}\s+of|"
                rf"(?:{_A}\s+)?{_NUM_WORD}(?:[\s-]+(?:and[\s-]+)?(?:an?[\s-]+)?(?:{_NUM_WORD}|half|quarter))*)")
_LEN_WORDS = r"(?:miles?|feet|foot|yards?|inch(?:es)?|kilomet(?:er|re)s?|met(?:er|re)s?)"
_LEN_ONE = r"(?:mile|foot|yard|inch|kilomet(?:er|re)|met(?:er|re))"
_AREA_WORDS = r"(?:acres?|hectares?|square[\s-](?:miles?|feet|foot|kilomet(?:er|re)s?|met(?:er|re)s?))"
_DECADES = _cap("teens", "twenties", "thirties", "forties", "fifties", "sixties", "seventies", "eighties", "nineties")
_QUAL = _cap("low", "mid", "high", "upper", "lower")
UNIT_WORDS = [   # (what it is, pattern); case-sensitive on purpose: unit words must be lowercase
    ("area", re.compile(rf"\b{_WORD_NUMBER}[\s-]+{_AREA_WORDS}\b")),
    ("distance", re.compile(
        rf"\b{_A}[\s-]+{_LEN_ONE}[\s-]+and[\s-]+an?[\s-]+(?:half|quarter)\b"                       # a mile and a half
        rf"|\b(?:{_cap('half', 'quarter')}|[Tt]hree[\s-]+quarters?)[\s-]+(?:of[\s-]+)?(?:an?[\s-]+)?{_LEN_ONE}s?\b"     # half a mile
        rf"|\b{_WORD_NUMBER}[\s-]+{_LEN_WORDS}\b(?![\s-]+(?:in[\s-]+front|per[\s-]+hour|an[\s-]+hour))"   # three miles, a few feet
        rf"|\b{_A}[\s-]+{_LEN_ONE}\b(?![\s-]+and[\s-]+an?[\s-]+(?:half|quarter))")),               # a mile, a foot of snow
    ("weight or volume", re.compile(rf"\b{_WORD_NUMBER}[\s-]+(?:gallons?|lit(?:er|re)s?|pounds?|ounces?)\b(?![\s-]+hats?\b)")),   # two million gallons
    ("speed", re.compile(rf"\b{_WORD_NUMBER}[\s-]+(?:mph|miles[\s-]+(?:per|an)[\s-]+hour|kilomet(?:er|re)s[\s-]+(?:per|an)[\s-]+hour)\b")),
    ("temperature", re.compile(
        rf"\b{_WORD_NUMBER}[\s-]+degrees?\b"                                                      # seventy degrees
        rf"|\b[Ii]n\s+the\s+{_QUAL}[\s-]+{_DECADES}\b"                                               # in the low forties
        rf"|\b[Ii]n\s+the\s+(?:{_QUAL}[\s-]+)?(?<!\d)[1-9]0s\b"                                    # in the 40s, mid-60s
        rf"|\b{_cap('temperatures', 'temperature', 'temps', 'highs', 'high', 'lows', 'low')}\b[^.\n]{{0,20}}?\bin\s+the\s+{_DECADES}\b")),   # highs in the seventies
]


def unit_word_issues(m):
    """[(field, what)] for measurements written in words (see UNIT_WORDS), minus any skipped with skip_check."""
    found = []
    for where, text in _texts(m):
        bare = UNIT_TOKEN.sub(" ", text)
        for kind, rx in UNIT_WORDS:
            for mt in rx.finditer(bare):
                spot = " ".join(mt.group(0).split())
                if re.search(r"\d[\s-]*$", bare[:mt.start()]):     # "35 million gallons": the digits note covers it
                    continue
                if not skipped(m, "unit_words", spot):
                    found.append((where, f'{kind} "{spot}" written in words'))
    return found


# ---------- skip_check: switch a check off for one mission ----------
# A mission can turn off a check that gets it wrong, with a reason, for just some spots (match) and until a date:
#   skip_check:
#     - check: units
#       match: ["35mm", "70mm"]           # only these spots; leave match out to skip the whole check for this mission
#       reason: Film formats, not lengths  # required
#       until: 2027-06-01                  # optional: after this the check runs again ("skip expired")
# Only the checks below can be skipped. Everything else (the file's fields, invalid tokens, security rules) always runs.
SKIP_CODES = {
    "units": "measurements outside a unit token (match: the flagged text, like \"35mm\")",
    "unit_words": "measurements written in words (match: the flagged text, like \"half a mile\")",
    "links": "a link that's broken, moved or can't be checked (match: the url)",
    "short_length": "short over its character limit",
    "description_length": "description over its character limit",
    "about_length": "about over its character limit",
    "caution_length": "caution over its character limit",
    "couple_words": "date-only words (\"your partner\") on a mission anyone can do",
    "needs_21": "mentions alcohol but has no min_age (like listing it in age-ok.yaml)",
    # Mission Management's reminders (Needs): they never block, but a skip stops one nagging about a mission it's wrong for
    "no_link": "No link: a place with no website or extra link (a beach, a viewpoint, a trailhead)",
    "no_about": "No 'About this place'",
    "no_released": "No released date",
    "no_themes": "No themes",
    "no_address": "Draft with no address (a trailhead or a viewpoint)",
    "stale": "Checked 6+ months ago (something that doesn't change, like a monument)",
    "metric_long": "Long in metric",
}
SKIP_KEYS = {"check", "match", "reason", "until"}
SKIP_SOON_DAYS = 30   # check_missions.py lists skips ending within this many days


def _skip_list(m):
    v = m.get("skip_check") if isinstance(m, dict) else None
    return [s for s in v if isinstance(s, dict)] if isinstance(v, list) else []


def _matches(s):
    v = s.get("match")
    if v in (None, "", []):
        return []
    return [str(x) for x in (v if isinstance(v, list) else [v])]


def skipped(m, code, found=None, today=None):
    """True when the mission's skip_check turns `code` off for this spot (`found`: the flagged text or url).
    A skip with match only covers spots containing one of its matches (any capitals); an expired skip covers nothing."""
    skips = _skip_list(m)
    if not skips:                       # most missions skip nothing: no need to look up today's date 60,000 times
        return False
    today = today or datetime.date.today()
    for s in skips:
        if str(s.get("check") or "").strip() != code:
            continue
        until = caution_until_date(s.get("until")) if s.get("until") not in (None, "") else None
        if until and until < today:
            continue
        wanted = _matches(s)
        if not wanted:
            return True
        if found is not None and any(w.lower() in str(found).lower() for w in wanted):
            return True
    return False


def skip_problems(m):
    """Problems with how a mission's skip_check is written (these always block, like any other field mistake)."""
    if "skip_check" not in m or m["skip_check"] in (None, []):
        return []
    v = m["skip_check"]
    if not isinstance(v, list):
        return ["skip_check should be a list, each entry starting with `- check:`"]
    out = []
    for i, s in enumerate(v, 1):
        if not isinstance(s, dict):
            out.append(f"skip_check entry {i} should have check, reason and (optionally) match and until")
            continue
        for k in sorted(set(map(str, s)) - SKIP_KEYS):
            out.append(f"skip_check entry {i} has '{k}', which isn't a skip field (check, match, reason, until)")
        code = str(s.get("check") or "").strip()
        if not code:
            out.append(f"skip_check entry {i} needs a check (one of: {', '.join(SKIP_CODES)})")
        elif code not in SKIP_CODES:
            out.append(f"skip_check entry {i}: '{code}' isn't a check that can be skipped (one of: {', '.join(SKIP_CODES)})")
        if not (isinstance(s.get("reason"), str) and s["reason"].strip()):
            out.append(f"skip_check entry {i} needs a reason (why this check is wrong here)")
        m_ = s.get("match")
        if m_ not in (None, "") and not (isinstance(m_, str) or (isinstance(m_, list) and m_ and all(isinstance(x, (str, int, float)) and str(x).strip() for x in m_))):
            out.append(f"skip_check entry {i}: match should be a list of text, like match: [\"35mm\", \"70mm\"]")
        if s.get("until") not in (None, "") and not caution_until_date(s["until"]):
            out.append(f"skip_check entry {i}: until should be a date like 2027-06-01 (YYYY-MM-DD)")
    return out


def skips_ending(missions, today=None, within=SKIP_SOON_DAYS):
    """[(mission, check, until, expired)] for skips that have ended or end within `within` days."""
    today = today or datetime.date.today()
    out = []
    for m in missions:
        for s in _skip_list(m):
            until = caution_until_date(s.get("until")) if s.get("until") not in (None, "") else None
            if until and until <= today + datetime.timedelta(days=within):
                out.append((m, str(s.get("check") or ""), until, until < today))
    return out


def metric_long(m):
    """[(field, words)] for text that fits its limit in US units but runs over when shown in metric. Only a note: the
    limits count what US readers see (the website today), so this never blocks."""
    out = []
    for key, cap in (("short", SHORT_MAX), ("description", DESCRIPTION_MAX), ("about", ABOUT_MAX), ("caution", CAUTION_MAX)):
        v = m.get(key)
        if not isinstance(v, str) or not UNIT_TOKEN.search(v):
            continue
        us, metric = (len(" ".join(render_units(v, sys_).split())) for sys_ in ("us", "metric"))
        if us <= cap < metric:
            out.append((key, f"{metric} characters in metric units (limit {cap}); fine on the US site"))
    return out


def pin_notes(text):
    """Lines with a "check this before publishing" note, e.g. `coords: [...]  # APPROX: ...`."""
    return [(n, line.strip()) for n, line in enumerate(text.splitlines(), 1) if PIN_NOTE.search(line)]

RENT = {"on-site", "nearby", "no"}
PLACE_KEYS = {"name", "area", "address", "coords", "website", "links"}
LINKS_MAX, LINK_LABEL_MAX = 3, 25  # extra place links: short labels so the buttons fit on a phone
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
CREDIT_MAX = 40  # shown as "Suggested by …" under the mission title
SHORT_MAX = 100
CHECKED_EARLIEST = datetime.date(2026, 1, 1)   # a checked date before this is a typo in the year
MISSION_LINK = re.compile(r"\[\[([a-z0-9-]+)\]\]")   # [[wallowa-lake-tramway]] in an about links to that mission
ABOUT_MAX = 1500   # the "About this place" section on a mission's web page; a few short paragraphs at most
DESCRIPTION_MAX = 800   # the mission card on the Hive and the top of the ticket: what to do, not the whole story (aim for about 400)
REMINDER_MAX = 300  # a private note to yourself ("Renovation done? Take out the closed-wing line"); never published
CAUTION_MAX = 200  # the yellow box on the website ticket; about 3 lines on a phone, so shorter is better
# min_age: everyone has to be at least this old, because the place or the activity needs it (today: alcohol). The
# website shows it as a "21+" badge. Global Guidelines rule 1.6: alcohol missions show the local legal drinking age.
SITE_MIN_AGE = 18      # AmbleBee is for adults, so a min_age only matters above this
DRINKING_AGE = 21      # the default (the US legal drinking age). Inside AmbleBee Intake each country (and pack) can set
                       # its own on the country's settings page; drinking_ages() reads them. 18 or less: nothing flagged
MIN_AGE_MAX = 25       # anything higher is a typo
AGE_OK_FILE = "age-ok.yaml"   # in missions/: missions that use a drink word without being about drinking
# words that suggest a mission is built around alcohol. Only the mission itself is searched (name, short,
# description, photo prompts, tags), not about, where a brewery's history or a bar menu is just background.
DRINK_WORDS = re.compile(r"\b(bars?|brewery|breweries|brewpubs?|taprooms?|beers?|wines?|winery|wineries|vineyards?|"
                         r"tasting rooms?|distillery|distilleries|bourbon|whiske?y|pubs?|cocktails?|saloons?|"
                         r"honky-tonks?|margaritas?|sangria|mimosas?|happy hour)\b", re.I)
NOT_A_BAR = {"gold", "gravel", "sand", "candy", "chocolate", "granola", "snack", "salad", "oyster", "tasting", "maple",
             "monkey", "grab", "cell", "jail", "prison", "sushi", "juice", "coffee", "espresso", "dessert", "taco"}
# wording that assumes a couple. Fine on date-only missions, wrong once friends, family or one person can go
COUPLE_WORDS = re.compile(r"\b(the two of you|you two|both of you|your partner|your date|hold hands)\b", re.I)


def caution_until_date(v):
    """caution_until (or checked) as a date, or None if it's missing or not a real YYYY-MM-DD date."""
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v.strip()):
        try:
            return datetime.date.fromisoformat(v.strip())
        except ValueError:
            return None
    return None


def expired_cautions(missions, today=None):
    """Missions whose caution has passed its caution_until date (the website already hides these;
    this is a reminder to delete the two lines). Never an error, so a date passing can't break a build."""
    today = today or datetime.date.today()
    out = []
    for m in missions:
        d = caution_until_date(m.get("caution_until"))
        if m.get("caution") and d and d < today:
            out.append((m, d))
    return out


def reminders_due(missions, today=None):
    """Missions whose reminder date has come (remind_date today or earlier): [(mission, date)], oldest first.
    A reminder is a private note to yourself (like "the east wing reopens in March; take out the closed line"), so
    it's never published and never an error: Mission Management lists it under Needs, and the checker prints it."""
    today = today or datetime.date.today()
    out = []
    for m in missions:
        d = caution_until_date(m.get("remind_date"))
        if isinstance(m.get("reminder"), str) and m["reminder"].strip() and d and d <= today:
            out.append((m, d))
    return sorted(out, key=lambda x: x[1])


def drink_words(m):
    """The alcohol words in a mission's own text (sorted, lower case); "gold bar", "gravel bar" and the like don't count."""
    parts = [m.get("name"), m.get("short"), m.get("description"), *(m.get("steps") or []), *(m.get("tags") or [])]
    text = " ".join(str(x) for x in parts if isinstance(x, (str, int, float)))
    found = set()
    for mt in DRINK_WORDS.finditer(text):
        word = mt.group(0).lower()
        if word in ("bar", "bars"):
            before = text[:mt.start()].split()[-1:]
            if before and before[0].lower().strip(",.;:()\"'") in NOT_A_BAR:
                continue
        found.add(word)
    return sorted(found)


def age_ok(root):
    """Mission ids in missions/age-ok.yaml: drink words on purpose, no 21+ needed (e.g. "a gravel bar for lunch")."""
    f = Path(root) / AGE_OK_FILE
    if not f.is_file():
        return set()
    data = yaml.safe_load(f.read_text(encoding="utf-8")) or []
    return {str(x).strip() for x in data if str(x).strip()} if isinstance(data, list) else set()


def drinking_ages(root):
    """{pack: drinking age} from the country settings AmbleBee Intake writes into its copy of the repo
    (.mission-edits/regions.json, next to missions/). No file (GitHub, your own computer): {}, so DRINKING_AGE everywhere."""
    try:
        got = json.loads((Path(root).parent / ".mission-edits" / "regions.json").read_text(encoding="utf-8"))
        return {p: int(v["drinking_age"]) for p, v in (got.get("packs") or {}).items()
                if isinstance(v, dict) and isinstance(v.get("drinking_age"), int) and not isinstance(v.get("drinking_age"), bool)}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def drinking_age(m, ages=None):
    """The drinking age for this mission's pack (DRINKING_AGE unless its country or pack says otherwise)."""
    return (ages or {}).get(m.get("pack"), DRINKING_AGE)


def needs_min_age(missions, root, ok=None, ages=None):
    """[(mission, words)] for missions that mention bars, breweries, wineries, cocktails... but have no
    min_age of at least DRINKING_AGE. A reminder, never an error: words can't tell a brewery tour from a
    farmers market in an old brewery. Fix it with `min_age: 21`, or list the mission in age-ok.yaml."""
    ok = age_ok(root) if ok is None else ok
    ages = drinking_ages(root) if ages is None else ages
    out = []
    for m in missions:
        age, need = m.get("min_age"), drinking_age(m, ages)
        if need <= SITE_MIN_AGE:
            continue
        if m["id"] in ok or (isinstance(age, int) and not isinstance(age, bool) and age >= need) or skipped(m, "needs_21"):
            continue
        words = drink_words(m)
        if words:
            out.append((m, words))
    return out


# libyaml's C parser reads YAML several times faster and gives the same results; PyYAML falls back to
# its pure-Python reader where it wasn't built with libyaml
_Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


class _DuplicateFinder(_Loader):
    """A YAML reader that notes every field written twice in the same block, instead of quietly keeping the last."""

    def __init__(self, stream):
        super().__init__(stream)
        self.duplicates = []

    def construct_mapping(self, node, deep=False):
        seen = {}
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            line = key_node.start_mark.line + 1
            if isinstance(key, (str, int, float, bool)) and key in seen:
                self.duplicates.append((str(key), seen[key], line))
            seen.setdefault(key, line)
        return super().construct_mapping(node, deep)


def duplicate_fields(text):
    """[(field, first_line, repeated_line)] for every field written twice in one block (at any depth)."""
    loader = _DuplicateFinder(text)
    try:
        loader.get_single_data()
    except yaml.YAMLError:
        return []      # not valid YAML; the normal reader reports that
    finally:
        loader.dispose()
    return loader.duplicates


def _read(path):
    with open(path, encoding="utf-8") as f:
        return yaml.load(f, Loader=_Loader) or {}


def _mission(data, f, folder, source):
    """One mission as load_catalog() gives it, from the file's data: tokens written out, defaults filled in, notes attached."""
    m = data
    raw_units, long_metric, words = unit_issues(m), metric_long(m), unit_word_issues(m)
    m = render_mission_units(m)     # every build shows plain units, and limits count those; the file keeps its tokens
    m = {**DEFAULTS, **m, "id": f.stem, "pack": folder, "file": str(f), "unit_issues": raw_units,
         "metric_long": long_metric, "unit_words": words}
    m["full_id"] = f"{source}/{f.stem}"
    for key in ("caution_until", "checked", "released", "remind_date"):   # dates travel as plain "YYYY-MM-DD" text
        d = caution_until_date(m.get(key))
        if d:
            m[key] = d.isoformat()
    if isinstance(m.get("skip_check"), list):             # and so do a skip's until dates
        m["skip_check"] = [{**e, "until": caution_until_date(e["until"]).isoformat()}
                           if isinstance(e, dict) and caution_until_date(e.get("until")) else e for e in m["skip_check"]]
    return m


# Each mission file is read (and its units checked) only when it changes on disk: with hundreds or thousands of missions,
# reading them all again after every save is what made saving slow. Keyed by the file's size and change time.
_CACHE = {}


def _load_mission(f, folder, source, fresh=True):
    st = f.stat()
    key = (st.st_mtime_ns, st.st_size, folder, source)
    hit = _CACHE.get(str(f))
    if hit and hit[0] == key:
        return copy.deepcopy(hit[1]) if fresh else hit[1]   # a copy: whoever asked can change theirs safely
    try:
        data = _read(f)
    except yaml.YAMLError as e:
        raise ValueError(f"{f}: not valid YAML ({e})") from e
    except ValueError as e:  # e.g. an impossible date like caution_until: 2026-13-40
        raise ValueError(f"{f}: has a value that isn't valid ({e}); dates are YYYY-MM-DD") from e
    m = _mission(data, f, folder, source)
    _CACHE[str(f)] = (key, m)
    return copy.deepcopy(m) if fresh else m


def load_catalog(root, fresh=True):
    """Returns (catalog_info, packs, missions). Raises ValueError on files that can't be read.
    fresh=False hands back the cached missions themselves (quicker), for callers that only read them."""
    root = Path(root)
    info = _read(root / "catalog.yaml")
    source = info.get("source_id", "local")
    packs, missions = {"general": {"id": "general", "name": "General"}}, []
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
        if (folder / "pack.yaml").exists():
            packs[folder.name] = {"id": folder.name, **_read(folder / "pack.yaml")}
        packs.setdefault(folder.name, {"id": folder.name, "name": folder.name.title()})
        for f in sorted(folder.glob("*.yaml")):
            if f.name == "pack.yaml" or f.name.startswith("_"):
                continue
            missions.append(_load_mission(f, folder.name, source, fresh))
    # drafts (draft: true) stay in the repo but are left out of the site, so they don't count
    for pid, p in packs.items():
        p["count"] = sum(1 for m in missions if m["pack"] == pid and not m.get("draft"))
        p["drafts"] = sum(1 for m in missions if m["pack"] == pid and m.get("draft"))
    if not packs["general"]["count"] and not packs["general"]["drafts"]:
        del packs["general"]  # only listed when a source actually has unpacked missions
    return info, packs, missions


def places_rule(pack_id, pack):
    """'required', 'optional' or 'none' for a pack (see PLACES). Packs written before the `places` field keep
    their old behavior: the anywhere folder is 'none', "Amble <State>" packs are 'required', the rest 'optional'."""
    rule = str((pack or {}).get("places") or "").strip().lower()
    if rule in PLACES:
        return rule
    if pack_id == "anywhere":
        return "none"
    if str((pack or {}).get("name") or "").startswith("Amble "):
        return "required"
    return "optional"


# ---------- pack maturity (docs/systems/mission-packs.md): how far along a place's pack is, said kindly ----------
# Publish as we verify, market as we mature. A tier is worked out from the pack's live missions every build (drafts and
# Hidden packs never count), so it moves on its own when the count crosses a line, either way. Amble Anywhere has none.
# The website reads this table from catalog.json ("tiers"): pack pages, All Missions and the mission map all use it.
# (low, high or None, id, public name, fill, edge, text: the map's own greens; text is for words drawn on the fill)
PACK_TIERS = [
    (0, 0, "planned", "On the Horizon", "#F8E9C8", "#D8A65A", "#5A3E2B",
     "{location} is on our list of places to explore. We haven't published any missions here just yet, but every "
     "adventure has to start somewhere."),
    (1, 10, "initial", "First Footsteps", "#E3EAD6", "#A9BE8F", "#3F5235",
     "We're just getting our feet on the ground in {location}. Our collection is small for now, but these are the first "
     "of many places we hope to share with you."),
    (11, 25, "emerging", "Finding Our Way", "#B9CBA2", "#8FA678", "#2F3D29",
     "We're finding more reasons to explore {location}. Our collection is growing, with new places to discover, things to "
     "try, and memories waiting to be made. There's still plenty of ground left to cover."),
    (26, 50, "developing", "Taking Shape", "#7A9363", "#62794F", "#FFFDF8",
     "Our collection for {location} is beginning to take shape. Whether you're looking for somewhere new to spend an "
     "afternoon or a reason to get out of town, there's a growing collection of experiences waiting for you."),
    (51, 99, "established", "Well Explored", "#566B48", "#455A39", "#FFFDF8",
     "We've found quite a few reasons to love {location}. From little everyday escapes to adventures worth making a trip "
     "for, this collection offers plenty of opportunities to discover something new. And we're not done exploring."),
    (100, None, "extensive", "A World to Explore", "#3B4D31", "#2C3A24", "#FFFDF8",
     "There's a whole lot of {location} waiting to be discovered. With an extensive collection of dates, adventures, and "
     "experiences, there's another reason to head out the door. No matter how much we've explored, there's always more to find."),
]
TIER_INVITE = ("planned", "initial", "emerging")   # these add "Send us your spot" and "Explore Amble Anywhere"


def pack_tier(count):
    """The tier id for a number of live missions, or None when there's no proper count (never guess "planned")."""
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        return None
    return next(t[2] for t in PACK_TIERS if count >= t[0] and (t[1] is None or count <= t[1]))


def tier_table():
    """The tiers for catalog.json: [{id, name, min, max, fill, edge, text, about, invite}], lowest first."""
    return [{"id": t[2], "name": t[3], "min": t[0], "max": t[1], "fill": t[4], "edge": t[5], "text": t[6], "about": t[7],
             "invite": t[2] in TIER_INVITE} for t in PACK_TIERS]


def tier_place(pack):
    """The place a pack's tier talks about ("Nebraska", "British Columbia"): its place (an optional pack.yaml field, for
    names that read better with "the") or its region. None for Amble Anywhere and other packs that aren't one place."""
    if pack.get("id") in ("anywhere", "general"):
        return None
    name = str(pack.get("place") or pack.get("region") or "").strip()
    return None if not name or name.lower() == "anywhere" else name


def live_stats(packs, missions):
    """Published vs draft counts for the website. "live" never includes drafts; Amble Anywhere isn't a state."""
    states = [p for pid, p in packs.items() if pid not in ("anywhere", "general")]
    return {"live": sum(1 for m in missions if not m.get("draft")),
            "drafts": sum(1 for m in missions if m.get("draft")),
            "states_live": sum(1 for p in states if p["count"]),
            "states_total": len(states)}


# ---- Programs (docs/systems/programs.md) ----
# A program is an AmbleBee-run collection with its own page, like "AmbleBee: After Dark" (the night sky). Packs say where a
# mission belongs; programs say what bigger purpose it serves, so a mission stays in its pack and can join several
# programs (`programs: [after-dark]`). Each program is one file, programs/<id>.md, next to missions/ (like icons/), never
# a folder inside missions/, which would read as a pack: a --- block of fields, then the page itself in Markdown.
PROGRAMS_DIR = "programs"
PROGRAM_KEYS = {"name", "tagline", "motto", "about", "season", "image", "image_x"}
PROGRAM_NAME_MAX = 40        # "After Dark"; the site adds "AmbleBee:" itself
PROGRAM_TAGLINE_MAX = 80
PROGRAM_MOTTO_MAX = 60
PROGRAM_ABOUT_MAX = 600      # one paragraph above the tabs: what the program is, not the details
PROGRAM_BODY_MAX = 50000     # the Program tab: room for a long page, but it stops an accidental paste of something huge
PROGRAM_IMAGES = ("jpg", "jpeg", "png", "webp")
EXTRA_PROGRAMS = set()       # programs AmbleBee Intake keeps to itself until they're published; the intake fills this in,
                             # so missions can name them there while GitHub (which can't see them) still refuses
_FRONT = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n(.*))?\Z", re.S)


def programs_dir(root):
    """The programs/ folder that belongs with this missions/ folder."""
    return Path(root).parent / PROGRAMS_DIR


def parse_program(text):
    """(fields, page) from a program file's text. Raises ValueError when it isn't shaped like one."""
    m = _FRONT.match(text.replace("\r\n", "\n"))
    if not m:
        raise ValueError("should start with a line of ---, the fields (name: ..., tagline: ...), another line of ---, "
                         "then the page in Markdown")
    try:
        data = yaml.load(m.group(1), Loader=_Loader) or {}
    except yaml.YAMLError as e:
        raise ValueError(f"the fields between the --- lines aren't valid YAML ({e})") from e
    if not isinstance(data, dict):
        raise ValueError("the part between the --- lines should be fields (name: ..., tagline: ...)")
    return data, (m.group(2) or "").strip()


def load_programs(root):
    """{id: program} for every programs/<id>.md (files starting with _ are left out, like _template.md). Each program
    is its fields plus "id", "body" (the page) and "file". Raises ValueError naming a file that can't be read."""
    folder, out = programs_dir(root), {}
    if not folder.is_dir():
        return out
    for f in sorted(folder.glob("*.md")):
        if f.name.startswith("_"):
            continue
        try:
            data, body = parse_program(f.read_text(encoding="utf-8"))
        except ValueError as e:
            raise ValueError(f"{PROGRAMS_DIR}/{f.name}: {e}") from e
        out[f.stem] = {**data, "id": f.stem, "body": body, "file": str(f)}
    return out


def program_problems(pid, p, root=None):
    """Problems in one program, without the file name in front. root (missions/) lets it check the header image."""
    problems = []
    if not ID_RE.match(pid):
        problems.append("the file name is its id: use lowercase letters, numbers and dashes, like after-dark.md")
    for key in sorted(set(p) - PROGRAM_KEYS - {"id", "body", "file"}):
        problems.append(f"'{key}' isn't a program field (use {', '.join(sorted(PROGRAM_KEYS))})")
    for key, most, need in (("name", PROGRAM_NAME_MAX, True), ("tagline", PROGRAM_TAGLINE_MAX, True),
                            ("motto", PROGRAM_MOTTO_MAX, False)):
        v = p.get(key)
        if v in (None, ""):
            if need:
                problems.append(f"needs a {key}")
        elif not isinstance(v, str) or not v.strip():
            problems.append(f"{key} should be text")
        elif len(v.strip()) > most:
            problems.append(f"{key} is {len(v.strip())} characters; keep it to {most}")
    about = p.get("about")
    if about in (None, ""):
        problems.append("needs an about: one paragraph saying what the program is")
    elif not isinstance(about, str) or not about.strip():
        problems.append("about should be text")
    elif len(" ".join(about.split())) > PROGRAM_ABOUT_MAX:
        problems.append(f"about is {len(' '.join(about.split()))} characters; keep it to {PROGRAM_ABOUT_MAX} (the details go in the page)")
    elif "\n\n" in about.strip() or re.search(r"^\s*(#|[-*] )", about, re.M):
        problems.append("about should be one plain paragraph: no headings, lists or blank lines (those go in the page)")
    if isinstance(p.get("name"), str) and p["name"].strip().lower().startswith("amblebee"):
        problems.append("name: leave out \"AmbleBee:\" (the site adds it), so just \"After Dark\"")
    season = p.get("season")
    if season not in (None, "", "any"):
        ok = LIST_ALLOWED["season"]
        if not isinstance(season, list) or not season or any(x not in ok for x in season):
            problems.append(f"season should be a list of {sorted(ok)} (or left out when the program fits all year)")
    img = p.get("image")
    if img not in (None, ""):
        if not isinstance(img, str) or "/" in img or "\\" in img or img.rsplit(".", 1)[-1].lower() not in PROGRAM_IMAGES:
            problems.append(f"image should be a file name in {PROGRAMS_DIR}/images/ ({', '.join(PROGRAM_IMAGES)})")
        elif root is not None and not (programs_dir(root) / "images" / img).is_file():
            problems.append(f"image '{img}' isn't in {PROGRAMS_DIR}/images/")
    ix = p.get("image_x")
    if ix not in (None, ""):
        if isinstance(ix, bool) or not isinstance(ix, (int, float)) or not 0 <= ix <= 1:
            problems.append("image_x should be a number from 0 (phones show the left of the image) to 1 (the right)")
        elif img in (None, ""):
            problems.append("image_x is set but there's no image for it")
    body = p.get("body") or ""
    if not body.strip():
        problems.append("the page is empty: write it below the second --- line")
    elif len(body) > PROGRAM_BODY_MAX:
        problems.append(f"the page is {len(body)} characters; keep it to {PROGRAM_BODY_MAX}")
    return problems


def check_catalog(root, only=None, loaded=None, texts=None):
    """Returns a list of problems (empty = all good).

    only: a set of mission files (paths) to check, as when saving one mission, against everything else as loaded: its own
    rules, and the rules between missions (ids, numbers, [[links]]). The catalog's and packs' own rules are left for the
    full check. loaded: (info, packs, missions) already read; texts: {file: text} for a mission not written to disk yet."""
    problems = []
    root = Path(root)
    if not (root / "catalog.yaml").exists():
        return [f"{root}/catalog.yaml is missing"]
    try:
        info, packs, missions = loaded or load_catalog(root)
    except ValueError as e:
        return [str(e)]
    texts = texts or {}
    only = {str(x) for x in only} if only else None
    mine = (lambda m: m["file"] in only) if only else (lambda m: True)
    if only:
        return _check_missions(root, packs, missions, mine, texts, problems, True)
    for key in ("name", "source_id", "schema_version"):
        if key not in info:
            problems.append(f"catalog.yaml: missing '{key}'")

    # pack icons must be in the icon pack (icons/packs/<name>.svg next to missions/), when this catalog has one
    icon_dir = root.parent / "icons" / "packs"
    if icon_dir.is_dir():
        have = {f.stem for f in icon_dir.glob("*.svg")}
        for pid, p in packs.items():
            if pid == "general":
                continue
            icon = str(p.get("icon") or "").strip()
            if not icon:
                problems.append(f"{pid}/pack.yaml: needs an icon (a file name from icons/packs/, without .svg)")
            elif icon not in have:
                problems.append(f"{pid}/pack.yaml: icon '{icon}' isn't in icons/packs/ (add icons/packs/{icon}.svg, or pick one that's there)")

    for pid, p in packs.items():
        rule = p.get("places")
        if rule not in (None, "") and str(rule).strip().lower() not in PLACES:
            problems.append(f"{pid}/pack.yaml: places '{rule}' should be one of {list(PLACES)}")

    # a pack folder without pack.yaml still loads, but shows its bare folder name ("Montana", not "Amble Montana")
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
        if folder.name != "general" and not (folder / "pack.yaml").exists():
            problems.append(f"{folder.name}/: no pack.yaml, so this pack would show as just \"{folder.name.replace('-', ' ').title()}\" "
                            f"with no description. Add one with the mission manager's New pack button, or copy pack.yaml "
                            f"from another pack folder and edit it.")

    # programs/<id>.md: each program page's own rules (missions naming them are checked with the missions)
    try:
        programs = load_programs(root)
    except ValueError as e:
        problems.append(str(e))
        programs = {}
    for pid, p in programs.items():
        problems += [f"{PROGRAMS_DIR}/{pid}.md: {x}" for x in program_problems(pid, p, root)]

    return _check_missions(root, packs, missions, mine, texts, problems, False)


def _check_missions(root, packs, missions, mine, texts, problems, partial):
    """check_catalog()'s rules for missions: every mission, or (partial) only those `mine` picks, against all the others."""
    _programs = []

    def known_programs():   # read once, and only when some mission names a program
        if not _programs:
            try:
                ids = set(load_programs(root))
            except ValueError:   # the full check reports the broken file itself
                ids = set()
            _programs.append(ids | EXTRA_PROGRAMS)
        return _programs[0]
    # a field written twice: YAML silently keeps only the last copy, so the first one is easy to miss
    for m in missions:
        if not mine(m):
            continue
        where = Path(m["file"]).relative_to(root)
        text = texts[m["file"]] if m["file"] in texts else Path(m["file"]).read_text(encoding="utf-8")
        for field, first, again in duplicate_fields(text):
            problems.append(f"{where}: '{field}' is written twice (lines {first} and {again}); YAML only keeps the "
                            "last one, so delete the copy you don't want")
        if PIN_NOTES_BLOCK_LIVE and not m.get("draft"):
            for n, line in pin_notes(text):
                problems.append(f"{where}: line {n} still says the pin needs checking ({line[:70]}); check it and "
                                "delete the note, or make the mission a draft again")

    if UNITS_REQUIRED:
        for m in filter(mine, missions):
            for field, what in m.get("unit_issues") or []:
                problems.append(f"{Path(m['file']).relative_to(root)}: {field}: {what}")

    seen_ids, seen_numbers = {}, {}
    if partial:     # checking one mission: compare it with every other one, whichever comes first in the folder order
        others = [x for x in missions if not mine(x)]
        seen_ids = {x["id"]: Path(x["file"]).relative_to(root) for x in others}
        seen_numbers = {(x["pack"], x["number"]): Path(x["file"]).relative_to(root) for x in others if isinstance(x.get("number"), int)}
    for m in missions:
        if not mine(m):
            continue
        where = Path(m["file"]).relative_to(root)
        if not ID_RE.match(m["id"]):
            problems.append(f"{where}: file name should be lowercase letters, numbers and dashes")
        if m["id"] in seen_ids:
            problems.append(f"{where}: same file name (id) as {seen_ids[m['id']]}; ids must be unique across packs")
        seen_ids[m["id"]] = where
        for key in REQUIRED:
            if key not in m:
                problems.append(f"{where}: missing '{key}'")
        for key in m:
            if key not in KNOWN | {"id", "pack", "file", "full_id", "unit_issues", "metric_long", "unit_words"}:
                problems.append(f"{where}: unknown field '{key}' (typo?)")
        for p in skip_problems(m):
            problems.append(f"{where}: {p}")
        for key, allowed in ALLOWED.items():
            if key in m and m[key] not in allowed:
                problems.append(f"{where}: {key} '{m[key]}' should be one of {sorted(allowed)}")
        for key, allowed in LIST_ALLOWED.items():
            if key not in m or (key == "season" and m[key] == "any"):
                continue
            values = m[key] if isinstance(m[key], list) else [m[key]]
            bad = [v for v in values if v not in allowed]
            if bad:
                problems.append(f"{where}: {key} has {bad}; allowed: {sorted(allowed)}")
        # themes: optional for now (THEMES_REQUIRED), but when the line is there every word must be on the list
        if "themes" not in m or m["themes"] in (None, []):
            if THEMES_REQUIRED:
                problems.append(f"{where}: needs themes (pick 1-{THEMES_MAX} from the theme list in SCHEMA.md)")
        elif not isinstance(m["themes"], list):
            problems.append(f"{where}: themes should be a list in square brackets, like `themes: [views, hiking]`")
        else:
            bad = [t for t in m["themes"] if t not in THEMES]
            if bad:
                problems.append(f"{where}: themes has {bad}, which isn't on the theme list (SCHEMA.md → Themes); "
                                f"free-form words go in tags instead")
            if len(set(map(str, m["themes"]))) != len(m["themes"]):
                problems.append(f"{where}: themes lists the same theme twice")
            if len(m["themes"]) > THEMES_MAX:
                problems.append(f"{where}: themes has {len(m['themes'])}; keep it to {THEMES_MAX} that really fit")
            # "romantic" is a date filter; on an adventure-only mission it would hand someone a family trip
            if "romantic" in m["themes"] and m.get("mode") == "adventure":
                problems.append(f"{where}: themes has romantic, but mode is adventure (no dates); "
                                "drop romantic, or make the mode date or both")
        if isinstance(m.get("number"), int):
            key = (m["pack"], m["number"])
            if key in seen_numbers:
                problems.append(f"{where}: number {m['number']} already used in pack '{m['pack']}' by {seen_numbers[key]}")
            seen_numbers[key] = where
        elif "number" in m:
            problems.append(f"{where}: number should be a whole number")
        if m.get("mode") != "date":
            text = " ".join([str(m.get(k) or "") for k in ("name", "short", "description")] + [str(x) for x in m.get("steps") or []])
            found = COUPLE_WORDS.search(" ".join(text.split()))
            if found and not skipped(m, "couple_words", found.group(0)):
                problems.append(f"{where}: says \"{found.group(0)}\", but friends, family or one person can go on this mission; "
                                "try \"you\" or \"your group\" (or make the mode date)")
        # the Kids filter trusts "who", so nothing about drinks gets through it once a mission is live
        if "kids" in (m.get("who") or []) and "drinks" in (m.get("themes") or []) and not m.get("draft"):
            problems.append(f"{where}: who includes kids, but themes has drinks; "
                            "drop kids, or drop drinks if the drinks here are for everyone (like fresh cider)")
        # the same for age: a min_age (21+ for a brewery) means children can't come, so the Kids filter mustn't show it
        if "kids" in (m.get("who") or []) and m.get("min_age") not in (None, "") and not m.get("draft"):
            problems.append(f"{where}: who includes kids, but min_age is {m['min_age']}; "
                            "drop kids, or drop min_age if everyone can come")
        if len(str(m.get("short", ""))) > SHORT_MAX and not skipped(m, "short_length"):
            problems.append(f"{where}: short is {len(m['short'])} characters; keep it to {SHORT_MAX} for the camera screen")
        if "kids" in m.get("who", []):
            fk = m.get("for_kids")
            if not fk or "short" not in fk or not fk.get("steps"):
                problems.append(f"{where}: who includes kids, so it needs for_kids with a short and steps")
        if "steps" in m and not (isinstance(m["steps"], list) and m["steps"]):
            problems.append(f"{where}: steps should be a list of prompts")
        # the pack decides (pack.yaml `places`): anywhere-style packs have no place; state packs are about a real
        # spot, so they need a place with coords (Near you and distances use them); themed packs can go either way
        pack_name = str(packs.get(m["pack"], {}).get("name") or m["pack"])
        rule = places_rule(m["pack"], packs.get(m["pack"]))
        if rule == "none":
            if m.get("place"):
                problems.append(f"{where}: {pack_name} missions work anywhere, so leave out place "
                                f"(or move the mission to a pack about real places)")
        elif rule == "required":
            if not m.get("place"):
                problems.append(f"{where}: missions in {pack_name} need a place with a name and coords")
            elif not (m["place"] or {}).get("coords"):
                problems.append(f"{where}: place has no coords, so it won't show under Near you or get a distance. "
                                f"Add coords: [latitude, longitude] (the entrance, dock or trailhead, 5 decimals)")
        if "place" in m:
            place = m["place"] or {}
            if "name" not in place:
                problems.append(f"{where}: place needs at least a name")
            if "coords" in place:
                c = place["coords"]
                if not (isinstance(c, list) and len(c) == 2 and all(isinstance(v, (int, float)) for v in c)
                        and -90 <= c[0] <= 90 and -180 <= c[1] <= 180):
                    problems.append(f"{where}: coords should be [latitude, longitude], e.g. [45.52266, -122.67306]")
            for k in sorted(set(place) - PLACE_KEYS):
                hint = {"link": "links", "url": "website", "site": "website", "web": "website", "coord": "coords"}.get(k)
                problems.append(f"{where}: place has '{k}', which isn't a place field" + (f" (did you mean '{hint}'?)" if hint else ""))
            w = place.get("website")
            if w not in (None, "") and not (isinstance(w, str) and w.startswith(("https://", "http://"))):
                problems.append(f"{where}: place website should start with https://")
            if "links" in place:
                links = place["links"]
                if not isinstance(links, list) or not links:
                    problems.append(f"{where}: place links should be a list, each with a label and a url")
                else:
                    if len(links) > LINKS_MAX:
                        problems.append(f"{where}: place has {len(links)} links; keep it to {LINKS_MAX} extras")
                    for i, l in enumerate(links, 1):
                        if not isinstance(l, dict) or set(l) - {"label", "url"}:
                            problems.append(f"{where}: place link {i} should have just a label and a url")
                            continue
                        label, url = str(l.get("label") or "").strip(), l.get("url")
                        if not label:
                            problems.append(f"{where}: place link {i} needs a label (the button text, like \"Bike rentals\")")
                        elif len(label) > LINK_LABEL_MAX:
                            problems.append(f"{where}: place link {i} label is {len(label)} characters; keep it to {LINK_LABEL_MAX}")
                        if not (isinstance(url, str) and url.startswith(("https://", "http://"))):
                            problems.append(f"{where}: place link {i} url should start with https://")
        cr = m.get("credit")
        if cr not in (None, ""):  # missing or blank credit is fine: nothing shows on the ticket
            if not isinstance(cr, str) or not cr.strip():
                problems.append(f"{where}: credit should be the contributor's name as text, or leave it blank")
            elif len(cr) > CREDIT_MAX:
                problems.append(f"{where}: credit is {len(cr)} characters; keep it to {CREDIT_MAX}")
            elif "://" in cr or "@" in cr:
                problems.append(f"{where}: credit should be a name only, no links or email addresses")
            elif cr.strip()[:1] in "(\"'" or cr.strip().lower().startswith("suggested by"):
                problems.append(f"{where}: credit should be just the name, like `credit: John D.` "
                                "(the site adds \"Suggested by\" itself; no brackets or quotes)")
        sg = m.get("suggestion")   # the AmbleBee Intake submission a mission came from; never published
        if sg is not None and (isinstance(sg, bool) or not isinstance(sg, int) or sg < 1):
            problems.append(f"{where}: suggestion should be the suggestion's number from AmbleBee Intake, like `suggestion: 12`")
        if "draft" in m and not isinstance(m["draft"], bool):
            problems.append(f"{where}: draft should be true or false (or leave the line out)")
        # description: the mission itself (what to do, the challenge, the photo), short enough for the Hive's card.
        # The background (history, numbers, tips) goes in about, which only the website shows.
        desc = m.get("description")
        if isinstance(desc, str) and len(" ".join(desc.split())) > DESCRIPTION_MAX and not skipped(m, "description_length"):
            problems.append(f"{where}: description is {len(' '.join(desc.split()))} characters; keep it to {DESCRIPTION_MAX} "
                            f"(what to do and what to photograph). Move the background and facts into about")
        ab = m.get("about")
        if "about" in m and ab not in (None, ""):
            if not isinstance(ab, str) or not ab.strip():
                problems.append(f"{where}: about should be text (write `about: >` with the paragraphs indented below it)")
            elif len(" ".join(ab.split())) > ABOUT_MAX and not skipped(m, "about_length"):
                problems.append(f"{where}: about is {len(' '.join(ab.split()))} characters; keep it to {ABOUT_MAX}")
        # caution: one short warning shown in a yellow box on the website ticket (never on the camera)
        ca = m.get("caution")
        if "caution" in m and ca not in (None, ""):
            if not isinstance(ca, str) or not ca.strip():
                problems.append(f"{where}: caution should be one sentence of text")
            elif len(ca.strip()) > CAUTION_MAX and not skipped(m, "caution_length"):
                problems.append(f"{where}: caution is {len(ca.strip())} characters; keep it to {CAUTION_MAX} "
                                f"(it sits in a small box on the ticket, about 3 lines on a phone)")
        if "caution_until" in m and m["caution_until"] not in (None, ""):
            if not (isinstance(ca, str) and ca.strip()):
                problems.append(f"{where}: caution_until is set but there's no caution for it to end")
            if not caution_until_date(m["caution_until"]):
                problems.append(f"{where}: caution_until should be a date like 2026-12-01 (YYYY-MM-DD)")
        # reminder + remind_date: a private note to yourself that comes due on a date (never published)
        rm = m.get("reminder")
        has_rm = isinstance(rm, str) and bool(rm.strip())
        if "reminder" in m and rm not in (None, ""):
            if not has_rm:
                problems.append(f"{where}: reminder should be a note as text")
            elif len(rm.strip()) > REMINDER_MAX:
                problems.append(f"{where}: reminder is {len(rm.strip())} characters; keep it to {REMINDER_MAX}")
            if m.get("remind_date") in (None, ""):
                problems.append(f"{where}: reminder needs a remind_date (the day you want to be reminded, YYYY-MM-DD)")
        if "remind_date" in m and m["remind_date"] not in (None, ""):
            if not has_rm:
                problems.append(f"{where}: remind_date is set but there's no reminder for it")
            if not caution_until_date(m["remind_date"]):
                problems.append(f"{where}: remind_date should be a date like 2027-03-01 (YYYY-MM-DD)")
        # programs: the programs this mission is part of, as ids (programs/<id>.md); a mission can be in several
        pr = m.get("programs")
        if pr not in (None, "", []):
            if not isinstance(pr, list) or not all(isinstance(x, str) and x.strip() for x in pr):
                problems.append(f"{where}: programs should be a list of program ids, like programs: [after-dark]")
            else:
                for x in sorted({x for x in pr if pr.count(x) > 1}):
                    problems.append(f"{where}: programs lists '{x}' twice")
                for x in pr:
                    if x not in known_programs():
                        problems.append(f"{where}: programs lists '{x}', but there's no {PROGRAMS_DIR}/{x}.md "
                                        "(typo, or isn't that program published yet?)")
        # min_age: a whole number above the site's own 18+, like 21 for a brewery (shown as a "21+" badge)
        if "min_age" in m and m["min_age"] not in (None, ""):
            age = m["min_age"]
            if isinstance(age, bool) or not isinstance(age, int) or not SITE_MIN_AGE < age <= MIN_AGE_MAX:
                problems.append(f"{where}: min_age should be a whole number like {DRINKING_AGE} (everyone must be at least "
                                f"that old); leave it out when {SITE_MIN_AGE}+ is enough")
        # checked: the day the mission was last confirmed (place, hours and pin; for Amble Anywhere, that it still
        # makes sense). Shown on the ticket as "Checked November 2026". Every live mission needs it, or draft: true.
        if "checked" in m and m["checked"] not in (None, ""):
            when = caution_until_date(m["checked"])
            if not when:
                problems.append(f"{where}: checked should be a date like 2026-11-02 (YYYY-MM-DD, two-digit month and day)")
            elif when > datetime.date.today() + datetime.timedelta(days=1):
                problems.append(f"{where}: checked is {when.isoformat()}, which hasn't happened yet (typo?)")
            elif when < CHECKED_EARLIEST:
                problems.append(f"{where}: checked is {when.isoformat()}, before AmbleBee existed (typo in the year?)")
        elif not m.get("draft"):
            problems.append(f"{where}: needs either `checked: YYYY-MM-DD` (the day you last checked it) "
                            f"or `draft: true` (not checked yet, so it stays off the site)")
        # released: the day it went live (written by Mission Management when a draft is published). Optional; for
        # "New" badges later. Missions live before it existed just don't have one.
        if "released" in m and m["released"] not in (None, ""):
            when = caution_until_date(m["released"])
            if not when:
                problems.append(f"{where}: released should be a date like 2026-11-22 (YYYY-MM-DD)")
            elif when > datetime.date.today() + datetime.timedelta(days=1):
                problems.append(f"{where}: released is {when.isoformat()}, which hasn't happened yet (typo?)")
            elif when < CHECKED_EARLIEST:
                problems.append(f"{where}: released is {when.isoformat()}, before AmbleBee existed (typo in the year?)")
        for g in m.get("gear") or []:
            if not isinstance(g, dict) or g.get("item") not in GEAR:
                problems.append(f"{where}: gear item {g.get('item') if isinstance(g, dict) else g!r} isn't in the gear list (SCHEMA.md)")
            elif "rent" in g and g["rent"] is False:      # YAML reads a bare `no` as false
                problems.append(f"{where}: gear rent needs quotes: write rent: \"no\" (a plain no reads as false)")
            elif "rent" in g and g["rent"] not in RENT:
                problems.append(f"{where}: gear rent '{g['rent']}' should be one of {sorted(RENT)}")
    # [[mission-id]] in about links to another mission's page; it must name a real mission, and links only work in about
    all_ids = {m["id"] for m in missions}
    for m in filter(mine, missions):
        where = Path(m["file"]).relative_to(root)
        for key in ("short", "description", "name"):
            if MISSION_LINK.search(str(m.get(key) or "")):
                problems.append(f"{where}: [[...]] links only work in about (the {key} goes to the camera and the Hive)")
        for target in MISSION_LINK.findall(str(m.get("about") or "")):
            if target not in all_ids:
                problems.append(f"{where}: about links to [[{target}]], but there's no mission with that file name (typo?)")
            elif target == m["id"]:
                problems.append(f"{where}: about links to itself with [[{target}]]")
    if not partial:
        for gone in sorted(age_ok(root) - all_ids):
            problems.append(f"{AGE_OK_FILE}: lists {gone}, but there's no mission with that file name (typo, or was it removed?)")
    return problems


def check_one(root, pack, mid, text):
    """Problems for one mission (its file text, saved or not) checked against every other mission as they are now, without
    re-checking the rest: what Mission Management runs on every save. Messages are without the "pack/id.yaml: " in front.
    The full check (check_catalog) still runs on the Missions page, on Scan, on Publish and on GitHub."""
    root = Path(root)
    info, packs, missions = load_catalog(root, fresh=False)   # only read here: no copies of every mission
    try:
        data = yaml.load(text, Loader=_Loader) or {}
    except yaml.YAMLError as e:
        return [f"not valid YAML ({e})"]
    except ValueError as e:
        return [f"has a value that isn't valid ({e}); dates are YYYY-MM-DD"]
    if not isinstance(data, dict):
        return ["should be a list of fields (name: ..., short: ...), not a single value"]
    f = root / pack / f"{mid}.yaml"
    m = _mission(data, f, pack, info.get("source_id", "local"))
    missions = [x for x in missions if x["file"] != str(f)] + [m]
    packs.setdefault(pack, {"id": pack, "name": pack.title()})
    found = check_catalog(root, only={str(f)}, loaded=(info, packs, missions), texts={str(f): text})
    prefix = f"{pack}/{mid}.yaml: "
    return [p[len(prefix):] if p.startswith(prefix) else p for p in found]
