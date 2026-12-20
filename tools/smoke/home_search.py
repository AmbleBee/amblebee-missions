"""Browser tests: the home page, Search (/search/, its scopes and place cards), the old list addresses, filters, the
homepage sheet and the sliding toggles (site/js/main.js, every.js, search.js, sitesearch.js, packfilter.js, util.js).

Run just these: SMOKE_FILE=home_search python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import json
import re
from pathlib import Path

from smoke.harness import DESKTOP, PHONE
from smoke.fake_intake import INTAKE
from smoke.helpers import all_missions, done, set_place, sheet, shown_cards


def t_home_leads_with_one_button_and_browses_by_place(site, catalog):
    """Home A (2026-12-11): one big button; where you are and the filters on one line under it, opening the same sheet;
    the envelope has no Open button of its own and points at the big one; Rather browse? has Every mission (Search, with a
    few packs, picked fresh on each visit) and the map."""
    page = site.home()
    assert page.locator("#packs").count() == 0, "the list moved to /search/"
    assert page.is_visible("#roll-btn") and page.is_visible("#near-toggle")
    assert page.locator("#near-toggle #filters-toggle").count() == 1, "the filters are on the same line, not a second button"
    assert page.inner_text("#filters-label") == "no filters"
    assert not page.is_visible("#pick-sheet"), "Where are you? and the filters wait in the sheet"
    page.wait_for_selector("#ticket-slot .env")
    assert page.locator("#ticket-slot .env-open").count() == 0, "the envelope has no Open button on the home page"
    assert "Give me a mission" in page.inner_text("#ticket-slot .env-hint")
    assert page.locator(".how-steps li").count() == 3
    vibes = page.locator(".browse-vibes a")
    assert vibes.count() >= 1 and all(h.startswith("/") and h.endswith("/") for h in vibes.evaluate_all("as => as.map(a => a.getAttribute('href'))"))
    live = str(len(catalog["missions"]))
    assert live in page.inner_text(".every-card") and page.get_attribute(".every-card", "href") == "/search/"
    assert page.get_attribute(".map-card", "href") == "/map/" and page.locator(".map-card img.map-mini").count() == 1
    tiers = [t["name"] for t in catalog["tiers"]]
    pills = page.locator("#pack-pills .pack-pill").all_inner_texts()
    places = [p for p in catalog["packs"] if p["count"] and p["id"] != "anywhere"]
    assert len(pills) == min(3, len(places)) and all(any(x.endswith(" · " + t) for t in tiers) for x in pills), pills
    page.click("#near-toggle")
    assert page.is_visible("#pick-sheet") and page.get_attribute("#near-toggle", "aria-expanded") == "true"


def t_search_starts_with_a_place(site, catalog):
    """Search (/search/), Start with a place: your home state (or how to set one), Amble Anywhere, and the Every state
    card. With nothing set it's the six biggest states; with a home state, that state and its neighbors; with a ZIP in
    Distance from, your state, its neighbors and the closest others, with miles. The ZIP never goes in the address."""
    places = sorted((p for p in catalog["packs"] if p["count"] and p["id"] != "anywhere"), key=lambda p: -p["count"])
    page = site.open("/search/")
    chips = page.locator("#st-chips .st-chip")
    assert chips.count() == min(6, len(places))
    counts = [int(c) for c in chips.evaluate_all("els => els.map(e => e.dataset.count)")]
    assert counts == sorted(counts, reverse=True) and counts[0] == places[0]["count"], "nothing set: the biggest states"
    first = page.locator("#st-chips .st-chip").first
    assert first.get_attribute("href") == f'/packs/{places[0]["id"]}/' and first.locator(".badge svg").count() == 1
    assert page.locator(".st-all-list a").count() == len(places), "All N states… lists every state with missions"
    if any(p["id"] == "anywhere" and p["count"] for p in catalog["packs"]):
        assert page.get_attribute(".any-card", "href") == "/packs/anywhere/"
    page.wait_for_selector("#home-slot .home-ask")
    assert "Sign up" in page.inner_text("#home-slot") and page.locator('#home-slot a[href="/me/#me-open"]').count() == 1, \
        "no profile: sign up or sign in to set your home state"
    oregon = next((p for p in places if p["id"] == "oregon"), None)
    if oregon:
        page.evaluate("AmbleDone.setSettings({ home_state: 'oregon' })")
        page.wait_for_selector("#home-slot .home-card")
        assert page.get_attribute("#home-slot .home-card", "href") == "/packs/oregon/"
        assert "your home state" in page.inner_text("#home-slot").lower()
        tier = next(t["name"] for t in catalog["tiers"] if oregon["count"] >= t["min"] and (t["max"] is None or oregon["count"] <= t["max"]))
        assert page.locator("#home-slot .tier-pill").inner_text() == tier
        # the three place cards are one height in a row, and the tier pill sits on its own line under the name,
        # lined up with it, with the count beside it (Max, Dec 2026: the home card was shorter, the pill adrift)
        box = lambda sel: page.locator(sel).bounding_box()
        home, name, pill = box("#home-slot .home-card"), box("#home-slot .home-name"), box("#home-slot .tier-pill")
        for other in (".any-card", "#st-card"):
            if page.locator(other).count():
                assert abs(box(other)["height"] - home["height"]) < 2, f"{other} and the home card are one height"
        assert abs(pill["x"] - name["x"]) < 2 and pill["y"] >= name["y"] + name["height"] - 1, "the pill sits under the name"
        assert page.get_attribute("#home-slot .tier-pill", "style") is None and page.evaluate(
            "getComputedStyle(document.querySelector('#home-slot .tier-pill')).boxShadow") != "none", \
            "on the sage card the pill is a light ring, not its paper-card colors (which vanished there)"
        page.wait_for_function("() => document.querySelector('#st-title').textContent === 'Near your home state'")
        names = chips.evaluate_all("els => els.map(e => e.dataset.name)")
        assert names[0] == "Oregon" and page.locator("#st-chips .st-chip.is-here").count() == 1, names
        near = {"Washington", "Idaho", "California", "Nevada"}
        has = [n for n in names[1:] if n in near]
        assert names[1:1 + len(has)] == has, f"the neighbors come right after it: {names}"
    missouri = next((p for p in places if p["id"] == "missouri"), None)
    if missouri:
        page.click('.pf-scope label:has-text("Missions")')   # Distance from is in the Missions scope
        page.fill(".pf-place", "63101")
        page.click(".pf-from button")
        page.wait_for_function("() => document.querySelector('#st-title').textContent === 'States near 63101'")
        names = chips.evaluate_all("els => els.map(e => e.dataset.name)")
        assert names[0] == "Missouri", "a ZIP's own state first, even with another home state"
        near = {"Illinois", "Iowa", "Kentucky", "Tennessee", "Arkansas", "Oklahoma", "Kansas", "Nebraska"}
        has = [n for n in names[1:] if n in near]
        assert has and names[1:1 + len(has)] == has, f"then its neighbors: {names}"
        assert page.locator("#st-chips .st-chip:nth-child(2) .st-mi").inner_text().endswith(" mi"), "with how far"
        assert "63101" not in page.url, "the ZIP stays out of the address"


def t_all_states_opens_a_popup(site, catalog):
    """"All N states…" on the Every state card opens a pop-up list instead of opening under the card, which stretched all
    three place cards (Max, Dec 2026). It's a modal dialog with a label, Find a state narrows it, Esc clears then closes,
    and focus goes back to the button. On phones it's a bottom sheet."""
    places = [p for p in catalog["packs"] if p["count"] and p["id"] != "anywhere"]
    page = site.open("/search/")
    page.wait_for_selector(".st-all-btn")
    assert page.locator("#st-card details").count() == 0, "the <details> became a button"
    tall = lambda: page.evaluate("document.querySelector('#st-card').getBoundingClientRect().height")
    before = tall()
    page.click(".st-all-btn")
    page.wait_for_selector("#st-dialog[open]")
    assert abs(tall() - before) < 1, "the card keeps its height"
    assert page.evaluate("document.querySelector('#st-dialog').matches(':modal')"), "a modal dialog: the page behind is out of reach"
    assert page.inner_text("#" + page.get_attribute("#st-dialog", "aria-labelledby")) == f"All {len(places)} states"
    assert page.evaluate("document.activeElement.id") == "st-find" and page.get_attribute("#st-find", "aria-label") == "Find a state"
    rows = page.locator("#st-dialog .st-all-list a")
    assert rows.count() == len(places)
    shown = lambda: page.locator("#st-dialog .st-all-list a:visible").count()
    assert shown() == len(places)
    oregon = next((p for p in places if p["id"] == "oregon"), places[0])
    page.fill("#st-find", oregon["id"].replace("-", " ")[:4])
    assert 1 <= shown() < len(places) and page.locator(f'#st-dialog .st-all-list a:visible[href="/packs/{oregon["id"]}/"]').count() == 1
    assert "state" in page.inner_text("#st-find-note")
    page.fill("#st-find", "zzzz")
    assert shown() == 0 and "No state" in page.inner_text("#st-find-note")
    page.keyboard.press("Escape")
    assert page.input_value("#st-find") == "" and page.is_visible("#st-dialog"), "Esc clears what's typed first"
    page.keyboard.press("Escape")
    page.wait_for_selector("#st-dialog", state="hidden")
    assert page.evaluate("document.activeElement.className") == "st-all-btn", "focus goes back to the button"
    page.click(".st-all-btn")
    page.click("#st-dialog .x-close")
    page.wait_for_selector("#st-dialog", state="hidden")
    page.set_viewport_size({"width": 390, "height": 844})
    page.click(".st-all-btn")
    page.wait_for_selector("#st-dialog[open]")
    page.wait_for_timeout(300)   # the sheet slides up
    r = page.evaluate("(() => { const b = document.querySelector('#st-dialog').getBoundingClientRect(); return [b.left, b.right, b.bottom]; })()")
    assert abs(r[0]) < 1 and abs(r[1] - 390) < 1 and abs(r[2] - 844) < 1, f"a bottom sheet on phones: {r}"
    cols = page.evaluate("getComputedStyle(document.querySelector('#st-dialog .st-all-list')).gridTemplateColumns.split(' ').length")
    assert cols == 2, "two columns on phones"


