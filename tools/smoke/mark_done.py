"""Browser tests: Mark done, done again, Not for us, Save for later, the Planned and Saved chips, rolls that skip what
you've done, the hide-done filter, and the free-profile and recovery-email prompts around Mark done (site/js/done.js,
site/js/me.js). The "free profiles" banner inside is kept from the original file, where these tests sat under it.

Run just these: SMOKE_FILE=mark_done python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import json

from smoke.harness import PHONE
from smoke.helpers import done_list, give_profile, mark, more_filters, plan_mission, put_plan, use_local


# ---- Mark done, Your missions and backups (site/js/done.js, site/js/me.js) ----


def t_mark_done_keeps_the_mission_and_how_it_went(site, catalog):
    mission = catalog["missions"][0]
    path = f"/missions/{mission['id']}/"
    page = site.open(path)
    mark(page)
    assert "Done" in page.inner_text(".done-head")
    assert page.locator(".done-now").count() == 1 and page.locator("details.done-entry").count() == 0, "one time: the tray, no rows"
    assert page.evaluate("document.activeElement.classList.contains('done-head')"), "focus lands on Done, ready for how it went"
    assert page.locator(".done-title .done-day input[type=date]").count() == 1, "the day sits in the title line"
    assert page.evaluate("document.querySelector('.done-day input').labels[0].textContent") == "Day you did it", "and keeps its label"
    assert page.locator(".done-title .pc-open").count() == 1 and page.locator(".done-foot .done-remove").count() == 1
    page.click('[data-rate="up"]')
    assert page.get_attribute('[data-rate="up"]', "aria-pressed") == "true"
    page.fill(".done-note textarea", "Best sandwich of the year.")
    page.locator(".done-note textarea").blur()
    page.reload()
    page.wait_for_selector(".done-head")
    assert page.get_attribute('[data-rate="up"]', "aria-pressed") == "true", "the rating survives a reload"
    assert page.input_value(".done-note textarea") == "Best sandwich of the year.", "and so does the note"
    page.goto(site.base + "/me/")
    page.wait_for_selector(".me-list li")
    row = page.locator(".me-list li").first
    assert mission["name"] in row.inner_text() and "Loved it" in row.inner_text()
    assert "Best sandwich of the year." in row.inner_text()
    page.goto(site.base + path)
    page.click(".done-remove")
    sure = page.inner_text(".done-remove-sure")
    assert "takes back" in sure and "First Steps" in sure and "comes back if you mark it done again" in sure.replace("They come", "It comes"), sure
    page.click(".done-remove-keep")
    assert page.locator(".done-now").count() == 1, "Keep it keeps it"
    page.click(".done-remove")
    page.click(".done-remove-yes")
    page.wait_for_selector(".done-lead")
    page.wait_for_function("() => [...document.querySelectorAll('.done-box .sr')].some(e => e.textContent.includes('taken back too'))")   # and says so
    page.goto(site.base + "/me/")
    page.wait_for_selector(".me-welcome")                     # nothing left on this device and no profile: the full page
    use_local(page)
    page.reload()
    page.wait_for_selector("text=Nothing marked done yet")


def t_done_again_counts_and_the_day_can_change(site, catalog):
    mission = catalog["missions"][1]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    page.fill('.done-box input[type="date"]', "2025-06-01")
    page.wait_for_function("() => JSON.parse(localStorage.getItem('amble.done')).done[0].done_at.startsWith('2025-06-01')")
    assert page.input_value(".done-day input") == "2025-06-01"
    assert page.inner_text(".done-mark") == "Mark done again", "the done button stays, for next time"
    assert "null" not in page.inner_text(".done-box"), "no stray null"
    mark(page)
    page.wait_for_selector(".done-times")
    assert "2 times" in page.inner_text(".done-head")
    assert page.locator(".done-now").count() == 1 and page.locator(".done-older details.done-entry:not([open])").count() == 1, \
        "the newest is the tray, the earlier time a collapsed row under it"
    assert page.inner_text(".done-older summary").startswith("Done June 1, 2025"), "newest first"
    page.click(".done-older summary")
    assert page.input_value(".done-older input[type=date]") == "2025-06-01", "the row opens to its own day"
    page.goto(site.base + f"/packs/{mission['pack']}/")
    chip = page.locator(f'a.card[href="/missions/{mission["id"]}/"] .done-chip')
    chip.wait_for()
    assert "Done ×2" in chip.inner_text(), "cards of missions you've done say so"
    assert page.locator(".card .done-chip").count() == 1
    page.goto(site.base + "/me/")
    page.wait_for_selector(".me-list li")
    assert page.locator(".me-list li").count() == 2
    assert "1 mission done" in page.inner_text("#me-done-title")
    assert "since Jun 1, 2025" in page.inner_text(".me-done .hint")


def t_not_for_us_is_never_picked(site, catalog):
    ids = [m["full_id"] for m in catalog["missions"]]
    keep = next(m for m in catalog["missions"] if m["pack"] == "anywhere")   # with no ZIP set, a roll deals from Anywhere
    hidden = [i for i in ids if i != keep["full_id"]]
    page = site.open("/missions/" + keep["id"] + "/")
    page.evaluate("h => localStorage.setItem('amble.done', JSON.stringify({v: 1, done: [], hidden: h}))", hidden)
    page.goto(site.base + "/")
    page.wait_for_selector("#ticket-slot .env", state="attached")
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    assert page.inner_text("#reveal-title") == keep["name"], "only the mission that isn't hidden can be picked"
    assert page.locator("#reveal-done .done-mark").count() == 1, "Mark done is under a picked mission too"
    mark(page, '#reveal-done')
    page.wait_for_selector("#reveal-done .done-head")


def t_marking_one_down_offers_not_for_us(site, catalog):
    mission = catalog["missions"][2]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    assert page.locator('.done-box label.check:has-text("Not for us")').count() == 0
    page.click('[data-rate="down"]')
    page.check('.done-box label.check:has-text("Not for us") input')
    page.goto(site.base + f"/packs/{mission['pack']}/")
    card = page.locator(f'a.card[href="/missions/{mission["id"]}/"]')
    page.wait_for_selector(f'a.card.is-skipped[href="/missions/{mission["id"]}/"]')
    assert float(card.evaluate("a => getComputedStyle(a).opacity")) < 0.7, "Not for us missions are faded"
    assert page.locator("a.card.is-skipped").count() == 1, "only that one, and it keeps its place"
    assert card.locator(".skip-chip").inner_text() == "Not for us"
    page.goto(site.base + "/me/settings/")
    assert page.locator(".me-hidden").count() == 0, "without a profile, Settings is only Your profile"
    give_profile(site, page)
    page.wait_for_selector(".me-hidden .me-list li")
    page.click('.me-hidden button:has-text("Show it again")')
    page.wait_for_selector(".me-hidden .me-list", state="detached")
    assert "Not really" in page.inner_text(".me-hidden"), "with nothing set aside, it says how to set one aside"
    page.goto(site.base + f"/packs/{mission['pack']}/")
    page.wait_for_selector(f'a.card[href="/missions/{mission["id"]}/"] .done-chip')
    assert page.locator("a.card.is-skipped, .card .skip-chip").count() == 0, "Show it again brings it back to full colour"


def t_not_for_us_button_on_a_mission(site, catalog):
    mission = catalog["missions"][4]
    page = site.open(f"/missions/{mission['id']}/")
    btn = page.locator(".ticket .skip-btn")
    assert btn.inner_text() == "Not for us" and btn.get_attribute("aria-pressed") == "false"
    assert page.evaluate("getComputedStyle(document.querySelector('.ticket .skip-btn')).boxShadow").count("inset") == 1, "outlined"
    assert page.locator(".ticket-foot .report").count() == 1, "it sits with Report a problem"
    btn.click()
    assert btn.get_attribute("aria-pressed") == "true", "no need to mark it done first"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).hidden") == [mission["full_id"]]
    assert page.locator(".done-entry").count() == 0, "and it isn't marked done"
    page.goto(site.base + f"/packs/{mission['pack']}/")
    page.wait_for_selector(f'a.card.is-skipped[href="/missions/{mission["id"]}/"]')
    page.goto(site.base + f"/missions/{mission['id']}/")
    page.click(".ticket .skip-btn")
    assert page.get_attribute(".ticket .skip-btn", "aria-pressed") == "false", "tapping again brings it back"
    home = site.home()
    home.click("#roll-btn")
    home.wait_for_selector("#reveal-title")
    assert home.locator(".reveal .skip-btn, #reveal-slot .skip-btn").count() == 1, "a picked mission has it too"

def t_save_for_later_star_on_a_mission(site, catalog):
    """The gold star beside Not for us saves a mission for later (a plan with no day), says so in a line under the row,
    shows a Saved chip on its card, and gives way to Not for us (and back)."""
    mission = catalog["missions"][4]
    page = site.open(f"/missions/{mission['id']}/")
    x, star = page.locator(".ticket .skip-btn"), page.locator(".ticket .want-btn")
    assert star.inner_text() == "Save for later" and star.get_attribute("aria-pressed") == "false"
    assert star.get_attribute("title") and x.get_attribute("title"), "both have a hover hint"
    xb, sb = x.bounding_box(), star.bounding_box()
    assert xb["x"] < sb["x"] and abs(xb["y"] - sb["y"]) < 4, "the star sits just right of the X"
    star.click()
    assert star.get_attribute("aria-pressed") == "true"
    assert "Saved for later" in page.inner_text(".ticket .marks-say"), "it says what it did, on desktop too"
    assert page.get_attribute(".ticket .marks-say a", "href") == "/me/saved/"
    plans = page.evaluate("AmbleDone.plans()")
    assert len(plans) == 1 and plans[0]["day"] == "" and plans[0]["name"] == mission["name"], plans
    page.goto(site.base + f"/packs/{mission['pack']}/")
    chip = page.locator(f'a.card[href="/missions/{mission["id"]}/"] .want-chip')
    chip.wait_for()
    assert "Saved" in chip.inner_text()
    page.goto(site.base + f"/missions/{mission['id']}/")
    page.click(".ticket .skip-btn")
    assert page.get_attribute(".ticket .want-btn", "aria-pressed") == "false", "Not for us takes it off Saved for later"
    assert page.evaluate("AmbleDone.plans().length") == 0
    assert "Not for us" in page.inner_text(".ticket .marks-say")
    page.click(".ticket .want-btn")
    assert page.get_attribute(".ticket .skip-btn", "aria-pressed") == "false", "and saving it brings it back"
    page.click(".ticket .want-btn")
    assert page.evaluate("AmbleDone.plans().length") == 0 and "Taken off" in page.inner_text(".ticket .marks-say")
    # phones: icons only, the words still read aloud
    phone = site.open(f"/missions/{mission['id']}/", viewport=PHONE)
    lbl = phone.locator(".ticket .want-btn .mark-lbl")
    assert lbl.bounding_box()["width"] <= 1 and phone.locator(".ticket .want-btn").bounding_box()["width"] >= 44
    phone.click(".ticket .want-btn")
    assert phone.is_visible(".ticket .marks-say") and "Saved" in phone.inner_text(".ticket .marks-say")


def t_planned_chip_on_cards_and_saved_for_later_isnt_planned_ahead(site, catalog):
    m = plan_mission(catalog)
    page = site.open(f"/packs/{m['pack']}/")
    put_plan(page, m, 2, 0)
    page.reload()
    chip = page.locator(f'a.card[href="/missions/{m["id"]}/"] .planned-chip')
    chip.wait_for()
    assert chip.inner_text().startswith("Planned ") and page.locator(f'a.card[href="/missions/{m["id"]}/"] .want-chip').count() == 0
    # a mission saved for later days ago, then done: the save clears, but it isn't Planned Ahead (that needs a day)
    other = catalog["missions"][5]
    page.goto(site.base + f"/missions/{other['id']}/")
    page.click(".ticket .want-btn")
    page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('amble.done')); const t = new Date(); t.setDate(t.getDate() - 5);
                             st.plans.forEach(p => { if (p.day === '') { p.added_at = t.toISOString(); p.updated_at = t.toISOString(); } });
                             localStorage.setItem('amble.done', JSON.stringify(st)); }""")
    c = page.evaluate("i => AmbleDone.add({ mission: i.full_id, slug: i.id, name: i.name })", other)
    assert c["via"] is None and not page.evaluate("AmbleDone.wanted(%s)" % json.dumps(other["full_id"]))
    assert not any(s["id"] == "planned-ahead" for s in page.evaluate("AmbleStamps.earned()"))


