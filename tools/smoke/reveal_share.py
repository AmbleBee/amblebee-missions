"""Browser tests: picking without a ZIP, the first tap, the sealed note card and letter, the reveal and mission view,
sharing and saving, zero results, ZIP and units, announcements and the 404 page (site/js/main.js, reveal.js, core.js).

Run just these: SMOKE_FILE=reveal_share python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import re

from smoke.harness import PHONE
from smoke.helpers import all_missions, done, more_filters, set_place, sheet


def t_a_pick_without_a_zip_offers_real_places(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    assert page.is_visible("#reveal-near"), "no ZIP yet: the pick says how to get real places"
    page.click("#reveal-near-btn")
    page.wait_for_function("() => document.activeElement && document.activeElement.id === 'zip-input'")
    assert not page.is_visible("#reveal") and page.is_visible("#pick-sheet")
    set_place(page, "97201")
    page.wait_for_selector(".zip-set")
    page.click("#sheet-open")
    page.wait_for_selector("#reveal-title")
    assert not page.is_visible("#reveal-near"), "with a ZIP set there's nothing to nudge"


def t_zip_prefers_nearby_places(site, catalog):
    page = site.home()
    set_place(page, "97201")
    page.wait_for_selector(".zip-set")
    page.evaluate("Math.random = () => 0")
    page.click("#sheet-open")
    page.wait_for_selector("#reveal-title")
    assert page.is_visible(".place .dist"), "with a ZIP set, this pick should be a nearby place"


def t_first_tap_asks_where_you_are_once(site, catalog):
    page = site.home(first_visit=True)
    page.click("#roll-btn")
    page.wait_for_selector("#pick-sheet[open]")
    assert page.is_visible("#sheet-first") and page.is_visible("#sheet-skip")
    assert page.evaluate("document.activeElement.id") == "zip-input"
    page.click("#sheet-skip")
    page.wait_for_selector("#reveal-title")
    page.goto(site.base + "/")
    page.wait_for_selector("#ticket-slot .env")
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    assert not page.is_visible("#pick-sheet"), "asked once per device"
    page = site.home(first_visit=True)
    page.click("#filters-toggle")
    assert page.is_hidden("#sheet-first") and page.is_visible("#filters-done"), "Filters opens the plain sheet"


def t_note_card_survives_and_seals(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    page.click('#reveal-actions button:has-text("Share this mission")')
    page.fill(".gc-to", "Sam")
    page.fill(".gc-from", "Alex")
    page.fill(".gc-note", "Pack a jacket")
    page.mouse.click(5, 5)   # a tap on the dim area
    assert page.is_visible(".gc-note"), "a card with writing on it must stay open"
    page.click("#gift-dialog .x-close")
    page.click('#reveal-actions button:has-text("Share this mission")')
    assert page.input_value(".gc-note") == "Pack a jacket"
    page.click('.gift-form button[type="submit"]')
    page.wait_for_selector(".gift-link")
    link = page.input_value(".gift-link")

    opened = site.open(link.replace(site.base, ""))
    opened.wait_for_selector("text=Alex sent you a mission.")
    opened.click(".env-open")
    opened.wait_for_selector(".gift-body")
    assert opened.inner_text(".gift-body") == "Pack a jacket"


def t_sealed_letter_stays_sealed_with_a_remembered_zip(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    page.click('#reveal-actions button:has-text("Share this mission")')
    page.fill(".gc-to", "Sam")
    page.fill(".gc-from", "Alex")
    page.click('button:has-text("Seal it")')
    page.wait_for_selector(".gift-link")
    link = page.input_value(".gift-link").replace(site.base, "")
    page.goto(site.base + "/contact/")   # a different page, so the link below is a fresh start
    page.evaluate("localStorage.setItem('amble.zip', '97201')")
    page.goto(site.base + link)
    page.wait_for_selector(".env-open")
    page.wait_for_function("() => S.here")
    assert page.is_visible(".env-open"), "the letter must wait for its Open button"
    page.click(".env-open")
    page.wait_for_selector("#reveal-title")


def t_back_closes_the_card(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    page.click('#reveal-actions button:has-text("Share this mission")')
    page.fill(".gc-note", "Pack a jacket")
    page.go_back()
    page.wait_for_selector("#gift-dialog", state="hidden")
    assert page.is_visible("#roll-btn")


def t_no_places_nearby_says_so(site, catalog):
    page = site.home()
    set_place(page, "59001")
    page.wait_for_selector(".zip-set")
    assert "No places within 30 mi" in page.inner_text("#match-count")
    anywhere = sum(1 for m in catalog["missions"] if m["pack"] == "anywhere")
    assert str(anywhere) in page.inner_text("#sheet-open"), "do-anywhere missions can still be picked"


def t_sheet_locks_the_page_behind_it(site, catalog):
    page = site.home(viewport=PHONE)
    page.click("#near-toggle")
    page.wait_for_selector("#pick-sheet[open]")
    assert page.evaluate("getComputedStyle(document.documentElement).overflowY") == "hidden"
    box = page.locator("#pick-sheet").bounding_box()
    assert box["x"] == 0 and box["width"] >= PHONE["width"] - 20, "a full-width sheet on phones"   # less a scrollbar, in some browsers
    assert page.locator("#sheet-open").bounding_box()["y"] < PHONE["height"], "its Open button is on screen"
    page.keyboard.press("Escape")
    assert page.is_hidden("#pick-sheet")


def t_saving_an_image_downloads_it(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    with page.expect_download() as download:
        page.click('#reveal-actions button:has-text("Save as image")')
    assert download.value.suggested_filename.endswith(".png")


def t_phone_shows_the_main_button_first(site, catalog):
    page = site.home(viewport=PHONE)
    box = page.locator("#roll-btn").bounding_box()
    assert box["y"] + box["height"] <= PHONE["height"]
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def t_near_you_says_where_it_picks_from(site, catalog):
    """Under Give me a mission: Near you (where it's picking from) and Filters, both on screen on a phone."""
    page = site.home(viewport=PHONE)
    btn, near = page.locator("#roll-btn").bounding_box(), page.locator("#near-toggle").bounding_box()
    assert btn["y"] < near["y"] and near["y"] + near["height"] <= PHONE["height"]
    assert page.inner_text("#near-label") == "Near you"
    set_place(page, "97201")
    page.wait_for_selector(".near-pick .within", state="visible")
    assert page.inner_text("#near-label") == "Near 97201"
    state = next(p for p in catalog["packs"] if p["count"] and p["id"] not in ("anywhere", "general"))
    page.select_option("#pack-select", state["id"])
    assert page.inner_text("#near-label") == state["name"], "one pack picked: it says which"


def t_who_is_coming_widens_keeps_kids_safe_and_skips_romantic(site, catalog):
    page = site.home()
    sheet(page)
    page.select_option("#pack-select", "all")

    def fits():
        return page.evaluate("pool().map((m) => m.full_id)")

    def pick(who):
        page.click(f'[data-filter="who"] label:has(input[value="{who}"])')

    pick("friends")
    friends = fits()
    pick("family")
    both = fits()
    assert len(both) >= len(friends), "picking more people should never narrow the results"
    pick("friends")
    family = fits()
    by_id = {m["full_id"]: m for m in catalog["missions"]}
    assert any(by_id[i]["mode"] in ("adventure", "both") for i in family), "family should still get adventures"
    assert not any("romantic" in (by_id[i].get("themes") or []) or by_id[i]["mode"] == "date" for i in both)
    pick("friends")
    pick("family")
    pick("kids")
    kids = fits()
    assert kids, "friends + kids should find missions"
    assert all("kids" in (by_id[i].get("who") or []) for i in kids), "with Kids picked, every mission must welcome kids"
    assert not any("drinks" in (by_id[i].get("themes") or []) for i in kids)
    assert not any(by_id[i]["id"] in ("saluti-cellars-highland-cattle", "exploratorium-after-dark") for i in kids)
    pick("kids")
    pick("friends")
    pick("family")
    done(page)
    page.check('input[name="mode"][value="adventure"]', force=True)
    assert fits(), "family + adventure should find missions"


def t_cards_are_links_with_real_addresses(site, catalog):
    page = all_missions(site)
    card = page.locator(".pack-cards a.card").first
    href = card.get_attribute("href")
    assert re.fullmatch(r"/missions/[a-z0-9-]+/", href), href
    card.click()
    page.wait_for_selector(".ticket h1")
    assert page.url.endswith(href)


def t_reveal_links_to_the_full_page(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    link = page.locator('#reveal a.full-page').first
    href = link.get_attribute("href")
    assert re.match(r"/missions/[a-z0-9-]+/", href), href
    link.click()
    page.wait_for_selector(".page .ticket h1")
    assert page.locator(".page a.full-page").count() == 0, "no full-page button on the full page itself"


def t_share_without_a_note_is_the_mission_page(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    title = page.inner_text("#reveal-title")
    page.click('#reveal-actions button:has-text("Share this mission")')
    page.click('button:has-text("Share without a note")')
    page.wait_for_selector(".gift-link")
    link = page.input_value(".gift-link")
    assert re.search(r":\d+/missions/[a-z0-9-]+/$", link), "a plain link to the mission's own page, so chats show its preview"
    page.goto(link)
    assert page.inner_text("h1").strip() == title.strip()


def t_mission_page_shares_in_one_click(site, catalog):
    mission = catalog["missions"][0]
    path = f"/missions/{mission['id']}/"
    page = site.open(path)
    page.click('a:has-text("Share this mission")')              # the card writer opens straight away
    page.wait_for_selector(".gc-note")
    assert "do=card" not in page.url, "refreshing shouldn't open the card writer again"
    page = site.open(path)
    with page.expect_download() as saved:                       # and Save as image saves in one click
        page.click('a:has-text("Save as image")')
    assert saved.value.suggested_filename.endswith(".png")


def t_zero_results_offer_a_way_out(site, catalog):
    page = site.home()
    more_filters(page)
    page.select_option("#pack-select", "all")
    for chip in ('[data-filter="effort"] label:has(input[value="hard"])', '[data-filter="cost"] label:has(input[value="free"])',
                 '[data-filter="setting"] label:has(input[value="indoor"])'):
        page.click("#pick-sheet " + chip)
    assert page.is_disabled("#sheet-open")
    done(page)
    page.wait_for_selector("text=Nothing matches, yet.")
    assert "would open up" in page.inner_text(".env-sub")
    page.click('#ticket-slot button:has-text("Clear all")')
    assert page.locator(".env-title:has-text('Nothing matches')").count() == 0


def t_zip_can_be_remembered_and_units_keep_distance(site, catalog):
    page = site.home()
    set_place(page, "12")
    page.wait_for_selector("text=A ZIP code is 5 numbers")
    set_place(page, "97201")
    page.wait_for_selector(".zip-set")
    assert page.input_value("#within-select") == "30"
    page.click('.units button[data-unit="km"]')
    assert page.input_value("#within-select") == "50"
    page.click('.units button[data-unit="mi"]')
    page.click("text=Remember on this device")
    page.reload()
    page.wait_for_selector(".zip-set", state="attached")
    assert page.inner_text("#near-label") == "Near 97201", "a remembered ZIP shows under the button"
    sheet(page)
    assert "null" not in page.inner_text("#zip-status"), "remembered: no stray text where the Remember button was"
    page.click(".zip-clear")
    page.reload()
    page.wait_for_selector("#ticket-slot .env", state="attached")
    assert page.locator(".zip-set").count() == 0


def t_mission_view_has_its_own_title_and_heading(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    assert page.title().startswith(page.inner_text("#reveal-title"))
    assert page.evaluate("document.querySelector('#reveal-title').tagName") == "H1"
    page.click('#reveal-actions button:has-text("Start over")')
    page.wait_for_selector("#roll-btn")
    assert page.title() == "AmbleBee: Date Ideas and Adventures Near You"


def t_search_results_are_announced(site, catalog):
    page = all_missions(site)
    assert page.get_attribute(".pf-count", "aria-live") == "polite"
    page.fill(".pf-search", "museum")
    page.wait_for_function("() => document.querySelector('.pf-count').textContent.includes('museum')")


def t_files_have_versions_and_404_is_branded(site, catalog):
    page = site.open("/404.html")
    assert "doesn't go anywhere" in page.inner_text("h1")
    page = site.home()
    assert page.locator('script[src*="js/core.js?v="]').count() == 1
    assert page.locator('link[href*="style.css?v="]').count() == 1


def t_404_page_has_no_canonical(site, catalog):
    """A missing address gets the branded 404 (real 404 status, noindex) with no canonical link; real pages keep theirs."""
    mission = catalog["missions"][0]
    site.missing.add("/missions/not-a-mission/")
    page = site.open("/missions/not-a-mission/")
    status = page.request.get(site.base + "/missions/not-a-mission/").status
    assert status == 404, f"status {status}"
    assert "doesn't go anywhere" in page.inner_text("h1")
    assert page.locator('meta[name="robots"][content="noindex"]').count() == 1
    assert page.locator('link[rel="canonical"]').count() == 0, "the 404 page has no canonical"
    for path in ("/", f"/missions/{mission['id']}/", f"/packs/{mission['pack']}/", "/faq/"):
        found = site.open(path).locator('link[rel="canonical"]')
        assert found.count() == 1 and found.get_attribute("href").endswith(path), f"{path} keeps its canonical"
