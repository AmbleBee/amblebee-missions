"""The US honeycomb on the mission map (amblebee.com/map/): every state as a group of small hex cells in its real shape.

    python tools/build_usmap.py            # writes site/usmap.json; run again only to change the map's look

Each ZIP code's center (data/zips.json, US Census) lands in a cell on an equal-area map of the US; a cell belongs to the
state with the most ZIP codes in it. Empty land (deserts, forests) is filled from its neighbors, open water stays open,
and every state gets at least one cell. Alaska and Hawaii are drawn smaller, in the bottom left, like most US maps.
The site reads the result as it is; nothing here runs in the browser.
"""
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ACROSS = 44          # cells across the lower 48
SQ3 = math.sqrt(3)
AROUND = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]
STATES = set("al ak az ar ca co ct de fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm ny nc nd oh ok "
             "or pa ri sc sd tn tx ut vt va wa wv wi wy".split())


def zip_states():
    js = (ROOT / "site/js/util.js").read_text(encoding="utf-8")
    block = js[js.index("var ZIP3 = ["):]
    block = block[:block.index("];") + 1]
    table = [(int(a), int(b), s) for a, b, s in re.findall(r"\[(\d+),\s*(\d+),\s*\"(\w\w)\"\]", block)]

    def state(z):
        if z == "96799":
            return "as"
        n = int(z[:3])
        return next((s for a, b, s in table if a <= n <= b), "")
    return state


def albers(lat, lon, lat0=23, lon0=-96, p1=29.5, p2=45.5):
    f, l = math.radians(lat), math.radians(lon)
    f0, l0, f1, f2 = map(math.radians, (lat0, lon0, p1, p2))
    n = (math.sin(f1) + math.sin(f2)) / 2
    c = math.cos(f1) ** 2 + 2 * n * math.sin(f1)
    r0 = math.sqrt(c - 2 * n * math.sin(f0)) / n
    r = math.sqrt(c - 2 * n * math.sin(f)) / n
    t = n * (l - l0)
    return 6371 * r * math.sin(t), -6371 * (r0 - r * math.cos(t))   # km; y grows downward (south)


def albers_inv(x, y, lat0=23, lon0=-96, p1=29.5, p2=45.5):
    """The reverse of albers(): km (y growing south) back to latitude and longitude."""
    f0, l0, f1, f2 = map(math.radians, (lat0, lon0, p1, p2))
    n = (math.sin(f1) + math.sin(f2)) / 2
    c = math.cos(f1) ** 2 + 2 * n * math.sin(f1)
    r0 = math.sqrt(c - 2 * n * math.sin(f0)) / n
    X, Y = x / 6371, -y / 6371
    rho = math.copysign(math.hypot(X, r0 - Y), n)
    t = math.atan2(X, r0 - Y)
    lat = math.asin(max(-1, min(1, (c - (rho * n) ** 2) / (2 * n))))
    return round(math.degrees(lat), 3), round(math.degrees(l0 + t / n), 3)


def to_cell(x, y, R):
    fq, fr = (SQ3 / 3 * x - y / 3) / R, (2 / 3 * y) / R
    fs = -fq - fr
    q, r, s = round(fq), round(fr), round(fs)
    dq, dr, ds = abs(q - fq), abs(r - fr), abs(s - fs)
    if dq > dr and dq > ds:
        q = -r - s
    elif dr > ds:
        r = -q - s
    return q, r


def center(q, r, R):
    return R * SQ3 * (q + r / 2), R * 1.5 * r


def honeycomb(points, R, fill_gaps=True):
    """points: [(x, y, state)] -> {(q, r): state}"""
    votes = defaultdict(Counter)
    for x, y, s in points:
        votes[to_cell(x, y, R)][s] += 1
    cells = {c: v.most_common(1)[0][0] for c, v in votes.items()}
    # every state gets a cell: one with none takes the cell where most of its ZIP codes are
    have = set(cells.values())
    for s in {p[2] for p in points} - have:
        mine = Counter(to_cell(x, y, R) for x, y, st in points if st == s)
        cells[mine.most_common(1)[0][0]] = s
    if not fill_gaps:
        return cells
    nb = lambda c: [(c[0] + dq, c[1] + dr) for dq, dr in AROUND]  # noqa: E731
    # empty land: a cell with 4+ filled neighbors joins the state most of them belong to, a few rounds over
    for _ in range(3):
        add = {}
        for c in {n for c in cells for n in nb(c)} - set(cells):
            ns = [cells[n] for n in nb(c) if n in cells]
            if len(ns) >= 4:
                add[c] = Counter(ns).most_common(1)[0][0]
        if not add:
            break
        cells.update(add)
    # holes walled in on every side (not open water reaching the edge) are land too
    qs, rs = [c[0] for c in cells], [c[1] for c in cells]
    q0, q1, r0, r1 = min(qs) - 1, max(qs) + 1, min(rs) - 1, max(rs) + 1
    outside, todo = set(), [(q0, r0)]
    while todo:
        c = todo.pop()
        if c in outside or c in cells or not (q0 <= c[0] <= q1 and r0 <= c[1] <= r1):
            continue
        outside.add(c)
        todo.extend(nb(c))
    for q in range(q0, q1 + 1):
        for r in range(r0, r1 + 1):
            if (q, r) not in cells and (q, r) not in outside:
                ns = [cells[n] for n in nb((q, r)) if n in cells]
                cells[(q, r)] = Counter(ns).most_common(1)[0][0]
    return cells


