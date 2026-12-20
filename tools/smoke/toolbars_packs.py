"""Browser tests: the header on one line, the Start mission bar, the list toolbar before the catalog arrives, and a pack
page's filters, sort and distance (site/nav.js, site/js/current.js, site/js/packfilter.js).

Run just these: SMOKE_FILE=toolbars_packs python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
from smoke.harness import DESKTOP, PHONE, TIMEOUT_MS


def t_header_stays_on_one_line(site, catalog):
    page = site.open("/about/", viewport={"width": 880, "height": 700})
    page.wait_for_function("() => document.querySelectorAll('.top nav > a.is-folded').length > 0")
    brand = page.locator(".top .brand").bounding_box()
    nav = page.locator(".top nav").bounding_box()
    assert nav["y"] < brand["y"] + brand["height"] and nav["height"] < 64, "the links sit beside the logo, not on a line below"
    folded = page.eval_on_selector_all(".top nav > a.is-folded", "els => els.map(e => e.textContent)")
    assert "Bee trail" in folded, folded
    assert page.locator(".top .menu summary .menu-burger").is_visible(), "More shows its three lines"
    page.click(".top .menu summary")
    assert page.locator(".menu-panel a.is-folded:has-text('Bee trail')").is_visible(), "what didn't fit is in More"
    wide = site.open("/about/", viewport={"width": 1400, "height": 700})
    wide.wait_for_selector(".top nav > a")
    wide.wait_for_timeout(300)
    left = wide.eval_on_selector_all(".top nav > a.is-folded", "els => els.map(e => e.textContent)")
    assert left in ([], ["Bee trail"]), f"with room, everything (or all but the last) stays in the bar: {left}"   # browsers measure text a little differently

def t_start_mission_bar(site, catalog):
    """Start mission puts a small bar at the top of every page, with the photo prompts to tick off, until the
    mission is marked done or stopped; Your profile shows it too (site/js/current.js)."""
    m = next(x for x in catalog["missions"] if len(x.get("steps") or []) >= 3 and x["pack"] != "anywhere")
    page = site.open(f"/missions/{m['id']}/")
    page.on("dialog", lambda d: d.accept())
    page.click(".mstart")
    page.wait_for_selector("#on-mission .mbar-step")
    assert m["name"] in page.inner_text("#on-mission") and page.inner_text(".mstart") == "You're on this one"
    assert page.locator(".mbar-step").count() == len(m["steps"][:12]), "the prompts show right away"
    assert "null" not in page.inner_text("body"), "no stray text"
    page.click(".mbar-step >> nth=0")
    assert page.inner_text(".mbar-prog").startswith("1 of "), page.inner_text(".mbar-prog")
    other = page
    other.goto(site.base + "/about/")   # a page without done.js: the bar still shows, with the tick
    other.wait_for_selector("#on-mission")
    assert other.inner_text(".mbar-prog").startswith("1 of ") and "null" not in other.inner_text("body")
    other.click(".mbar-done")
    other.wait_for_url(f"**/missions/{m['id']}/#done")
    other.wait_for_timeout(400)
    assert other.evaluate("document.activeElement.className").find("done-mark") >= 0, "the bar's Mark done points at the mission's own"
    other.click(".done-mark")
    other.wait_for_selector("#on-mission", state="detached")
    d = other.evaluate("JSON.parse(localStorage.getItem('amble.done'))")
    assert any(c["mission"] == m["full_id"] for c in d["done"]) and "current" not in d["settings"], "done ends the mission"
    other.keyboard.press("Escape")
    other.click(".mstart")
    other.wait_for_selector("#on-mission")
    other.goto(site.base + "/me/")
    other.wait_for_selector(".current-card")
    assert m["name"] in other.inner_text(".current-slot") and other.locator(".current-slot .mbar-step").count() == len(m["steps"][:12])
    other.click(".mbar-x")
    other.click(".mbar-stop-yes")
    other.wait_for_selector("#on-mission", state="detached")
    assert "current" not in other.evaluate("JSON.parse(localStorage.getItem('amble.done')).settings"), "stopping clears it"
    phone = site.open(f"/missions/{m['id']}/", PHONE)
    phone.click(".mstart")
    phone.wait_for_selector("#on-mission")
    assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the bar fits a phone"


def t_all_missions_toolbar_is_there_before_the_catalog(site, catalog):
    """The toolbar is drawn before catalog.json arrives, so the list doesn't jump down when it does; a Set made while it
    loads still counts, the moods' pill moves to the one picked, and with no catalog the toolbar goes and the list stays."""
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    held = []
    ctx.route("**/catalog.json*", lambda route: held.append(route))

    def opened():
        held.clear()
        page = ctx.new_page()
        page.set_default_timeout(TIMEOUT_MS)
        page.on("pageerror", lambda e: site.errors.append(f"/search/: {e}"))
        page.goto(site.base + "/search/?in=missions")
        page.wait_for_selector(".pf-tray .pf-search")
        assert held and not page.locator(".pf-panel").count(), "the toolbar is there while the catalog is still on its way"
        return page

    page = opened()
    top = page.evaluate("document.querySelector('.pack-cards').getBoundingClientRect().top")
    held[0].continue_()
    page.wait_for_selector(".pf-panel", state="attached")
    assert page.evaluate("document.querySelector('.pack-cards').getBoundingClientRect().top") == top, "the list didn't move"
    assert page.locator(".pf-pack option").count() > 2, "the pack menu got its packs"
    pill = "document.querySelector('.pf-modes .seg-thumb').getBoundingClientRect().left"
    first = page.evaluate("document.querySelector('.pf-modes label > span').getBoundingClientRect().left")
    page.wait_for_selector(".pf-modes.seg-live")
    assert abs(page.evaluate(pill) - first) < 2, "the pill starts on Anything"
    page.click(".pf-modes label:has-text('An adventure')")
    page.wait_for_timeout(400)
    assert page.evaluate(pill) > first + 20, "and slides to the one picked"
    page.close()

    page = opened()
    assert page.is_disabled(".pf-sort:not(.pf-pack) option[value=near]"), "no place yet: no distance sorts"
    page.fill(".pf-place", "97201")
    page.click(".pf-from button")
    assert page.url == site.base + "/search/?in=missions", "the form doesn't send the page away"
    held[0].continue_()
    page.wait_for_selector(".pack-cards .pf-dist")
    assert "97201" in page.inner_text(".pf-place-msg") and page.input_value(".pf-sort:not(.pf-pack)") == "near", "the early Set counts"
    ctx.close()

    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    ctx.route("**/catalog.json*", lambda route: route.fulfill(status=500, body=""))
    page = ctx.new_page()
    page.set_default_timeout(TIMEOUT_MS)
    page.goto(site.base + "/search/")
    page.wait_for_function("() => !document.querySelector('.pack-filters').children.length")
    assert page.locator(".pack-cards a.card:visible").count() > 2, "no catalog: no toolbar, the full list"
    ctx.close()


