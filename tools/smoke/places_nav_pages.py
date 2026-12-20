"""Browser tests: the time-of-day filter, city search and location, filters kept in the address, the header and phone
menus, old list links, the footer, idea pages, the FAQ and that every built page loads (site/nav.js, js/main.js,
js/faq.js, tools/build_pages.py).

Run just these: SMOKE_FILE=places_nav_pages python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import json
import re
import sys

from smoke.harness import PHONE, ROOT
from smoke.helpers import more_filters, sheet


def t_time_of_day_filter_keeps_any_time_missions(site, catalog):
    page = site.home()
    more_filters(page)
    page.select_option("#pack-select", "all")
    page.click('#pick-sheet [data-filter="time"] label:has(input[value="night"])')
    picks = page.evaluate("pool().map((m) => m.time_of_day)")
    assert picks and set(picks) <= {"night", "any"}


def t_city_search_and_location(site, catalog):
    page = site.home()
    sheet(page)
    page.fill("#zip-input", "Portland, OR")
    page.click("#zip-form button")
    page.wait_for_selector("text=Near Portland, OR")
    page.click(".zip-clear")
    page.fill("#zip-input", "Portland")
    page.click("#zip-form button")
    page.wait_for_selector("#zip-status >> text=Portland, ME")
    page.click("#zip-status >> text=Portland, ME")
    page.wait_for_selector("text=Near Portland, ME")
    page.click(".zip-clear")
    page.fill("#zip-input", "Notarealplacehere")
    page.click("#zip-form button")
    page.wait_for_selector("text=Couldn't find Notarealplacehere")
    page.context.grant_permissions(["geolocation"])
    page.context.set_geolocation({"latitude": 45.52, "longitude": -122.68})
    page.click("#use-location")
    page.wait_for_selector("text=Near 972")
    assert "lat" not in page.url and "45." not in page.url
    assert page.locator('text="Remember on this device"').count() == 0
    page.fill("#zip-input", "97201")             # a ZIP typed by hand can be saved again
    page.click("#zip-form button")
    page.wait_for_selector('text="Remember on this device"')


def t_shared_city_names_list_the_likely_one_first(site, catalog):
    page = site.home()
    sheet(page)
    page.fill("#zip-input", "Albany")
    page.click("#zip-form button")
    page.wait_for_selector("#zip-status >> text=Albany, NY")
    assert page.locator("#zip-status button").first.inner_text() == "Albany, NY"
    page.fill("#zip-input", "Pasadena")
    page.click("#zip-form button")
    page.wait_for_selector("#zip-status >> text=Pasadena, CA")
    assert page.locator("text=Not listed?").count() == 0
    page.fill("#zip-input", "Springfield")
    page.click("#zip-form button")
    page.wait_for_selector("text=Not listed? Add the state")
    assert page.locator("#zip-status button").count() == 6


def t_location_shows_the_closest_zip(site, catalog):
    def locate(lat, lon, page=None):
        page = page or site.home()
        sheet(page)
        page.context.grant_permissions(["geolocation"])
        page.context.set_geolocation({"latitude": lat, "longitude": lon})
        page.click("#use-location")
        return page

    page = locate(45.52, -122.68)
    page.wait_for_selector("text=Near 972")      # set by itself, no pressing Set
    zip_code = page.input_value("#zip-input")
    assert re.fullmatch(r"972\d\d", zip_code), zip_code
    assert page.input_value("#within-select") == "30", "the distance should already be picked"
    assert page.evaluate("S.here.lat") == 45.52, "distances should keep using the exact location"
    assert zip_code not in page.url
    assert page.evaluate("Object.values(localStorage).join()").find(zip_code) < 0, "a location must never be saved"

    page.fill("#zip-input", "10001")             # came back to "any distance", then asked again
    page.click("#zip-form button")
    page.wait_for_selector("text=Near 10001")
    page.select_option("#within-select", "")
    locate(45.52, -122.68, page)
    page.wait_for_selector("text=Near 972")
    assert page.input_value("#within-select") == "30"

    page = locate(51.5, -0.12)   # London: no ZIP anywhere close
    page.wait_for_selector("text=Near your location")
    page.wait_for_function("() => S.zips")
    assert page.input_value("#zip-input") == ""
    assert page.input_value("#within-select") == "30"


def t_filters_survive_in_the_address(site, catalog):
    page = site.home()
    sheet(page)
    page.select_option("#pack-select", "all")
    page.click('#pick-sheet [data-filter="cost"] label:has(input[value="free"])')
    page.wait_for_function("() => location.search.includes('cost=free')")
    url = page.url
    page.fill("#zip-input", "97201")
    page.click("#zip-form button")
    page.wait_for_selector(".zip-set")
    assert "97201" not in page.url, "a location must never go in the address"
    other = site.home(url.replace(site.base, ""))
    assert other.is_checked('[data-filter="cost"] input[value="free"]')
    assert other.input_value("#pack-select") == "all"
    assert other.inner_text("#filters-count") == "1", "and the Filters button says one is on"


def t_phone_menu_reaches_everything_from_any_page(site, catalog):
    mission = catalog["missions"][0]
    for path in ("/", "/roadmap.html", f"/missions/{mission['id']}/", "/contact/"):
        page = site.open(path, PHONE)
        page.click(".top .menu summary")
        for text in ("Search", "About", "Bee trail", "Contribute", "Safety", "Privacy", "Contact"):
            assert page.locator(".menu-panel a", has_text=text).first.is_visible(), f"{text} missing on {path}"
        page.keyboard.press("Escape")
        assert not page.is_visible(".menu-panel")
        assert page.is_visible('.top nav > a.nav-profile[href="/me/"]'), f"Profile is one tap away on a phone ({path})"
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    page = site.home(viewport=PHONE)
    page.click(".top .menu summary")
    page.locator(".menu-panel a", has_text="Safety").click()
    page.wait_for_url("**/safety/")


def t_computer_menu_and_search_link(site, catalog):
    page = site.home()
    assert page.is_visible('.top nav > a:has-text("Bee trail")')
    page.click(".top .menu summary")
    assert page.is_visible('.menu-panel a:has-text("Privacy")')
    assert not page.is_visible('.menu-panel a:has-text("Bee trail")')
    page.mouse.click(5, 400)
    assert not page.is_visible(".menu-panel")
    page.click('.top nav > a[href="/search/#search"]')
    page.wait_for_function("() => document.activeElement && document.activeElement.id === 'pf-q'")
    page.wait_for_load_state("load")
    assert page.evaluate("scrollY") == 0 and page.is_visible(".top .brand"), \
        "Search opens at the top with the header showing, not scrolled down to the box"
    assert page.locator(".top .brand img[src*='logo.webp']").evaluate("i => i.complete && i.naturalWidth > 0"), "the logo loads"
    assert page.locator('.menu-panel a[href="/me/"]').count() == 0, "Your missions moved out of More"
    profile = page.locator('.top nav > a.nav-profile')
    assert profile.is_visible() and profile.evaluate("a => a.previousElementSibling.textContent") == "Contribute", \
        "Profile sits right of Contribute"
    page.goto(site.base + "/")
    page.click('.top nav > a:has-text("Contribute")')
    page.wait_for_url("**/contribute/")
    page.get_by_role("link", name="Profile").click()     # straight to Your profile, no menu
    page.wait_for_url("**/me/")
    assert page.locator(".profile-menu").count() == 0
    assert page.locator('.nav-profile[aria-current="page"]').count() == 1
    page.goto(site.base + "/me/settings/")
    assert page.locator('.nav-profile[aria-current="page"]').count() == 1
    assert page.locator(".top .brand img[src='/logo.webp']").evaluate("i => i.complete && i.naturalWidth > 0"), "and on other pages"


def t_old_list_links_find_their_new_home(site, catalog):
    """The list and search used to be on the home page: links to them still land somewhere useful."""
    # plain pages, like the old /suggest/ link's test: leaving the home page while it loads cuts off its font
    # downloads, which Firefox reports as errors, so the redirects are checked without collecting page errors
    page = site.browser.new_page()
    page.goto(site.base + "/#search")
    page.wait_for_url("**/search/#search")
    page.wait_for_function("() => document.activeElement && document.activeElement.id === 'pf-q'")
    page.wait_for_load_state("load")
    assert page.evaluate("scrollY") == 0, "the old link opens at the top too"
    page.goto(site.base + "/?q=waterfall")
    page.wait_for_url("**/search/?q=waterfall#search")
    page.wait_for_function("() => document.querySelector('.pf-count').textContent.includes('waterfall')")
    pack = next(p for p in catalog["packs"] if p["count"] and p["id"] != "anywhere")
    page.goto(site.base + f"/?list={pack['id']}")
    page.wait_for_url(f"**/packs/{pack['id']}/")
    page.close()
    page = site.home("/?cost=free")              # filters in the address still work, and Search is a page
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    page.click('.top nav > a[href="/search/#search"]')
    page.wait_for_url("**/search/#search")


def t_footer_is_dark_on_short_pages_too(site, catalog):
    page = site.open("/contact/", {"width": 1280, "height": 1600})
    box = page.locator(".foot").bounding_box()
    assert box["y"] + box["height"] >= 1599, "the footer should reach the bottom of a short page"
    dark = page.evaluate("matchMedia('(prefers-color-scheme: dark)').matches")   # the contrast audit runs every test in dark mode too
    assert page.evaluate("getComputedStyle(document.querySelector('.foot')).backgroundColor") == ("rgb(59, 43, 32)" if dark else "rgb(74, 51, 35)")
    for path in ("/contact/", "/", "/roadmap.html"):      # Follow along: the AmbleBeeHQ accounts, in a new tab
        page = site.open(path)
        page.locator(".foot .foot-bee").scroll_into_view_if_needed()   # the bee loads lazily, once it's near the screen
        page.wait_for_function("() => document.querySelector('.foot-bee img').naturalWidth > 0")
        assert page.locator(".foot-bee").get_attribute("aria-label") == "AmbleBee, home"
        assert f"{len(catalog['missions'])} live missions" in page.inner_text(".foot-bottom"), f"{path}: the live count"
        assert page.locator(".foot a[href='/contribute/#suggest']").count() == 1 and page.locator(".foot a[href='/safety/']").count() == 1
        social = page.locator(".foot .foot-social a")
        names = [social.nth(i).get_attribute("aria-label") for i in range(social.count())]   # icons only: each name is in its label
        assert names == [f"AmbleBee on {n} (opens in a new tab)" for n in ("Pinterest", "Bluesky", "X", "Facebook", "GitHub")], f"{path}: the footer's Follow along links"
        assert social.locator("svg[aria-hidden='true']").count() == 5, f"{path}: each link shows its platform's mark, hidden from screen readers"
        assert social.nth(3).get_attribute("href") == "https://www.facebook.com/AmbleBeeHQ/"
        for i in range(5):
            link = social.nth(i)
            assert link.get_attribute("target") == "_blank" and "AmbleBee on" in (link.get_attribute("aria-label") or "")
    tips = page.locator(".foot-hexes .foot-tip")   # each name shows in a tooltip on hover and keyboard focus, hidden from screen readers
    assert [tips.nth(i).text_content() for i in range(5)] == ["Pinterest", "Bluesky", "X", "Facebook", "GitHub"], "the names under the icons"
    assert tips.locator("xpath=self::*[@aria-hidden='true']").count() == 5, "the link's aria-label already says the name"
    assert not tips.nth(1).is_visible(), "the names stay hidden until asked for"
    social.nth(1).hover()
    page.wait_for_function("() => getComputedStyle(document.querySelectorAll('.foot-tip')[1]).opacity === '1'")
    page.mouse.move(0, 0)
    page.locator(".foot a[href='/safety/']").focus()
    page.keyboard.press("Shift+Tab")                   # back onto GitHub, from the keyboard
    page.wait_for_function("() => document.activeElement.matches('.foot-hexes a:last-child') && getComputedStyle(document.activeElement.querySelector('.foot-tip')).opacity === '1'")
    tip, foot = page.locator(".foot-hexes a:last-child .foot-tip").bounding_box(), page.locator(".foot").bounding_box()
    assert tip["x"] + tip["width"] <= foot["x"] + foot["width"], "the last name doesn't run past the footer"


def t_idea_pages_gather_missions_and_link_both_ways(site, catalog):
    kids = [m for m in catalog["missions"] if "kids" in (m.get("who") or [])]
    page = site.home()
    assert page.title().startswith("AmbleBee: Date Ideas"), "the home page has a searchable title"
    page.locator(".browse-vibes a[href='/kid-friendly-adventures/']").click()   # Browse by vibe, from home
    page.wait_for_selector("h1")
    assert page.inner_text("h1") == "Kid-Friendly Adventures"
    assert page.locator(".card").count() == len(kids)
    assert f"{len(kids)} ideas" in page.inner_text("main")
    assert page.locator(".ideas-more a[href='/kid-friendly-adventures/']").count() == 0, "no link to itself"
    page = site.open(f"/missions/{kids[0]['id']}/")                                 # and back from the mission
    assert page.locator(".also-in a[href='/kid-friendly-adventures/']").count() == 1
    page = site.open("/search/")
    assert page.locator(".ideas a").count() >= 4
    page = site.home()
    page.click("#roll-btn")                                                        # leaving a mission restores the title
    page.wait_for_selector("#reveal-title")
    page.go_back()
    page.wait_for_function("document.title.startsWith('AmbleBee: Date Ideas')")


def t_faq_questions_open_and_search_filters_them(site, catalog):
    page = site.open("/faq/")
    page.wait_for_selector(".faq-search", state="visible")
    total = page.locator(".faq-item").count()
    assert total >= 10 and page.locator(".faq-item[open]").count() == 0, "every question starts closed"
    page.click("#cost summary")
    assert page.locator("#cost[open]").count() == 1 and page.is_visible("#cost .faq-a"), "clicking a question opens its answer"
    page.hover("#cost summary")   # a tapped question stays hovered on phones; its background once covered the ring's top edge
    ring = page.eval_on_selector("#cost", "e => { const c = getComputedStyle(e); return [c.borderTopWidth, c.borderTopColor, c.borderBottomColor] }")
    assert ring[0] != "0px" and ring[1] == ring[2] and ring[1] not in ("rgba(0, 0, 0, 0)", "transparent"), f"an open question has a ring all the way round: {ring}"
    page.fill("#faq-q", "credit")
    assert page.locator(".faq-item:not([hidden])").count() == 1 and page.locator("#credit[open]").count() == 1
    assert "1 answer matches" in page.inner_text(".faq-count")
    assert not page.is_visible("#using"), "a section with no matches is hidden"
    page.fill("#faq-q", "price")   # a word that's not in the text, only in its extra search words
    assert page.locator("#cost:not([hidden])").count() == 1
    page.fill("#faq-q", "Don’t hear")   # a curly apostrophe still matches "don't"
    assert page.locator("#reply:not([hidden])").count() == 1
    page.fill("#faq-q", "del")          # half a word is enough
    assert page.locator("#delete:not([hidden])").count() == 1
    page.fill("#faq-q", "zzzz")
    assert page.locator(".faq-item:not([hidden])").count() == 0 and page.is_visible(".faq-none") and "zzzz" in page.inner_text(".faq-none")
    page.press("#faq-q", "Escape")
    assert page.locator(".faq-item:not([hidden])").count() == total and not page.is_visible(".faq-none")
    assert page.locator("#cost[open]").count() == 1 and page.locator("#credit[open]").count() == 0, "clearing puts back what was open"
    page = site.open("/faq/#statuses")
    page.wait_for_selector("#statuses[open]")
    assert "Working on it" in page.inner_text("#statuses .faq-a"), "a link to one answer opens it"
    page = site.open("/faq/?q=delete")
    page.wait_for_selector("#delete[open]")
    assert page.input_value("#faq-q") == "delete"


def t_built_pages_load(site, catalog):
    mission = catalog["missions"][-1]
    for path in ("/roadmap.html", "/search/", f"/packs/{mission['pack']}/", f"/missions/{mission['id']}/",
                 "/about/", "/safety/", "/privacy/", "/faq/", "/contact/", "/rainy-day-date-ideas/", "/at-home-date-ideas/",
                 "/free-date-ideas/", "/kid-friendly-adventures/"):
        page = site.open(path)
        page.wait_for_selector("h1")
    page = site.open("/faq/")
    data = json.loads(page.inner_text('script[type="application/ld+json"]'))
    assert data["@type"] == "FAQPage" and len(data["mainEntity"]) >= 10, "the FAQ is marked up for search"
    assert page.locator('nav .menu-panel a[href="/faq/"]').count() == 1, "the FAQ is in the More menu"
    assert site.open("/contact/").locator('a[href="/faq/"]').count() >= 1, "the contact page points to the FAQ"
    page = site.open(f"/missions/{mission['id']}/")
    assert mission["name"] in page.inner_text("h1")
    assert all("about" not in m for m in catalog["missions"]), "a mission's about is for its web page, never catalog.json"
    sys.path.insert(0, str(ROOT / "tools"))
    from missions_lib import load_catalog
    live_ids = {m["id"] for m in catalog["missions"]}
    with_about = next((m for m in load_catalog(ROOT / "missions")[2] if m.get("about") and m["id"] in live_ids), None)
    if with_about:   # ...but it does show on the mission's own page
        about = site.open(f"/missions/{with_about['id']}/").locator(".mission-about")
        assert about.count() == 1 and about.locator("p").count() >= 1, "the about text should show on the mission page"
        assert about.locator(".about-icon svg").count() == 1, "the about card has its open-book badge"
    linked = next(((m, t) for m in load_catalog(ROOT / "missions")[2] if m["id"] in live_ids
                   for t in re.findall(r"\[\[([a-z0-9-]+)\]\]", str(m.get("about") or "")) if t in live_ids), None)
    if linked:   # [[mission-id]] in an about becomes a link to that mission, showing its name
        m, target = linked
        link = site.open(f"/missions/{m['id']}/").locator(f'.mission-about a[href="/missions/{target}/"]')
        name = next(x["name"] for x in catalog["missions"] if x["id"] == target)
        assert link.count() >= 1 and link.first.inner_text() == name
    page = site.open(f"/missions/{mission['id']}/")
    welcome = page.locator(".welcome")   # first-time visitors from Google learn what AmbleBee is
    assert "New to AmbleBee?" in welcome.inner_text() and welcome.locator('a[href="/"]').count() == 1
    assert welcome.locator(".ideas a").count() >= 1
    page.evaluate("localStorage.setItem('amble.used', '1')")      # opened a mission before: no intro
    page.reload()
    assert page.locator(".welcome").count() == 0, "returning visitors shouldn't see the New to AmbleBee box"
    page = site.open(f"/missions/{mission['id']}/")
    for _ in range(3):                                            # a few pages in, without opening a mission
        page.reload()
    assert page.locator(".welcome").count() == 0, "the intro should go after a few pages"
    raw = page.evaluate("fetch(location.href).then((r) => r.text())")
    assert "New to AmbleBee?" in raw, "search engines still get the box in the page itself"
    checked = next((m for m in catalog["missions"] if m.get("checked")), None)
    if checked:   # the "Checked November 2026" line, on the mission's page and in the popup
        page = site.open(f"/missions/{checked['id']}/")
        assert re.match(r"Checked [A-Z][a-z]+ 20\d\d$", page.inner_text(".ticket .checked").strip())
        page = site.home()
        page.goto(site.base + "/#mission=" + checked["full_id"].replace("/", "%2F") + "&from=page")
        page.wait_for_selector("#reveal-title")
        assert page.inner_text(".ticket .checked").strip() == site.open(f"/missions/{checked['id']}/").inner_text(".ticket .checked").strip()
    page = site.open(f"/missions/{mission['id']}/")
    for path in (f"/missions/{mission['id']}/", f"/packs/{mission['pack']}/", "/free-date-ideas/", "/about/", "/roadmap.html"):   # each has its share card
        card = site.open(path).get_attribute('meta[property="og:image"]', "content")
        assert "/cards/" in card and "?v=" in card, f"{path} has no share card of its own"
        r = page.request.get(site.base + card.split("amblebee.com", 1)[1])
        assert r.ok and r.headers["content-type"] == "image/png", f"{path}: its share card is missing"
    assert page.locator(".report a").count() == 1
    assert page.locator("a[href^='mailto:']").count() == 0
    page = site.open("/contact/")
    assert page.locator("a[href='mailto:staff@amblebee.com']").count() >= 1, "email stays as the fallback"