# ---- free profiles (site/js/profile.js), against FakeIntake ----


def t_rolls_skip_a_look_alike(site, catalog):
    """Adam rolled the Oregon Symphony, then Dress-Up Orchestra Night. The next roll skips a mission too much like
    the one just shown (it goes back to the bottom of the deck), and still deals when only look-alikes are left."""
    page = site.open("/")
    page.wait_for_selector("#ticket-slot .env", state="attached")
    r = page.evaluate("""() => {
      const by = (id) => S.missions.find((m) => m.full_id === id);
      const sym = by("amblebee/oregon-symphony-night"), orch = by("amblebee/dress-up-orchestra-night");
      const out = { known: !!(sym && orch) && tooAlike(sym, orch) && tooAlike(orch, sym) };
      const all = pool();
      let a = null, b = null;
      for (const x of all) { for (const y of all) { if (!a && x !== y && tooAlike(x, y)) { a = x; b = y; } } }
      if (!a) return out;
      const c = all.find((x) => x !== a && x !== b && !tooAlike(a, x));
      S.current = a;
      saveDeck({ key: deckFor(readFilters()), order: [b.full_id, c.full_id], pos: 0 });
      const picked = pickMission();
      out.pair = true; out.skipped = picked.full_id !== b.full_id && !tooAlike(a, picked);
      out.stillThere = loadDeck().order.includes(b.full_id);
      return out;
    }""")
    assert r["known"], "the two symphony missions count as look-alikes"
    assert r.get("pair"), "the Anywhere pack has at least one look-alike pair to test with"
    assert r["skipped"] and r["stillThere"], r


