"""search.py: how a search reads. Run: python tools/mission_management/search_test.py"""
import search

fails = 0


def check(q, text, want):
    global fails
    hit = search.match(search.parse(q), [("Step 1", "steps", text, search.fold(text))])
    got = hit["snip"][1] if hit else None
    ok = got == want
    fails += not ok
    print(("PASS" if ok else "FAIL"), repr(q), "→", repr(got))


check("lighthouse dusk", "Visit the Lighthouse at dusk", "Lighthouse")          # every word, anywhere
check("lighthouse dawn", "Visit the Lighthouse at dusk", None)
check('"covered bridge"', "a forgotten Covered  Bridge", "Covered  Bridge")     # together, in order
check('"bridge covered"', "a forgotten Covered Bridge", None)
check("light*", "Lighthouses at dusk", "Lighthouses")                           # * inside a word
check("about * long", "about a mile long", "about a mile long")                 # * alone: one to five words
check("about * long", "about three quarters of a mile long", "about three quarters of a mile long")
check("about * long", "about long", None)
check("cafe", "Coffee at Café Lumière", "Café")                                 # accents and case don't matter
check("don't", "You don’t need tickets", "don’t")                               # curly quotes are straight
check("covered-bridge", "a Covered Bridge", "Covered Bridge")
check("", "anything", None)
check("*", "anything", None)
loose = search.match(search.parse("granville island market"), [("Name", "name", "Granville Island", "granville island")], need=2)
fails += not loose
print("PASS" if loose else "FAIL", "loose: two of three words are enough")

# names first: a look-alike phrase in another mission's description never pushes a name down
def mission(name, desc):
    return [(lb, top, t, search.fold(t)) for lb, top, t in search.fields({"name": name, "description": desc})]


ms = {"desc": mission("Sunset Picnic", "Walk up to the old fire lookout for the view, then picnic."),
      "some": mission("The Lookout Café", "Pie with a view of the old fire road."),
      "all": mission("Fire Lookout Hike", "An old lookout above the river."),
      "has": mission("Old Fire Lookout Loop", "A loop past the old fire lookout."),
      "same": mission("Old Fire Lookout", "Climb to the top.")}
for q, want in (("old fire lookout", ["same", "has", "all", "some", "desc"]),
                ("fire lookout", ["all", "has", "same", "some", "desc"])):
    pats = search.parse(q)
    hits = [(k, search.match(pats, p, q=q)) for k, p in ms.items()]
    got = [k for k, h in sorted([x for x in hits if x[1]], key=lambda x: search.order({**x[1], "name": x[0]}))]
    want = [k for k in want if k in dict(x for x in hits if x[1])]
    ok = got[:3] == want[:3] and got[-1] == "desc"
    fails += not ok
    print(("PASS" if ok else "FAIL"), "names first:", repr(q), got)


# "Is this already a mission?" (the Ideas page): ranked by rare words, so a common word alone never counts
def prep(name, short=""):
    return [(lb, top, t, search.fold(t)) for lb, top, t in [("Name", "name", name), ("Short", "short", short)] if t]


corpus = {f"m{i}": prep(f"Walk {['Mill', 'Bear', 'Fox', 'Elk'][i % 4]} Creek {i}") for i in range(20)}
corpus.update({f"r{i}": prep(f"Float the {['Green', 'Blue', 'Red'][i % 3]} River {i}") for i in range(20)})
corpus.update({f"x{i}": prep(f"Mission {i}", "somewhere nice") for i in range(260)})
corpus["pike"] = prep("Pike Creek Falls Picnic", "A shady picnic below the falls")
corpus["gas"] = prep("Gas Works Park", "Kites over the city")
def like(q):
    return [k for k, sc, _ in search.dupe_rank(search.dupe_words(q), corpus, list(corpus))]
for q, want, why in (
        ("Elk Creek swim", [], "a common word alone (Creek) is never enough"),
        ("River tubing", [], "nor River"),
        ("Pike Creek waterfall", ["pike"], "a rare word shared (Pike) is"),
        ("Gas Works kite flying", ["gas"], "and the place's own name"),
        ("Gas Works", ["gas"], "a short idea too")):
    got = like(q)
    ok = got[:len(want)] == want and (want or not got)
    fails += not ok
    print(("PASS" if ok else "FAIL"), "like:", repr(q), got[:3], "-", why)
print("\nAll checks passed" if not fails else f"\n{fails} failed")
raise SystemExit(1 if fails else 0)