def t_old_mission_list_addresses_move_to_search(site, catalog):
    """Every mission (/missions/) and All missions (/missions/all/) became Search: they send you on, with ?q=, ?pack=
    and #search kept, and the sitemap lists only /search/."""
    page = site.browser.new_page()
    page.goto(site.base + "/missions/")
    page.wait_for_url("**/search/")
    pack = next(p for p in catalog["packs"] if p["count"] and p["id"] != "anywhere")
    page.goto(site.base + f"/missions/all/?q=waterfall&pack={pack['id']}#search")
    page.wait_for_url(lambda u: f"/search/?q=waterfall&pack={pack['id']}" in u and u.endswith("#search"))
    page.wait_for_selector(".pf-panel", state="attached")
    assert page.input_value(".pf-search") == "waterfall" and page.input_value(".pf-pack") == pack["id"]
    assert page.is_checked('.pf-scope input[value="missions"]'), "a link to one state opens in Missions, where the state menu is"
    page.close()
    sitemap = (Path(site.folder) / "sitemap.xml").read_text(encoding="utf-8")
    assert "/search/</loc>" in sitemap and "/missions/</loc>" not in sitemap and "/missions/all/" not in sitemap
    page = site.open("/missions/" + catalog["missions"][0]["id"] + "/")
    assert page.get_attribute(".crumbs a", "href") == "/search/", "breadcrumbs start at Search"