def pieces(cs):
    """A state's cells as connected pieces, biggest first."""
    left, out = set(cs), []
    while left:
        todo = [left.pop()]
        part = set(todo)
        while todo:
            c = todo.pop()
            for a, b in AROUND:
                nb = (c[0] + a, c[1] + b)
                if nb in left:
                    left.remove(nb); part.add(nb); todo.append(nb)
        out.append(part)
    return sorted(out, key=len, reverse=True)


def main():
    zips = json.loads((ROOT / "data/zips.json").read_text(encoding="utf-8"))["zips"]
    state = zip_states()
    pts = defaultdict(list)
    for z, (lat, lon) in zips.items():
        s = state(z)
        if s in STATES:
            pts[s].append((lat, lon))

    # the lower 48
    low = [(*albers(lat, lon), s) for s, ll in pts.items() if s not in ("ak", "hi") for lat, lon in ll]
    xs = [p[0] for p in low]
    R = (max(xs) - min(xs)) / ACROSS / SQ3
    cells = honeycomb(low, R)
    where = {}   # each cell's center as latitude and longitude, so a state's own page can use this shape too
    # a stray bit cut off from the rest of its state (a ZIP code's center just over a border) joins the state around it
    for _ in range(3):
        moved = False
        for s in set(cells.values()):
            for part in pieces([c for c, v in cells.items() if v == s])[1:]:
                if len(part) > 3:
                    continue
                around = Counter(cells[n] for c in part for n in [(c[0] + a, c[1] + b) for a, b in AROUND] if n in cells and cells[n] != s)
                if around:
                    for c in part:
                        cells[c] = around.most_common(1)[0][0]
                    moved = True
        if not moved:
            break

    def bounds(cs):
        cx = [center(q, r, R)[0] for q, r in cs]
        cy = [center(q, r, R)[1] for q, r in cs]
        return min(cx), max(cx), min(cy), max(cy)
    x0, x1, y0, y1 = bounds(cells)
    for c in cells:
        where[c] = albers_inv(*center(*c, R))

    # Alaska, drawn at about a third of its size, and Hawaii at about the same size as the lower 48, in the bottom left.
    # Each is laid on the same grid, moved by whole cells so the honeycomb lines up.
    def inset(code, shrink, lat0, lon0, p1, p2, at_x, at_y):
        p = [(*[v / shrink for v in albers(lat, lon, lat0, lon0, p1, p2)], code) for lat, lon in pts[code]]
        mine = honeycomb(p, R, fill_gaps=code == "ak")
        ll = {c: albers_inv(*[v * shrink for v in center(*c, R)], lat0, lon0, p1, p2) for c in mine}
        bx0, _, _, by1 = bounds(mine)
        # shift so its left edge sits at at_x and its bottom at at_y, by whole cells (r even, so rows keep their offset)
        dr = round((at_y - by1) / (R * 1.5) / 2) * 2
        dq = round((at_x - bx0) / (R * SQ3) - dr / 2)
        where.update({(q + dq, r + dr): ll[(q, r)] for (q, r) in mine})
        return {(q + dq, r + dr): s for (q, r), s in mine.items()}
    cells.update(inset("ak", 3.2, 50, -154, 55, 65, x0, y1 + R * 1.5))
    cells.update(inset("hi", 1.0, 13, -157, 8, 18, x0 + (x1 - x0) * 0.24, y1 + R * 1.5))

    # where each state's label goes: its cell farthest from its edge, and nearest its middle when tied
    by = defaultdict(list)
    for c, s in cells.items():
        by[s].append(c)
    labels = {}
    for s, cs in by.items():
        mx = sum(center(*c, R)[0] for c in cs) / len(cs)
        my = sum(center(*c, R)[1] for c in cs) / len(cs)
        mine = set(cs)

        def depth(c):
            d, ring = 0, {c}
            while d < 4 and all(n in mine for x in ring for n in [(x[0] + a, x[1] + b) for a, b in AROUND]):
                ring = {(x[0] + a, x[1] + b) for x in ring for a, b in AROUND}
                d += 1
            return d
        best = max(cs, key=lambda c: (depth(c), -math.hypot(center(*c, R)[0] - mx, center(*c, R)[1] - my)))
        labels[s] = [best[0], best[1], len(cs)]

    # cells: [q, r, state, latitude, longitude] (the cell's center). km: how far a cell reaches from its center, in km on
    # the ground, for each state (Alaska's cells are drawn smaller, so each covers more).
    out = {"source": "US Census ZIP code centers (data/zips.json), by tools/build_usmap.py",
           "cells": sorted([q, r, s, *where[(q, r)]] for (q, r), s in cells.items()),
           "km": {"*": round(R, 2), "ak": round(R * 3.2, 2), "hi": round(R, 2)}, "labels": labels}
    (ROOT / "site/usmap.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    counts = Counter(cells.values())
    print(f"{len(cells)} cells; smallest: " + ", ".join(f"{s} {n}" for s, n in sorted(counts.items(), key=lambda x: x[1])[:10]))
    missing = STATES - set(counts)
    assert not missing, f"states without a cell: {missing}"


if __name__ == "__main__":
    main()