def t_rolls_pick_something_new_until_asked(site, catalog):
    anywhere = [m for m in catalog["missions"] if m["pack"] == "anywhere"]   # with no ZIP set, a roll deals from Anywhere
    keep = anywhere[0]
    page = site.open("/missions/" + keep["id"] + "/")
    done_list(page, [m["full_id"] for m in anywhere[1:]])
    page.goto(site.base + "/")
    page.wait_for_selector("#ticket-slot .env", state="attached")
    page.click("#roll-btn")
    for _ in range(3):
        page.wait_for_selector("#reveal-title")
        assert page.inner_text("#reveal-title") == keep["name"], "the one not done yet is picked"
        assert "haven't done" in page.inner_text("#reveal-fresh")
        page.click("#reveal-actions >> text=Open another")
    page.wait_for_selector("#reveal-title")
    page.click("#reveal-fresh >> text=Include them too")
    assert page.evaluate("localStorage.getItem('amble.roll.repeats')") == "1", "the choice is remembered"
    assert "including ones you've done" in page.inner_text("#reveal-fresh")
    names = set()
    for _ in range(12):
        page.click("#reveal-actions >> text=Open another")
        page.wait_for_selector("#reveal-title")
        names.add(page.inner_text("#reveal-title"))
    assert len(names) > 1, "with repeats on, done missions come up again"
    page.click("#reveal-fresh >> text=Only ones we haven't done")
    assert page.evaluate("localStorage.getItem('amble.roll.repeats')") is None
    # every one done: it says so, and still deals
    done_list(page, [m["full_id"] for m in anywhere])
    page.goto(site.base + "/")
    page.wait_for_selector("#ticket-slot .env", state="attached")
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    assert "every mission that fits" in page.inner_text("#reveal-fresh")


