"""Which US states share a land border, for the Search page's Every state card (site/js/every.js).

With a ZIP set, the card shows your state, then the states that border it, then the closest others. With only a home
state, it shows that state and its neighbors. Corners that only touch at a point (the Four Corners: Arizona and
Colorado, New Mexico and Utah) and water-only borders (Michigan and Illinois across Lake Michigan) don't count.
Alaska and Hawaii border no state. Keys and values are two-letter codes, lower case, as AmbleUtil.placeState() gives them.
"""

BORDERS = {
    "al": "fl ga ms tn", "ak": "", "az": "ca nm nv ut", "ar": "la mo ms ok tn tx", "ca": "az nv or",
    "co": "ks ne nm ok ut wy", "ct": "ma ny ri", "de": "md nj pa", "dc": "md va", "fl": "al ga",
    "ga": "al fl nc sc tn", "hi": "", "id": "mt nv or ut wa wy", "il": "ia in ky mo wi", "in": "il ky mi oh",
    "ia": "il mn mo ne sd wi", "ks": "co mo ne ok", "ky": "il in mo oh tn va wv", "la": "ar ms tx", "me": "nh",
    "md": "dc de pa va wv", "ma": "ct nh ny ri vt", "mi": "in oh wi", "mn": "ia nd sd wi", "ms": "al ar la tn",
    "mo": "ar ia il ks ky ne ok tn", "mt": "id nd sd wy", "ne": "co ia ks mo sd wy", "nv": "az ca id or ut",
    "nh": "ma me vt", "nj": "de ny pa", "nm": "az co ok tx", "ny": "ct ma nj pa vt", "nc": "ga sc tn va",
    "nd": "mn mt sd", "oh": "in ky mi pa wv", "ok": "ar co ks mo nm tx", "or": "ca id nv wa",
    "pa": "de md nj ny oh wv", "ri": "ct ma", "sc": "ga nc", "sd": "ia mn mt nd ne wy",
    "tn": "al ar ga ky mo ms nc va", "tx": "ar la nm ok", "ut": "az co id nv wy", "vt": "ma nh ny",
    "va": "dc ky md nc tn wv", "wa": "id or", "wv": "ky md oh pa va", "wi": "ia il mi mn",
    "wy": "co id mt ne sd ut",
}
BORDERS = {k: v.split() for k, v in BORDERS.items()}

CODES = {
    "Alabama": "al", "Alaska": "ak", "Arizona": "az", "Arkansas": "ar", "California": "ca", "Colorado": "co",
    "Connecticut": "ct", "Delaware": "de", "District of Columbia": "dc", "Florida": "fl", "Georgia": "ga",
    "Hawaii": "hi", "Idaho": "id", "Illinois": "il", "Indiana": "in", "Iowa": "ia", "Kansas": "ks",
    "Kentucky": "ky", "Louisiana": "la", "Maine": "me", "Maryland": "md", "Massachusetts": "ma", "Michigan": "mi",
    "Minnesota": "mn", "Mississippi": "ms", "Missouri": "mo", "Montana": "mt", "Nebraska": "ne", "Nevada": "nv",
    "New Hampshire": "nh", "New Jersey": "nj", "New Mexico": "nm", "New York": "ny", "North Carolina": "nc",
    "North Dakota": "nd", "Ohio": "oh", "Oklahoma": "ok", "Oregon": "or", "Pennsylvania": "pa",
    "Rhode Island": "ri", "South Carolina": "sc", "South Dakota": "sd", "Tennessee": "tn", "Texas": "tx",
    "Utah": "ut", "Vermont": "vt", "Virginia": "va", "Washington": "wa", "West Virginia": "wv",
    "Wisconsin": "wi", "Wyoming": "wy",
}


def problems():
    """Anything wrong with the table: a border listed one way only, or a code that isn't a state."""
    out = []
    for a, near in BORDERS.items():
        for b in near:
            if b not in BORDERS:
                out.append(f"{a}: {b} isn't a state code")
            elif a not in BORDERS[b]:
                out.append(f"{a} borders {b}, but {b} doesn't list {a}")
    if set(BORDERS) != set(CODES.values()):
        out.append("BORDERS and CODES don't cover the same states")
    return out


if __name__ == "__main__":
    found = problems()
    print("\n".join(found) or f"{len(BORDERS)} states, every border listed both ways")
    raise SystemExit(1 if found else 0)