def t_search_scopes_all_and_field_notes(site, catalog):
    """The scope pill: All searches missions, Field notes and the FAQ from what's built into the page (nothing typed is
    sent), with jump chips and See all; Field notes has topics and the post cards; Missions is the full toolbar.
    The scope is in the address (?in=); the default, All (Max, Dec 2026), has none."""
    sent = []
    page = site.open("/search/")
    page.on("request", lambda r: sent.append(r.url))   # what typing sends: nothing to the Intake
    page.wait_for_selector(".pf-panel", state="attached")
    assert page.is_checked('.pf-scope input[value="all"]'), "Search opens on All"
    assert not page.is_visible(".pf-more") and "Searching missions, Field notes and the FAQ" in page.inner_text(".pf-ctx")
    page.click('.pf-scope label:has-text("Missions")')
    page.wait_for_url("**/search/?in=missions")
    assert page.is_visible(".pf-bar2 .pf-modes") and page.is_visible(".pf-more")
    page.click('.pf-scope label:has-text("All")')
    page.wait_for_url(lambda u: u.endswith("/search/"))
    tray = page.evaluate("document.querySelector('.pf-tray').getBoundingClientRect().top")
    page.fill(".pf-search", "kids")
    page.wait_for_selector("#sr-missions")
    assert page.evaluate("document.querySelector('.pf-tray').getBoundingClientRect().top") == tray, "nothing above the tray moves"
    assert page.is_hidden(".search-places") and page.is_hidden(".search-list"), "places and the list fold away once you type"
    assert 1 <= page.locator(".search-results .sr-group .cards a.card").count() <= 4
    assert page.locator('.pf-ctx a.ctx-jump[href="#sr-missions"]').count() == 1
    faq = page.locator(".sr-answer a")
    assert faq.count() >= 1 and faq.first.get_attribute("href").startswith("/faq/#"), "the FAQ's kids answer"
    page.fill(".pf-search", "zzqxv nothing like this")
    page.wait_for_selector(".sr-none")
    page.fill(".pf-search", "kids")
    page.wait_for_selector("#sr-missions")
    page.locator(".sr-go", has_text="See all").click()
    page.wait_for_url("**/search/?in=missions")
    assert page.is_checked('.pf-scope input[value="missions"]') and page.is_visible(".search-list")
    assert "missions match" in page.inner_text(".pf-count")
    posts = json.loads(page.inner_text("#search-index"))["posts"]
    page.fill(".pf-search", "")
    page.click('.pf-scope label:has-text("Field notes")')
    page.wait_for_url("**/search/?in=fieldnotes")
    assert page.locator(".sr-posts a.fn-card").count() == len(posts) or (not posts and page.is_visible(".sr-none"))
    if posts:
        page.fill(".pf-search", posts[0]["title"])
        page.wait_for_function("() => document.querySelectorAll('.sr-posts a.fn-card').length >= 1")
        assert page.locator(".sr-posts a.fn-card").first.get_attribute("href") == f"/fieldnotes/{posts[0]['slug']}/"
        page.fill(".pf-search", "")
        topic = posts[0]["topics"][0]
        page.locator(".ctx-topics label", has_text=topic).first.click()
        n = sum(1 for p in posts if topic in p["topics"])
        page.wait_for_function("n => document.querySelectorAll('.sr-posts a.fn-card').length === n", arg=n)
    assert not [u for u in sent if INTAKE in u and ("kids" in u or "q=" in u)], "nothing typed was sent to the Intake"
    page = site.open("/search/?in=missions")
    assert page.is_checked('.pf-scope input[value="missions"]'), "a link can pick the scope"