def t_hide_ones_we_have_done_filter(site, catalog):
    page = site.home()
    more_filters(page)
    assert page.locator("#new-field").is_hidden(), "nothing done yet: no filter to show"
    done = catalog["missions"][0]
    done_list(page, [done["full_id"]])
    page.reload()
    page.wait_for_selector("#ticket-slot .env", state="attached")
    more_filters(page)
    page.select_option("#pack-select", "all")
    page.click("#new-field")
    page.wait_for_function("location.search.includes('new=1')")
    ids = page.evaluate("pool().map((m) => m.id)")
    assert len(ids) == len(catalog["missions"]) - 1 and done["id"] not in ids, "every mission but the done one"
    page.goto(site.base + "/?new=1")
    page.wait_for_selector("#ticket-slot .env", state="attached")
    assert page.is_checked("#f-new"), "the filter comes back from the address"


def t_mark_done_mentions_stamps_until_the_first(site, catalog):
    mission = catalog["missions"][0]
    page = site.open(f"/missions/{mission['id']}/")
    page.wait_for_selector(".done-mark")
    assert "collect stamps" in page.inner_text(".done-box")
    mark(page)
    page.reload()
    page.wait_for_selector(".done-head")
    other = catalog["missions"][1]
    page.goto(site.base + f"/missions/{other['id']}/")
    page.wait_for_selector(".done-mark")
    assert page.locator(".done-stamp-hint").count() == 0, "once a stamp is earned, the hint has done its job"


