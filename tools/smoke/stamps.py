"""Browser tests: the stamp rules, new stamps after Mark done, the stamp book and stamp settings (site/js/stamps.js,
site/js/book.js).

Run just these: SMOKE_FILE=stamps python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
from smoke.helpers import give_profile, mark, use_local


# ---- Stamps and the stamp book (site/js/stamps.js, site/js/book.js) ----
STAMP_HELPERS = """
  window.mk = (mission, y, m, d, extra) => Object.assign({
    rid: (mission.replace(/[^a-z0-9]/g, '') + y + m + d + Math.random().toString(36).slice(2, 6)).slice(-16),
    mission: 'max/' + mission, slug: mission, name: mission,
    done_at: new Date(y, m - 1, d, 12).toISOString(),
    snapshot: { pack: 'anywhere', mode: 'adventure', setting: 'outdoor', time_of_day: 'any', themes: [] },
    as_date: false, rating: null, note: '' }, extra || {});
  window.inPack = (pack, mode) => ({ snapshot: { pack, mode: mode || 'adventure', setting: 'outdoor', time_of_day: 'any', themes: [] } });
  window.keys = (list, settings) => AmbleStamps.compute(list, settings).map(s => s.key);
"""


def t_stamp_rules_follow_the_stamp_book(site, catalog):
    page = site.open("/me/")
    page.wait_for_function("() => window.AmbleStamps")
    page.evaluate(STAMP_HELPERS)
    ev = page.evaluate
    assert ev("keys([])") == []
    assert ev("keys([mk('a', 2026, 3, 5)])") == ["first-steps", "our-year-2026"], "a first mission: First Steps and its year"
    assert ev("AmbleStamps.compute([mk('a', 2026, 3, 5)])[1].art") == "/stamps/our-year-2026.svg"
    assert ev("keys([mk('a', 2025, 3, 5)])") == ["first-steps"], "years before 2026 have passed: no year stamp"
    assert ev("AmbleStamps.compute([mk('a', 2031, 3, 5)])[1].art") == "/stamps/our-year.svg", "a year whose scene isn't drawn yet gets the plain one"
    assert ev("[2026, 2027, 2028, 2029, 2030].map(y => AmbleStamps.compute([mk('a', y, 3, 5)])[1].art)") == \
        [f"/stamps/our-year-{y}.svg" for y in range(2026, 2031)]
    assert ev("keys([mk('a', 2025, 12, 31), mk('b', 2026, 1, 1)])").count("our-year-2026") == 1
    # Lovebirds: a date mission, or a "both" mission done as a date
    assert "lovebirds" in ev("keys([mk('a', 2026, 3, 5, inPack('anywhere', 'date'))])")
    assert "lovebirds" not in ev("keys([mk('a', 2026, 3, 5, inPack('anywhere', 'both'))])")
    assert "lovebirds" in ev("keys([mk('a', 2026, 3, 5, Object.assign(inPack('anywhere', 'both'), { as_date: true }))])")
    # Road Tripper: three state packs (Anywhere isn't a state), earned on the third
    rt = ev("""AmbleStamps.compute([mk('a', 2026, 3, 1, inPack('oregon')), mk('b', 2026, 3, 2, inPack('anywhere')),
               mk('c', 2026, 3, 3, inPack('washington')), mk('d', 2026, 3, 4, inPack('oregon')), mk('e', 2026, 3, 5, inPack('idaho'))])
               .find(s => s.id === 'road-tripper')""")
    assert rt and rt["slug"] == "e", "Road Tripper is earned by the mission in the third state"
    assert rt["how"] == "Missions in three different states: Oregon, Washington and Idaho.", rt["how"]
    # Home Sweet Home: 10 different missions in your home state's pack, only once it's set
    home = "Array.from({ length: 10 }, (_, i) => mk('h' + i, 2026, 4, i + 1, inPack('oregon')))"
    assert "home-sweet-home" not in ev(f"keys({home})")
    assert "home-sweet-home" in ev(f"keys({home}, {{ home_state: 'oregon' }})")
    assert "home-sweet-home" not in ev("keys(Array.from({ length: 10 }, (_, i) => mk('same', 2026, 4, i + 1, inPack('oregon'))), { home_state: 'oregon' })"), \
        "the same mission ten times is one mission"
    # Seasons go by the day it was done; five different missions in one season
    assert "spring-has-sprung" in ev("keys(Array.from({ length: 5 }, (_, i) => mk('s' + i, 2026, 3 + (i % 3), 10)))")
    assert "spring-has-sprung" not in ev("keys(Array.from({ length: 5 }, (_, i) => mk('s0', 2026, 4, i + 1)))")
    assert "winter-wonderland" in ev("keys([mk('w1', 2025, 12, 5), mk('w2', 2026, 1, 5), mk('w3', 2026, 2, 5), mk('w4', 2027, 1, 5), mk('w5', 2027, 2, 5)])")
    assert "master-of-the-seasons" in ev("keys([mk('a', 2026, 1, 5), mk('a', 2026, 4, 5), mk('a', 2026, 7, 5), mk('a', 2026, 10, 5)])")
    assert "master-of-the-seasons" not in ev("keys([mk('a', 2026, 1, 5), mk('b', 2026, 4, 5), mk('c', 2026, 7, 5)])")
    # Our Anniversary: a date mission on the day (Feb 29 counts on Feb 28 in other years)
    assert "our-anniversary" in ev("keys([mk('a', 2025, 6, 14, inPack('anywhere', 'date'))], { anniversary: '06-14' })")
    assert "our-anniversary" not in ev("keys([mk('a', 2025, 6, 14)], { anniversary: '06-14' })"), "it has to be a date"
    assert "our-anniversary" not in ev("keys([mk('a', 2025, 6, 14, inPack('anywhere', 'date'))])"), "no anniversary set, no stamp"
    assert "our-anniversary" in ev("keys([mk('a', 2027, 2, 28, inPack('anywhere', 'date'))], { anniversary: '02-29' })")
    assert "anniversary, June 14" in ev("AmbleStamps.compute([mk('a', 2025, 6, 14, inPack('anywhere', 'date'))], { anniversary: '06-14' }).find(s => s.id === 'our-anniversary').how")
    assert ev("AmbleStamps.compute(Array.from({ length: 10 }, (_, i) => mk('h' + i, 2026, 4, i + 1, inPack('oregon'))), { home_state: 'oregon' }).find(s => s.id === 'home-sweet-home').how").endswith("Oregon.")
    assert all(ev("AmbleStamps.compute(Array.from({ length: 30 }, (_, i) => mk('x' + (i % 6), 2026, 1 + (i % 12), 1 + i, inPack(['oregon', 'idaho', 'utah'][i % 3], 'date')))).map(s => s.how)")), \
        "every stamp says how it was earned"
    # Old Favorites: five different missions done again
    fav = "Array.from({ length: 5 }, (_, i) => [mk('f' + i, 2026, 5, 1), mk('f' + i, 2026, 6, 1)]).flat()"
    assert "old-favorites" in ev(f"keys({fav})")
    assert "old-favorites" not in ev("keys(Array.from({ length: 9 }, (_, i) => mk('f0', 2026, 5, i + 1)))")
    # count milestones: every time out counts; First Steps is the first, then 10, 25, 50, 100, 200, 500, 1,000
    assert "milestone-25" in ev("keys(Array.from({ length: 25 }, (_, i) => mk('m' + (i % 3), 2026, 1 + (i % 12), 1 + i)))")
    assert "milestone-25" not in ev("keys(Array.from({ length: 24 }, (_, i) => mk('m' + i, 2026, 1 + (i % 12), 1 + i)))")
    many = ev("""AmbleStamps.compute(Array.from({ length: 1000 }, (_, i) => mk('m' + (i % 40), 2000 + Math.floor(i / 50), 1 + (i % 12), 1 + (i % 28))))
                 .filter(s => s.id.startsWith('milestone-')).map(s => [s.id, s.name, s.art])""")
    assert [m[0] for m in many] == ["milestone-%d" % n for n in (10, 25, 50, 100, 200, 500, 1000)], many
    assert many[-1][1] == "1,000 Missions" and many[-1][2] == "/stamps/milestone-1000.svg"
    assert "milestone-1" not in ev("keys([mk('a', 2026, 3, 5)])"), "First Steps is the first milestone"
    # Our Year of Adventures carries how many missions that year holds, and keeps counting after it's earned
    years = ev("AmbleStamps.compute([mk('a', 2027, 3, 1), mk('b', 2027, 9, 1), mk('a', 2027, 10, 1), mk('c', 2028, 1, 2)]).filter(s => s.year).map(s => [s.key, s.year_count, s.slug])")
    assert years == [["our-year-2027", 3, "a"], ["our-year-2028", 1, "c"]], years
    # in the order earned, and never a photo stamp on the website
    order = ev("AmbleStamps.compute([mk('a', 2026, 3, 5, inPack('anywhere', 'date')), mk('b', 2026, 3, 1)]).map(s => s.id + ':' + s.slug)")
    assert order == ["first-steps:b", "our-year:b", "lovebirds:a"], order
    assert not {"say-cheese", "the-scrapbook", "then-and-now"} & set(ev("AmbleStamps.all.map(s => s.id)"))


def t_a_new_stamp_lands_after_mark_done(site, catalog):
    mission = next(m for m in catalog["missions"] if m["mode"] == "date")
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    page.wait_for_selector(".stamp-landing")
    text = page.inner_text(".stamp-landing")
    assert "First Steps" in text and "Lovebirds" in text and "Our Year of Adventures" in text
    assert page.locator(".stamp-landing .stamp-img.lands").count() == 3, "each new stamp lands"
    assert page.locator('.stamp-landing a[href="/me/"]').count() == 1
    page.click('[data-rate="up"]')
    assert page.locator(".stamp-landing").count() == 1 and page.locator(".stamp-img.lands").count() == 0, "it stays, standing still"
    page.reload()
    page.wait_for_selector(".done-head")
    assert page.locator(".stamp-landing").count() == 0, "a stamp lands once"
    mark(page)
    page.wait_for_selector(".done-times")
    assert page.locator(".stamp-landing").count() == 0, "doing it again earns nothing new here"

    calm = site.open(f"/missions/{mission['id']}/")   # reduce motion: the stamp is just there
    calm.emulate_media(reduced_motion="reduce")
    calm.reload()
    mark(calm)
    calm.wait_for_selector(".stamp-landing")
    assert calm.evaluate("getComputedStyle(document.querySelector('.stamp-landing .stamp-img')).animationName") == "none"


def t_mark_done_lands_only_the_stamps_it_earned(site, catalog):
    """Marking a mission done once showed First Steps, Lovebirds, Had My Say, Valuable Feedback and more as new stamps,
    though they'd been earned weeks before: stamps that came in with a profile sync had never been "seen" in this browser.
    Mark done (and Did you go? on Plans) lands only the stamps that completion itself added."""
    page = site.open("/")
    key = give_profile(site, page)
    site.intake.profiles[key]["had_my_say"] = "2026-11-02"
    site.intake.profiles[key]["gifts"] = {"valuable-feedback": "2026-11-19"}
    page.evaluate("() => { const p = JSON.parse(localStorage.getItem('amble.profile')); p.last = 1; localStorage.setItem('amble.profile', JSON.stringify(p)); }")
    date = next(m for m in catalog["missions"] if m["mode"] == "date")
    other = next(m for m in catalog["missions"] if m["id"] != date["id"])
    page.goto(site.base + f"/missions/{other['id']}/")
    page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.gifts && p.gifts['valuable-feedback'] && p.hadMySay; }")
    # a date mission done last year, and a "seen" list from before any of it reached this browser (as after a sync)
    page.evaluate("""m => {
        localStorage.setItem('amble.done', JSON.stringify({v: 1, hidden: [], done: [{mission: m, done_at: '2025-10-04T18:00:00Z',
            snapshot: {pack: 'anywhere', mode: 'date', setting: 'any', time_of_day: 'any', themes: []}}]}));
        localStorage.setItem('amble.stamps.seen', '[]');
    }""", date["full_id"])
    page.reload()
    page.wait_for_selector(".done-mark")
    held = page.evaluate("AmbleStamps.held()")
    assert {"first-steps", "lovebirds", "had-my-say", "valuable-feedback"} <= set(held), held
    mark(page)
    page.wait_for_selector(".stamp-landing")
    text = page.inner_text(".stamp-landing")
    year = page.evaluate("new Date().getFullYear()")
    assert f"Our Year of Adventures: {year}" in text, text
    for old in ("First Steps", "Lovebirds", "Had My Say", "Valuable Feedback"):
        assert old not in text, f"{old} was already yours, so it isn't new: {text}"
    assert page.locator(".stamp-landing .stamp-img").count() == 1, "only the one stamp this time earned"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.stamps.seen'))") == [f"our-year-{year}"], \
        "what landed counts as seen; nothing else is marked seen behind your back"


def t_stamp_book_in_order_with_find_pages(site, catalog):
    page = site.open("/me/")
    use_local(page)
    page.reload()
    page.wait_for_selector(".book")
    assert page.evaluate("document.querySelector('.me-book').compareDocumentPosition(document.querySelector('.me-done')) & 4"), \
        "the stamp book comes first, then the missions done"
    assert page.locator(".book .stamp").count() == 0 and page.locator(".stamp-blank").count() == 12, "an empty book is all empty spots"
    assert "first stamp lands" in page.inner_text(".book-none")
    page.evaluate(STAMP_HELPERS)
    page.evaluate("""() => {
      const done = [];
      for (let y = 2027; y <= 2040; y++) done.push(mk('y' + y, y, 7, 4));                 // a year stamp each year
      done.push(mk('date', 2041, 2, 14, inPack('anywhere', 'date')));
      localStorage.setItem('amble.done', JSON.stringify({ v: 1, done, hidden: [], settings: {} }));
    }""")
    page.reload()
    page.wait_for_selector(".book .stamp")
    n = page.evaluate("AmbleStamps.earned().length")
    assert n == 19, n   # First Steps, 15 years, Summer Lovin' (5 Julys), 10 Missions, Lovebirds
    assert page.locator(".book .stamp").count() == 12 and "Pages 1–2 of 4" in page.inner_text(".book-where")
    first = page.locator(".book .stamp-spot").first.inner_text()
    assert "First Steps" in first and "y2027" in first and "Jul 4, 2027" in first, "the book starts with the first stamp earned"
    assert page.locator(".stamp-spot.open-spot").count() == 0
    page.click(".book-next")
    assert "Pages 3–4 of 4" in page.inner_text(".book-where") and page.locator(".book .stamp").count() == 7
    assert page.locator(".stamp-spot.open-spot").count() == 5 and page.locator(".stamp-spot.open-spot").all_inner_texts() == [""] * 5, \
        "empty spots have no names"
    assert page.is_disabled(".book-next")
    page.click(".book-back")
    page.click(".book-newest")
    assert "Pages 3–4" in page.inner_text(".book-where")
    page.wait_for_function("() => (document.activeElement.getAttribute('aria-label') || '').startsWith('Lovebirds')")   # Newest stamp goes to it
    page.click('.book-menu [data-view="seasons"]')
    page.wait_for_selector("h3#book-title:has-text('Seasons')")
    assert page.evaluate("location.hash") == "", "Find a stamp pages leave the address alone"
    assert page.locator(".book-page.find .stamp").count() == 1 and "Summer Lovin'" in page.inner_text(".book-page.find")
    assert page.inner_text('.book-menu [data-view="memories"] small') == "16"
    page.click('.book-menu [data-view="memories"]')
    page.wait_for_selector("h3#book-title:has-text('Memories')")
    assert "10 Missions" in page.inner_text(".book-page.find")
    assert "1 mission" in page.locator(".book-page.find .stamp-spot").first.inner_text(), "a year stamp says how many missions that year"
    page.click('.book-menu [data-view="places"]')
    page.wait_for_selector("h3#book-title:has-text('Places')")
    assert "None here yet" in page.inner_text(".book-view")
    page.click('.book-menu [data-view="book"]')
    page.wait_for_selector(".book .stamp")
    assert "Pages 3–4" in page.inner_text(".book-where"), "the book stays open where you left it"
    page.click(".book-back")
    page.locator(".book .stamp").first.click()
    page.wait_for_selector(".stamp-dialog[open]")
    assert "First Steps" in page.inner_text(".stamp-dialog") and page.locator('.stamp-dialog a[href="/missions/y2027/"]').count() == 1
    assert page.inner_text(".stamp-how") == "HOW YOU EARNED IT\nYour very first mission marked done." or \
        page.inner_text(".stamp-how p") == "Your very first mission marked done."
    assert page.locator(".stamp-dialog .stamp-year-count").count() == 0, "only year stamps show a count"
    page.keyboard.press("Escape")
    assert page.evaluate("document.activeElement.classList.contains('stamp')"), "closing goes back to the stamp"
    page.locator(".book .stamp").nth(1).click()
    page.wait_for_selector(".stamp-dialog[open]")
    assert page.inner_text(".stamp-dialog .stamp-year-count") == "1 mission in 2027."
    page.keyboard.press("Escape")
    phone = site.open("/me/", viewport={"width": 390, "height": 900})
    use_local(phone)
    phone.reload()
    phone.wait_for_selector(".book")
    assert phone.locator(".book-page").count() == 1, "one page at a time on a phone"
    phone.set_viewport_size({"width": 1100, "height": 900})   # turned sideways or a wider window: two pages, once it redraws
    phone.wait_for_function("() => document.querySelectorAll('.book-page').length === 2")
    assert page.locator('meta[name="robots"][content="noindex"]').count() == 1


def t_stamp_settings_are_kept_and_backed_up(site, catalog):
    oregon = [m for m in catalog["missions"] if m["pack"] == "oregon"][:10]
    if len(oregon) < 10:
        return
    page = site.open("/me/settings/")
    page.evaluate("ms => localStorage.setItem('amble.done', JSON.stringify({ v: 1, hidden: [], done: ms.map((m, i) => ({"
                  " rid: 'or' + String(i).padStart(4, '0'), mission: m.full_id, slug: m.id, name: m.name,"
                  " done_at: new Date(2026, 3, i + 1, 12).toISOString(),"
                  " snapshot: { pack: m.pack, mode: m.mode, setting: '', time_of_day: '', themes: [] } })) }))", oregon)
    give_profile(site, page)
    page.wait_for_selector(".me-stamps")
    page.select_option("#me-home", "oregon")
    page.wait_for_selector("text=Home state saved")
    assert "Home Sweet Home" in page.inner_text(".form-status"), "setting it says which stamp it earned"
    assert page.evaluate("document.activeElement.id") == "me-home"
    assert "The day you got together" in page.inner_text(".me-ann"), "says whose anniversary it means"
    page.select_option("#me-ann-month", "02")
    page.select_option("#me-ann-day", "31")
    page.wait_for_selector("text=Anniversary saved")
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).settings") == {"home_state": "oregon", "anniversary": "02-29"}
    page.click('button:has-text("Copy a backup code")')
    code = page.input_value("#me-code")
    other = site.open("/me/settings/")
    give_profile(site, other)
    other.fill("#me-paste", code)
    other.click('button:has-text("Add from this code")')
    other.wait_for_selector("text=Added 10 missions")
    assert other.input_value("#me-home") == "oregon" and other.input_value("#me-ann-day") == "29", "the backup brings the settings"
    other.goto(site.base + "/me/")
    other.click('.book-menu [data-view="places"]')
    other.wait_for_selector(".book-page.find .stamp")
    assert "Home Sweet Home" in other.inner_text(".book-page.find")
    other.click(".me-settings-link")
    other.wait_for_url("**/me/settings/")
    other.select_option("#me-home", "")
    other.wait_for_selector("text=Home state cleared")
    assert "home_state" not in other.evaluate("JSON.parse(localStorage.getItem('amble.done')).settings")
    # Remove account: one more question first, then everything on this device goes
    other.click(".me-remove-btn")
    assert other.is_visible(".me-remove-yes") and other.evaluate("document.activeElement.textContent") == "Cancel"
    assert not other.is_visible(".me-remove-btn"), "while it asks, the first button steps aside"
    other.click(".me-remove-cancel")
    assert not other.is_visible(".me-remove-yes") and other.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 10
    other.click(".me-remove-btn")
    other.click(".me-remove-yes")
    other.wait_for_selector("text=Your account was removed")
    left = other.evaluate("JSON.parse(localStorage.getItem('amble.done'))")
    assert (left["done"], left["hidden"], left["settings"]) == ([], [], {}), left
    other.wait_for_selector(".me-start")
    assert other.locator("#me-ann-month").count() == 0, "no profile any more: Settings is back to just Your profile"
    other.goto(site.base + "/me/")
    other.wait_for_selector(".me-welcome")     # nothing left here and no profile: the full page, and the stamps went too
    assert other.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 0, "and the stamps with it"