def t_picker_comes_before_the_story(site, catalog):
    page = site.home()
    roll = page.locator(".roll h1").bounding_box()["y"]
    assert roll < page.locator("#browse").bounding_box()["y"]
    assert roll < DESKTOP["height"] / 2


def t_refreshing_your_mission_keeps_it_yours(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    page.reload()
    page.wait_for_selector("#reveal-title")
    assert page.inner_text("#reveal-kicker") == "Your mission"
    assert page.locator("#reveal-slot .env").count() == 0


def t_skip_link_keeps_the_mission_open(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    before = page.url
    page.evaluate("document.querySelector('.skip').click()")
    assert page.url == before and page.is_visible("#reveal-title")


def t_bad_links_get_a_letter(site, catalog):
    for path in ("/#mission=amblebee/not-a-mission", "/#mission=%E0%A4%A", "/#gift=1garbage"):
        page = site.open(path)
        page.wait_for_selector("text=This letter got lost in the mail.")


def t_filters_narrow_the_pick_and_clear(site, catalog):
    page = site.home()
    sheet(page)
    page.select_option("#pack-select", "all")
    total = len(catalog["missions"])
    assert str(total) in page.inner_text("#sheet-open")
    page.click('#pick-sheet [data-filter="cost"] label:has(input[value="free"])')
    free = sum(1 for m in catalog["missions"] if m["cost"] == "free")
    assert page.inner_text("#sheet-open") == f"Open a mission · {free}", "the button says how many it picks from"
    assert page.inner_text("#filters-count") == "1"
    page.click("#filters-reset")
    assert str(total) in page.inner_text("#sheet-open")
    done(page)
    assert page.is_hidden("#filters-count")


def t_search_matches_words_and_typos(site, catalog):
    page = all_missions(site)
    assert page.evaluate("document.activeElement.id") != "pf-q", "only the Search link puts you in the box"

    def search(text):
        page.fill(".pf-search", text)
        page.wait_for_function("t => document.querySelector('.pf-count').textContent.includes(t)", arg=text)
        return shown_cards(page)

    assert not any("Farmers Market" in n for n in search("sea"))
    assert search("watterfall"), "a small typo still finds waterfalls"
    assert search("picnics") == search("picnic")
    page.keyboard.press("Escape")
    assert len(shown_cards(page)) == len(catalog["missions"])


def t_search_short_words_and_best_matches_first(site, catalog):
    """Typing a word letter by letter: a lone letter isn't a word missions are found by (it was: "p" found only the two
    with "J.P." and "p.m."), it matches the starts of mission names. All's four cards are the best matches from every
    state, not the first cards of the list (Amble Anywhere, then A to Z)."""
    page = site.open("/search/")
    page.wait_for_selector(".pf-panel", state="attached")

    def all_cards(text):
        page.fill(".pf-search", text)
        page.wait_for_function("t => (document.querySelector('#sr-missions') || {}).textContent?.includes(t)", arg=text)
        return page.eval_on_selector_all(".search-results .sr-group .cards a.card h2", "hs => hs.map(h => h.textContent)")

    starts_p = [m["name"] for m in catalog["missions"] if re.search(r"(^|[^a-z0-9])p", m["name"].lower())]
    shown = all_cards("p")
    assert len(shown) == min(4, len(starts_p)) and all(n in starts_p for n in shown), shown
    assert f"{len(starts_p)} match" in page.inner_text("#sr-missions")
    museums = [m["name"] for m in catalog["missions"] if "museum" in m["name"].lower()]
    if len(museums) >= 4:
        assert all("Museum" in n for n in all_cards("museum")), "name matches lead, wherever they are"


def t_every_mission_and_vibe_pages_search_and_pick_a_pack(site, catalog):
    """Search and the vibe pages get search, filters and a pack menu."""
    kids = [m for m in catalog["missions"] if "kids" in (m.get("who") or [])]
    page = site.open("/kid-friendly-adventures/")
    page.wait_for_selector(".pf-pack")
    some = next(p for p in catalog["packs"] if any(m["pack"] == p["id"] for m in kids) and p["id"] != "anywhere")
    page.select_option(".pf-pack", some["id"])
    assert page.locator("a.card:not([hidden])").count() == sum(1 for m in kids if m["pack"] == some["id"])
    assert page.locator("section.pack:not([hidden])").count() == 1, "other packs' sections hide"
    page = all_missions(site, f"/search/?pack={some['id']}")
    assert page.input_value(".pf-pack") == some["id"], "a link can pick the pack"


def t_all_missions_search_works_with_distance_and_filters(site, catalog):
    page = all_missions(site)
    assert len(shown_cards(page)) == len(catalog["missions"]), "every live mission, in one list"
    page.fill(".pf-place", "97201")
    page.click(".pf-from button")
    page.wait_for_selector(".pf-dist")
    page.fill(".pf-search", "multnomah")
    page.wait_for_function("() => document.querySelector('.pf-count').textContent.includes('multnomah')")
    assert "Multnomah Falls" in shown_cards(page)
    card = page.locator(".pack-cards a.card:not([hidden])").first
    assert "Oregon" in card.inner_text() or "Amble" in card.inner_text(), "cards say which pack they're from"
    assert card.locator(".pf-dist").count(), "and how far away"
    page.click(".pf-more")
    page.click('.pf-panel [data-pf="cost"] label:has(input[value="$$$"])')
    page.fill(".pf-search", "symphony")
    page.wait_for_timeout(300)
    names = shown_cards(page)
    by_name = {m["name"]: m for m in catalog["missions"]}
    assert all(by_name[n]["cost"] == "$$$" for n in names)


def t_filters_panel_tabs_families_and_find(site, catalog):
    """The Filters panel (2026-12-18, option D): two tabs with picked counts and real tab keys, the themes in their
    families with a Find a kind search, check marks on picks, 44px chips, and a footer that says what you'll get."""
    page = all_missions(site)
    page.click(".pf-more")
    basics, kinds = page.locator("#pf-tab-basics"), page.locator("#pf-tab-kinds")
    assert basics.get_attribute("aria-selected") == "true" and page.is_visible("#pf-basics") and page.is_hidden("#pf-kinds")
    assert basics.get_attribute("aria-controls") == "pf-basics" and page.get_attribute("#pf-kinds", "role") == "tabpanel"
    assert page.is_hidden(".pf-find"), "Find a kind is only on the Kinds tab"
    page.click('.pf-panel [data-pf="cost"] label:has(input[value="free"])')
    free = sum(1 for m in catalog["missions"] if m["cost"] == "free")
    assert basics.inner_text().split()[-1] == "1", "the tab counts its picks"
    assert page.inner_text(".pf-panel .pf-show") == f"Show {free} missions"
    tick = page.evaluate("""() => getComputedStyle(document.querySelector('[data-pf="cost"] input:checked + span'), '::before').content""")
    assert tick not in ("none", "normal"), "a picked chip has a check mark, not just a color"
    # measured in the page: Playwright's bounding_box() can come back from Firefox a hair short (43.99997 for 44px)
    tall = page.locator('[data-pf="cost"] label span').first.evaluate("e => e.getBoundingClientRect().height")
    assert tall >= 44, f"chips are 44px tall, not {tall}"
    basics.focus()
    tab_pill = "document.querySelector('.pf-tabs .seg-thumb').getBoundingClientRect().left"
    at = page.evaluate(tab_pill)
    page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.id") == "pf-tab-kinds" and kinds.get_attribute("aria-selected") == "true"
    page.wait_for_timeout(400)
    assert page.evaluate(tab_pill) > at, "the tab pill slides like the moods"
    assert basics.get_attribute("tabindex") == "-1" and page.is_visible("#pf-kinds") and page.is_hidden("#pf-basics")
    page.keyboard.press("End")
    assert kinds.get_attribute("aria-selected") == "true"
    page.keyboard.press("Home")
    assert basics.get_attribute("aria-selected") == "true"
    kinds.click()
    fams = page.eval_on_selector_all('[data-pf="themes"] .tf-h', "e => e.map(x => x.firstChild.textContent)")
    assert fams[:2] == ["Trails & views", "Water"], fams
    group = page.locator('[data-pf="themes"] .tf[role=group]').nth(1)
    assert group.get_attribute("aria-labelledby") and "Waterfalls" in group.inner_text()
    page.click('[data-pf="themes"] label:has(input[value="waterfalls"])')
    assert group.locator(".tf-n").inner_text() == "1" and kinds.inner_text().split()[-1] == "1"
    page.fill(".pf-find-in", "wat")
    shown = page.eval_on_selector_all('[data-pf="themes"] label:visible', "e => e.map(x => x.querySelector('input').value)")
    assert "waterfalls" in shown and "hiking" not in shown, shown
    page.fill(".pf-find-in", "zzzz")
    assert page.inner_text(".pf-nokind") == "No kind of mission by that name."
    page.click(".pf-panel .filters-bar .linkish")
    assert page.input_value(".pf-find-in") == "" and page.locator('.pf-panel input:checked').count() == 0, "Clear all clears the search too"
    assert page.is_visible('[data-pf="themes"] label:has(input[value="hiking"])')
    page.click(".pf-x")
    assert page.is_hidden("#pf-panel") and page.get_attribute(".pf-more", "aria-expanded") == "false"


def t_home_sheet_filters_in_two_tabs(site, catalog):
    """The homepage sheet's filters (2026-12-18) use the Filters panel's two tabs, so the sheet is short: The basics
    (every basic filter and its help) and Kinds of mission (the theme families, Find a kind). The tabs count their picks,
    the picked tab's pill slides, and the location stays out of the address."""
    page = site.home(viewport=PHONE)
    sheet(page)
    basics, kinds = page.locator("#ft-basics"), page.locator("#ft-kinds")
    assert basics.get_attribute("aria-selected") == "true" and page.is_visible("#fp-basics") and page.is_hidden("#fp-kinds")
    for f in ("who", "duration", "cost", "setting", "effort", "time"):
        assert page.is_visible(f'#fp-basics [data-filter="{f}"]'), f
    assert page.is_visible("#who-hint") and page.is_visible("#right-now-hint") and page.is_visible("#f-gonow + span")
    assert page.locator("#more-filters").count() == 0, "no More filters fold any more"
    short = page.evaluate("document.querySelector('.sheet-body').scrollHeight")
    assert short < 1500, f"The basics keeps the phone scroll short ({short}px)"
    page.click('#pick-sheet [data-filter="cost"] label:has(input[value="free"])')
    assert basics.inner_text().split()[-1] == "1", "the tab counts its picks"
    thumb = "document.querySelector('.sheet-tabs .seg-thumb').getBoundingClientRect().left"
    at = page.evaluate(thumb)
    basics.focus()
    page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.id") == "ft-kinds" and kinds.get_attribute("aria-selected") == "true"
    assert page.is_visible("#fp-kinds") and page.is_hidden("#fp-basics")
    page.wait_for_timeout(400)
    assert page.evaluate(thumb) > at, "the pill slid to Kinds of mission"
    fams = page.eval_on_selector_all("#themes-field .tf-h", "e => e.map(x => x.firstChild.textContent)")
    assert fams[0] == "Trails & views" and "Mood" in fams, fams
    page.click('#themes-field label:has(input[value="hiking"])')
    assert kinds.inner_text().split()[-1] == "1" and page.locator("#themes-field .tf").first.locator(".tf-n").inner_text() == "1"
    page.wait_for_function("location.search.includes('themes=hiking') && location.search.includes('cost=free')")
    page.fill("#find-kind", "wat")
    shown = page.eval_on_selector_all("#themes-field label:visible", "e => e.map(x => x.querySelector('input').value)")
    assert "waterfalls" in shown and "picnics" not in shown, shown
    page.keyboard.press("Escape")
    assert page.input_value("#find-kind") == "" and page.is_visible("#pick-sheet"), "Escape empties Find a kind, the sheet stays"
    page.fill("#find-kind", "zzzz")
    assert page.inner_text("#no-kind") == "No kind of mission by that name."
    page.click("#filters-reset")
    assert page.input_value("#find-kind") == "" and page.locator("#filters input:checked").count() == 0
    set_place(page, "97201")
    page.wait_for_selector(".zip-set")
    assert "97201" not in page.url and "Portland" not in page.url, "where you are never goes in the address"


def t_toggles_slide(site, catalog):
    """The segmented toggles share one sliding pill (AmbleUtil.slidePill): the homepage moods move it to the pick,
    a link's ?mode= puts the pill there, and it glides unless reduced motion is on."""
    page = site.home("/?mode=adventure")
    pill = page.locator(".mood-track .seg-thumb")
    span = page.locator('.mood-track input[value="adventure"] + span')
    page.wait_for_function("document.querySelector('.mood-track').classList.contains('seg-live')")
    near = lambda a, b: abs(a["x"] - b["x"]) < 2 and abs(a["width"] - b["width"]) < 2
    assert near(pill.bounding_box(), span.bounding_box()), "the link's mood has the pill"
    page.click('.mood-track label:has(input[value="date"])')
    page.wait_for_timeout(400)
    assert near(pill.bounding_box(), page.locator('.mood-track input[value="date"] + span').bounding_box())
    glide = "getComputedStyle(document.querySelector('.mood-track .seg-thumb')).transitionDuration"
    assert set(page.evaluate(glide).split(", ")) == {"0s"}, "the tests run with reduced motion: no slide"
    page.emulate_media(reduced_motion="no-preference")
    assert "0.22s" in page.evaluate(glide), "otherwise it glides"
    # Search's scope pill and the toolbar moods: the thumb glides its position, not just its color. A rule for the
    # segments' spans once caught the thumb (a span too) and gave it only a color transition, so the pill jumped.
    page = all_missions(site)
    page.emulate_media(reduced_motion="no-preference")
    for group in (".pf-scope", ".pf-bar2 .pf-modes"):
        page.wait_for_function("g => document.querySelector(g).classList.contains('seg-glide')", arg=group)
        how = page.evaluate("g => { const t = getComputedStyle(document.querySelector(g + ' > .seg-thumb'));"
                            " return { props: t.transitionProperty, bg: t.backgroundColor }; }", group)
        assert "transform" in how["props"] and "width" in how["props"], f"{group} glides: {how}"
        assert how["bg"] not in ("rgba(0, 0, 0, 0)", "transparent"), f"{group}'s pill can be seen: {how}"
    page.click('.pf-bar2 .pf-modes label:has(input[value="date"])')
    page.wait_for_timeout(500)
    assert near(page.locator(".pf-bar2 .pf-modes .seg-thumb").bounding_box(),
                page.locator('.pf-bar2 .pf-modes input[value="date"] + span').bounding_box()), "the moods' pill follows the pick"