def t_no_recovery_email_warns_only_when_signing_out_and_masks_it(site, catalog):
    page = site.open("/me/")
    assert "has-profile" not in (page.get_attribute(".top .nav-profile", "class") or "")
    key = give_profile(site, page)
    page.wait_for_selector(".profile-bar.is-saved")
    assert "has-profile" in page.get_attribute(".top .nav-profile", "class"), "the header shows there's a profile"
    bar = page.inner_text(".profile-bar")
    assert "only way back in" not in bar and "Add an email" not in bar, "signed in is signed in: no nag on the bar (Max, Dec 2026)"
    assert page.locator(".profile-bar a, .profile-bar button").all_inner_texts() == ["Profile link and recovery", "Sign out"]
    page.click(".profile-bar .me-bar-out")
    page.wait_for_selector(".me-out-confirm")
    assert page.evaluate("document.activeElement.id") == "me-out-title", "focus moves to the confirm"
    assert page.get_attribute(".me-bar-out", "aria-expanded") == "true"
    text = page.inner_text(".me-out-confirm")
    assert "haven't added a recovery email" in text and page.is_visible(".me-out-copy"), "the warning lives only in the sign out confirm"
    assert "already sent stay counted" in text
    page.keyboard.press("Escape")
    assert page.locator(".me-out-confirm").count() == 0 and page.evaluate("document.activeElement.classList.contains('me-bar-out')")
    site.intake.profiles[key]["email"] = True
    page.evaluate("localStorage.setItem('amble.email', 'maxwell@example.com');"
                  "const p = JSON.parse(localStorage.getItem('amble.profile')); p.email = true;"
                  "localStorage.setItem('amble.profile', JSON.stringify(p))")
    page.reload()
    page.wait_for_selector(".profile-bar.is-saved")
    assert "null" not in page.inner_text(".profile-bar"), "no stray null"
    page.click(".profile-bar .me-bar-out")
    assert "recovery email" not in page.inner_text(".me-out-confirm") and page.locator(".me-out-copy").count() == 0, \
        "with a recovery email, no warning"
    page.click(".me-out-cancel")
    page.goto(site.base + "/me/settings/")
    page.wait_for_selector("label[for=me-email]")
    label = page.inner_text("label[for=me-email]")
    assert "m•••••l@e•••••e.com" in label and "maxwell" not in label, label
    page.goto(site.base + "/contact/")
    page.wait_for_selector(".intake-form", state="visible")
    assert page.input_value("#contact-email") == "maxwell@example.com"
    assert page.locator(".filled-note").inner_text().endswith("Filled in from your profile")
    page.fill("#contact-email", "other@example.com")
    assert page.locator(".filled-note").count() == 0, "typed over: no longer from the profile"


def t_faq_explains_profiles_and_stamps(site, catalog):
    page = site.open("/faq/")
    for q in ("profile", "notes", "lost", "stamp-gone", "not-for-us"):
        assert page.locator(f"details#{q} summary").count() == 1, q


def t_mark_done_offers_a_free_profile_until_not_now(site, catalog):
    mission = catalog["missions"][5]
    before = len(site.intake.posts)
    page = site.open(f"/missions/{mission['id']}/")
    page.click(".done-mark")
    page.wait_for_selector(".profile-dlg[open]")
    text = page.inner_text(".profile-dlg")
    assert "Marked done! Keep it safe?" in text and "no password" in text.lower(), text
    assert "only keep your mission log" in text.lower() and "notes you write" in text, "it says what's kept"
    assert page.locator(".done-entry").count() == 1, "the mission is marked whatever they choose"
    page.click(".profile-dlg .profile-start")
    text = page.inner_text(".profile-dlg")
    assert "Add an email and display name" in text and "scrambled fingerprint" in text and "optional" in text, "step 2, and how the email is handled"
    page.keyboard.press("Escape")
    page.wait_for_selector(".profile-dlg[open]", state="detached")
    page.click(".done-mark")
    page.wait_for_selector(".profile-dlg[open]")   # closing it isn't a No: it asks again
    page.click(".profile-dlg .profile-later")
    page.wait_for_selector(".profile-dlg[open]", state="detached")
    page.click(".done-mark")
    assert page.locator(".profile-dlg[open]").count() == 0, "after Not now it stops asking"
    page.goto(site.base + f"/missions/{catalog['missions'][8]['id']}/")
    page.click(".done-mark")
    assert page.locator(".profile-dlg[open]").count() == 0, "on every page of this browser"
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-nudge")
    assert "only on this device" in page.inner_text(".profile-bar")
    page.click('.profile-bar button:has-text("Start a free profile")')
    page.wait_for_selector(".profile-dlg[open]")   # asking for one still works
    assert "Start a free profile" in page.inner_text(".profile-dlg h2")
    page.keyboard.press("Escape")
    page.goto(site.base + "/me/settings/")
    sections = page.locator(".me-app > section").evaluate_all("els => els.map(e => e.id)")
    assert sections == ["profile", "remove"], f"without a profile, Settings is Your profile and Delete what's on this device: {sections}"
    assert not [p for p, _ in site.intake.posts[before:] if p.startswith("/profile")], "nothing goes to the server without a profile"
