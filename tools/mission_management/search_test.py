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
print("\nAll checks passed" if not fails else f"\n{fails} failed")
raise SystemExit(1 if fails else 0)
