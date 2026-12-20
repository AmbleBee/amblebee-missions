"""Browser tests: the state map's shapes on computers and phones, scripted scrolls under reduced motion, and the map
from the keyboard (site/js/map.js, pages/map.html, site/js/util.js).

Run just these: SMOKE_FILE=maps python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import json
import re

from smoke.harness import DESKTOP, ROOT


def t_map_draws_real_shapes_and_works_on_a_phone(site, catalog):
    page = site.open("/map/")
    page.wait_for_selector("#map-svg a.us-st")
    states = page.eval_on_selector_all("#map-svg a.us-st:not(.tag):not(.any)", "as => as.map(a => a.getAttribute('href'))")
    assert len(states) == 50 and "#florida" in states, f"every state drawn: {len(states)}"
    if any(m["pack"] == "anywhere" for m in catalog["missions"]):   # Amble Anywhere: an island in the Gulf that opens its own list
        page.click("#map-svg a.any path")
        page.wait_for_selector("#map-side li.mi")
        assert page.url.endswith("#anywhere"), f"Amble Anywhere opens #anywhere, not {page.url}"
        n = sum(1 for m in catalog["missions"] if m["pack"] == "anywhere")
        got = page.eval_on_selector_all("#map-side li.mi", "l => l.length")
        assert got == n, f"Amble Anywhere lists {got} of {n} missions"
        page.click("#map-crumbs a")
        page.wait_for_selector("#map-svg a.us-st:not(.tag)")
    m = json.loads((site.folder / "usmap.json").read_text(encoding="utf-8"))
    by = {}
    for q, r, st, *_ in m["cells"]:
        by.setdefault(st, set()).add((q, r))
    for st, cells in by.items():      # each state is one piece: Florida hangs off the bottom of Georgia and Alabama
        if st == "hi":
            continue                   # islands
        seen, todo = set(), [next(iter(cells))]
        while todo:
            c = todo.pop()
            if c in seen or c not in cells:
                continue
            seen.add(c)
            todo += [(c[0] + a, c[1] + b) for a, b in ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1))]
        assert len(seen) == len(cells) or st in ("mi", "ak"), f"{st} is in pieces"
    page.click("#map-svg a.tag[href='#rhode-island'] rect")
    page.wait_for_function("() => location.hash === '#rhode-island' && document.querySelector('#map-crumbs b')")
    tall = page.locator("#map-svg").bounding_box()["height"]
    page.locator("#map-svg a[aria-label$='mission'] path, #map-svg a[aria-label$='missions'] path").first.click()
    page.wait_for_selector("#map-side li.mi, #map-side .empty")
    page.go_back()
    page.wait_for_function("() => location.hash === '#rhode-island' && !document.getElementById('map-main').classList.contains('area')")
    assert abs(page.locator("#map-svg").bounding_box()["height"] - tall) < 2, "back from a close-up, the state map is full size again"
    phone = site.open("/map/", {"width": 390, "height": 844})
    phone.wait_for_selector("#map-jump-sel")
    phone.select_option("#map-jump-sel", "oregon")
    phone.wait_for_function("() => location.hash === '#oregon'")
    assert phone.locator("#map-jump-sel").count() == 0, "the state menu is only on the US map"
    phone.wait_for_selector("#map-svg a[aria-label*='mission']:not([aria-label*=': 0 '])")
    # click the shape inside the link, as a mouse does: Firefox and WebKit give an SVG <a> no size of its own, so
    # Playwright would wait for it to "become visible" forever
    phone.locator("#map-svg a[aria-label$='missions'] path").first.click()
    phone.wait_for_selector("#map-side li.mi")
    svg, side = phone.locator("#map-svg").bounding_box(), phone.locator("#map-side").bounding_box()
    assert side["y"] >= svg["y"] + svg["height"] - 1 and side["width"] > 300, "on a phone the missions go under the honeycomb, full width"
    assert phone.locator("#map-side li.mi .tags i").count() > 0, "each mission has its tags"


def t_scripted_scrolls_respect_reduced_motion(site, catalog):
    """A script asking for a smooth scroll isn't covered by the stylesheet's reduced-motion rule, so every one goes
    through AmbleUtil.scrollHow() (or checks the preference itself)."""
    bad = []
    for f in sorted((ROOT / "site").rglob("*.js")):
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"behavior:\s*['\"]smooth['\"]", line) and not re.search(r"REDUCED\(\)|scrollHow|reduced-motion", line):
                bad.append(f"{f.relative_to(ROOT)}:{n}")
    assert not bad, f"smooth scrolls that ignore reduced motion: {bad}"
    page = site.open("/")
    assert page.evaluate("AmbleUtil.scrollHow()") == "auto", "asked for less motion (these tests run that way): no smooth scrolling"
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="no-preference")
    other = ctx.new_page()
    other.goto(site.base + "/")
    assert other.evaluate("AmbleUtil.scrollHow()") == "smooth"


def t_map_works_from_the_keyboard(site, catalog):
    """Without a mouse: the states come A to Z, the state menu is there on a computer too, opening a state keeps focus
    on the page, and Tab skips the empty land in a state."""
    page = site.open("/map/")
    page.wait_for_selector("#map-svg a.us-st")
    assert page.is_visible("#map-jump-sel"), "the state menu, on a computer too"
    labels = page.eval_on_selector_all("#map-svg a.us-st", "as => as.map(a => a.classList.contains('any') ? '~' : a.getAttribute('aria-label'))")
    assert labels[:-1] == sorted(labels[:-1], key=str.lower) if labels[-1] == "~" else labels == sorted(labels, key=str.lower), \
        "Tab goes through the states A to Z, Amble Anywhere last"
    page.focus("#map-svg a[href='#oregon']")
    page.keyboard.press("Enter")
    page.wait_for_function("() => location.hash === '#oregon' && document.querySelector('#map-crumbs b')")
    page.wait_for_selector("#map-svg a[aria-label*='mission']")
    assert page.evaluate("document.activeElement.id") == "map-hand", "focus lands on the new heading, not the top of the page"
    empty = page.eval_on_selector_all("#map-svg a[aria-label$='no missions yet']", "as => as.map(a => a.getAttribute('tabindex'))")
    full = page.eval_on_selector_all("#map-svg a[aria-label$='mission'], #map-svg a[aria-label$='missions']", "as => as.map(a => a.getAttribute('tabindex'))")
    assert full and all(t is None for t in full), "areas with missions are in the Tab order"
    assert all(t == "-1" for t in empty), "empty land isn't"
    for _ in range(12):                     # past the crumbs and the state's card, into the map
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.closest('#map-svg') !== null"):
            break
    assert page.evaluate("/missions?$/.test(document.activeElement.getAttribute('aria-label') || '')"), \
        "Tab reaches the map, and its first stop is an area with missions"