def t_pack_page_filters_and_sort(site, catalog):
    """A pack page narrows and sorts its own cards with the homepage's filters (site/js/packfilter.js), and the
    popup ticket's "Mission 3 in Amble Oregon" links to the pack page."""
    pack = max({x["pack"] for x in catalog["missions"]}, key=lambda p: sum(1 for x in catalog["missions"] if x["pack"] == p))
    ms = [x for x in catalog["missions"] if x["pack"] == pack]
    page = site.open(f"/packs/{pack}/")
    page.wait_for_selector(".pf-bar")
    total = page.locator(".pack-cards a.card").count()
    assert total == len(ms), (total, len(ms))
    page.click(".pf-modes label:has-text('A date')")
    dates = sum(1 for x in ms if x["mode"] in ("date", "both"))
    assert page.locator(".pack-cards a.card:visible").count() == dates, "mood: dates and both"
    page.click(".pf-more")
    page.click(".pf-panel [data-pf=cost] label:has-text('Free')")
    free = sum(1 for x in ms if x["mode"] in ("date", "both") and x["cost"] == "free")
    assert page.locator(".pack-cards a.card:visible").count() == free
    assert (page.inner_text(".pf-count") == f"Showing {free} of {total}") if free < total else True
    page.click(".pf-panel .filters-bar .linkish")
    assert page.locator(".pack-cards a.card:visible").count() == total and page.inner_text(".pf-count") == ""
    page.select_option(".pf-sort", "az")
    names = page.eval_on_selector_all(".pack-cards a.card h2", "e => e.map(x => x.textContent)")
    assert names == sorted(names, key=str.lower) or names[0] <= names[-1], names[:3]
    page.select_option(".pf-sort", "new")
    first = page.get_attribute(".pack-cards a.card >> nth=0", "href")
    newest = max(ms, key=lambda x: (x.get("released") or x.get("checked") or ""))
    assert (newest.get("released") or newest.get("checked") or "") == max((x.get("released") or x.get("checked") or "") for x in ms)
    assert first.strip("/").split("/")[-1] in {x["id"] for x in ms if (x.get("released") or x.get("checked") or "") == (newest.get("released") or newest.get("checked") or "")}
    home = site.home(f"/#mission={ms[0]['full_id']}")
    home.wait_for_selector(".ticket .source a")
    assert home.get_attribute(".ticket .source a", "href") == f"/packs/{pack}/"


def t_pack_page_distance_from_a_zip(site, catalog):
    """A pack page's Distance from box sorts closest or farthest first and shows each card's distance."""
    pack = "oregon" if any(x["pack"] == "oregon" for x in catalog["missions"]) else catalog["missions"][0]["pack"]
    page = site.open(f"/packs/{pack}/")
    page.wait_for_selector(".pf-place")
    assert page.is_disabled(".pf-sort option[value=near]"), "no place yet: no distance sorts"
    page.fill(".pf-place", "97201")
    page.click(".pf-from button")
    page.wait_for_selector(".pack-cards .pf-dist")
    assert page.input_value(".pf-sort") == "near" and "97201" in page.inner_text(".pf-place-msg")
    def miles():
        out = []
        for t in page.eval_on_selector_all(".pack-cards a.card", "e => e.map(c => (c.querySelector('.pf-dist') || {}).textContent || '')"):
            if t:
                out.append(0.05 if t.startswith("under") else float(t.split()[0]))
        return out
    near = miles()
    assert near == sorted(near) and len(near) > 1, near[:5]
    page.select_option(".pf-sort", "far")
    far = miles()
    assert far == sorted(far, reverse=True), far[:5]
    page.fill(".pf-place", "Nowhere Special, ZZ")
    page.click(".pf-from button")
    page.wait_for_selector(".pf-place-msg >> text=Couldn't find")
