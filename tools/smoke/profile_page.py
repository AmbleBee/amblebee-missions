"""Browser tests: Your profile (/me/): the profile button, the no-profile page and nudge, sign out and local delete, plus
the no-email warning, the PIN and devices, Messages, the display name in forms and the forms' sign-in box
(site/js/me.js, site/js/profile.js). Also two that sat here in the original file: Add to calendar in the pop-up and
the 21+ badge.

Run just these: SMOKE_FILE=profile_page python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import secrets
import string
from datetime import datetime, timedelta, timezone

from smoke.harness import PHONE
from smoke.helpers import give_profile, mark, plan_mission, put_plan


def t_profile_button_goes_straight_to_the_profile(site, catalog):
    page = site.open("/about/")
    btn = page.locator(".top nav > a.nav-profile")
    assert btn.get_attribute("aria-expanded") is None and page.locator(".profile-menu").count() == 0, "no popup menu any more"
    assert page.locator('.menu-panel a[href="/contact/"]').count() == 1, "Support stays in More, as Contact"
    assert page.is_hidden(".nav-profile .nav-dot"), "no dot with nothing waiting"
    put_plan(page, catalog["missions"][1], -2, -6)                           # a plan whose day has passed: a honey dot
    page.reload()
    assert page.is_visible(".nav-profile .nav-dot") and "1 plan to check" in page.inner_text(".nav-profile .sr")
    btn.focus()
    page.keyboard.press("Enter")
    page.wait_for_url("**/me/")
    page.wait_for_selector(".me-tab[data-tab='plans'] .me-tab-dot", state="visible")    # the same dot on the Plans tab
    assert "1 plan to check" in page.inner_text(".me-tab[data-tab='plans'] .me-tab-dot .sr")
    assert not page.locator(".me-tab-dot.is-reply").is_visible(), "red only for replies"
    page.click(".me-tab[data-tab='plans']")
    page.wait_for_selector(".plan-ask")
    page.click(".plan-ask .plan-no")
    page.wait_for_function("() => document.querySelector('.nav-profile .nav-dot').hidden")
    page.wait_for_selector(".me-tab[data-tab='plans'] .me-tab-dot", state="hidden")
    phone = site.open("/contact/", PHONE)
    phone.click(".top nav > a.nav-profile")
    phone.wait_for_url("**/me/")
    assert phone.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def t_no_profile_and_nothing_saved_gets_the_full_page(site, catalog):
    page = site.open("/me/")
    page.wait_for_selector(".me-welcome")
    assert page.inner_text(".me-welcome h2") == "Keep your stamps, plans and notes"
    assert [h.strip() for h in page.locator(".me-welcome h3").all_inner_texts()] == ["Start a free profile", "Open my profile", "Use this device for now"]
    assert page.is_hidden(".me-tabs") and page.is_hidden(".me-book") and page.is_hidden(".profile-bar"), "tabs and the empty book step aside"
    page.click(".me-welcome-lost")                     # Lost it? opens the recovery email form in the card
    assert page.is_visible(".me-welcome .me-lost-form") and page.evaluate("document.activeElement.id") == "me-lost"
    page.fill("#me-welcome-open", "nope")
    page.click(".me-welcome .me-open-form button")
    assert "doesn't look like a profile link" in page.inner_text(".me-welcome .form-status")
    page.click(".me-welcome-local")
    page.wait_for_selector(".me-book", state="visible")
    assert page.is_hidden(".me-welcome") and page.is_visible(".me-tabs")
    assert page.evaluate("document.activeElement.id") == "me-book-title", "focus lands on the stamp book"
    assert page.is_hidden(".profile-bar"), "nothing saved yet, so no nudge either"
    page.reload()
    page.wait_for_selector(".me-book", state="visible")
    assert page.locator(".me-welcome").count() == 0, "Use local for now is remembered"
    # a new browser: starting a profile from the full page leaves the normal profile
    other = site.open("/me/")
    other.click(".me-welcome-start")
    other.wait_for_selector(".profile-dlg[open]")
    other.click(".profile-dlg .profile-start")
    other.click(".profile-dlg .profile-continue")
    other.check("#profile-understand")
    other.click(".profile-dlg .profile-without")
    other.wait_for_selector("#profile-link")
    other.wait_for_selector(".me-welcome", state="hidden")
    other.keyboard.press("Escape")
    other.wait_for_selector(".profile-bar.is-saved")
    assert other.is_visible(".me-tabs")
    # the dialog's close event (which moves focus) is queued after Escape, so wait for it rather than read focus at once
    other.wait_for_function("() => document.activeElement && document.activeElement.tagName === 'H1'", timeout=3000)   # focus isn't lost when the full page goes


def t_local_nudge_explains_and_comes_back_with_a_new_stamp(site, catalog):
    m = catalog["missions"][2]
    page = site.open(f"/missions/{m['id']}/")
    page.evaluate("localStorage.setItem('amble.profile.declined', new Date().toISOString())")   # no offer dialog on Mark done
    mark(page)
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-nudge")
    assert page.locator(".me-welcome").count() == 0, "something saved: the normal profile with a nudge, not the full page"
    tip = page.locator(".profile-bar .toggletip")
    assert tip.get_attribute("aria-expanded") == "false"
    tip.click()
    assert page.is_visible(".toggletip-bubble") and tip.get_attribute("aria-expanded") == "true", "a tap or click opens it"
    assert "unless you keep a backup" in page.inner_text(".toggletip-bubble")
    page.mouse.move(5, 700)
    assert page.is_visible(".toggletip-bubble"), "clicked open, it stays open when the pointer leaves"
    page.keyboard.press("Escape")
    assert page.is_hidden(".toggletip-bubble")
    page.mouse.click(5, 700)
    page.hover(".profile-bar .toggletip")
    assert page.is_visible(".toggletip-bubble"), "and hover opens it"
    page.mouse.move(5, 700)
    assert page.is_hidden(".toggletip-bubble")
    phone = site.open("/me/", PHONE)
    phone.evaluate("d => localStorage.setItem('amble.done', d)", page.evaluate("localStorage.getItem('amble.done')"))
    phone.reload()
    phone.click(".profile-bar .toggletip")
    assert phone.is_visible(".toggletip-bubble"), "a tap on a phone opens it"
    box = phone.locator(".toggletip-bubble").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= PHONE["width"], "the bubble stays on screen"
    page.click(".me-nudge-keep")
    assert page.is_hidden(".profile-bar") and "earn a new stamp" in page.inner_text(".me-app .form-status")
    page.reload()
    page.wait_for_selector(".me-book")
    assert page.is_hidden(".profile-bar"), "Keep using local is remembered"
    page.goto(site.base + f"/missions/{catalog['missions'][5]['id']}/")
    mark(page)                                         # a second mission: no new stamp... unless it earns one
    page.goto(site.base + "/me/")
    page.wait_for_selector(".me-book")
    held = page.evaluate("JSON.parse(localStorage.getItem('amble.nudge.local'))")
    now = page.evaluate("AmbleStamps.held()")
    assert page.is_visible(".profile-bar.is-nudge") == any(k not in held for k in now), (held, now)
    page.evaluate("localStorage.setItem('amble.nudge.local', JSON.stringify(AmbleStamps.held().slice(1)))")   # one stamp is new since
    page.reload()
    page.wait_for_selector(".profile-bar.is-nudge")


def t_sign_out_confirm_on_the_profile_bar_clears_this_device(site, catalog):
    m = catalog["missions"][6]
    page = site.open(f"/missions/{m['id']}/")
    key = give_profile(site, page)
    mark(page)
    page.evaluate("""() => { localStorage.setItem('amble.zip', '97201');
      localStorage.setItem('amble.votes', JSON.stringify([{ pub: 'Vtestvote0000003', name: 'Picnic', role: 'voter' }]));
      localStorage.setItem('amble.voter', 'v'.repeat(22));
      localStorage.setItem('amble.submissions', JSON.stringify([{ ref: 'x1' }])); }""")
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-saved:has-text('Saved to your profile')")
    page.click(".me-bar-out")
    chips = page.locator(".me-out-confirm .me-forget li").all_inner_texts()
    assert chips[0] == "1 mission done" and "Your list of votes" in chips and "Your ZIP code" in chips and "Forms you've sent" in chips, chips
    page.click(".me-out-yes")
    page.wait_for_selector(".me-welcome")
    assert page.evaluate("document.activeElement.id") == "me-welcome-title"
    assert "Signed out" in page.inner_text(".me-welcome .form-status")
    left = page.evaluate("['amble.profile', 'amble.zip', 'amble.votes', 'amble.voter', 'amble.submissions'].map(k => localStorage.getItem(k))")
    assert left == [None] * 5, left
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 0
    assert key in site.intake.profiles and site.intake.profiles[key]["done"], "the profile, and what it holds, stay on the server"


def t_without_a_profile_delete_whats_on_this_device(site, catalog):
    m = catalog["missions"][7]
    page = site.open(f"/missions/{m['id']}/")
    page.evaluate("localStorage.setItem('amble.profile.declined', new Date().toISOString())")
    mark(page)
    page.evaluate("localStorage.setItem('amble.zip', '97201')")
    page.goto(site.base + "/me/settings/")
    assert page.locator(".me-sign-out, .me-bar-out").count() == 0 and "Sign out" not in page.inner_text(".me-app"), "no Sign out without a profile"
    assert page.inner_text("#me-remove-title") == "Delete what's on this device"
    page.click(".me-delete-open")
    assert page.is_visible(".me-delete-steps") and "Back up first" in page.inner_text(".me-delete-steps")
    assert "still count for your friends" in page.inner_text(".me-delete-local")
    assert "Your ZIP code" in page.locator(".me-delete-local .me-forget li").all_inner_texts()
    page.click(".me-delete-cancel")
    assert page.is_hidden(".me-delete-steps") and page.evaluate("document.activeElement.classList.contains('me-delete-open')")
    page.click(".me-delete-open")
    with page.expect_download() as saved:
        page.click('.me-delete-local button:has-text("Download a backup file")')
    assert saved.value.suggested_filename.startswith("amblebee-missions-")
    page.click(".me-delete-yes")
    assert "Tick the box first" in page.inner_text(".me-delete-local .form-status") and page.evaluate("document.activeElement.id") == "me-delete-ok"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 1, "nothing goes before the tick"
    page.check("#me-delete-ok")
    page.click(".me-delete-yes")
    page.wait_for_selector("text=Everything AmbleBee kept on this device is deleted")
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 0
    assert page.evaluate("localStorage.getItem('amble.zip')") is None


def t_add_to_calendar_in_the_popup(site, catalog):
    m = plan_mission(catalog)
    page = site.home()
    page.goto(site.base + "/#mission=" + m["full_id"].replace("/", "%2F") + "&from=page")
    page.wait_for_selector("#reveal-title")
    page.click(".ticket .plan-btn")
    page.wait_for_selector("#plan-dialog[open]")
    assert m["name"] in page.inner_text("#plan-dialog .gift-mission")
    page.keyboard.press("Escape")
    phone = site.open(f"/missions/{m['id']}/", PHONE)
    b = phone.locator(".ticket .plan-btn").bounding_box()
    assert b["width"] > 300, "a full-width row on phones"


def t_21_plus_badge_only_on_alcohol_missions(site, catalog):
    """min_age (Global Guidelines rule 1.6): a 21+ badge and the sober-ride note on the popup and the mission's page."""
    age = next(m for m in catalog["missions"] if m.get("min_age"))
    plain = next(m for m in catalog["missions"] if not m.get("min_age"))
    page = site.home()
    for m, want in ((age, True), (plain, False)):
        page.goto(site.base + "/#mission=" + m["full_id"].replace("/", "%2F") + "&from=page")
        page.wait_for_selector("#reveal-title")
        page.wait_for_function("t => document.querySelector('#reveal-title').textContent.includes(t)", arg=m["name"])
        badge = page.locator(".ticket .tags li.age")
        if want:
            assert badge.inner_text().strip() == f"{age['min_age']}+", "the popup shows 21+"
            assert "sober ride" in page.inner_text(".ticket .age-note")
        else:
            assert badge.count() == 0 and page.locator(".ticket .age-note").count() == 0, "no badge without min_age"
        mp = site.open(f"/missions/{m['id']}/")
        if want:
            assert mp.inner_text(".ticket .tags li.age").strip() == f"{age['min_age']}+", "the mission page shows 21+"
            assert "sober ride" in mp.inner_text(".ticket .notes")
            assert "21+" in mp.get_attribute('meta[name="description"]', "content")
        else:
            assert mp.locator(".ticket .tags li.age").count() == 0


# ---------- profiles and messages (docs/systems/profiles.md) ----------

def t_no_email_needs_i_understand(site, catalog):
    page = site.open(f"/missions/{catalog['missions'][3]['id']}/")
    page.click(".done-mark")
    page.click(".profile-dlg .profile-start")
    page.fill("#profile-name", "Max")
    page.click(".profile-dlg .profile-continue")
    page.wait_for_selector(".profile-caution", state="visible")
    assert "gone for good" in page.inner_text(".profile-caution")
    assert page.is_disabled(".profile-without"), "Continue without an email waits for I understand"
    page.click(".profile-add-email")
    assert page.locator(".profile-caution").is_hidden() and page.evaluate("document.activeElement.id") == "profile-email"
    page.click(".profile-dlg .profile-continue")
    assert not page.is_checked("#profile-understand"), "the tick isn't remembered"
    page.check("#profile-understand")
    page.click(".profile-without")
    page.wait_for_selector("#profile-link")
    assert "only way back in" in page.inner_text(".profile-dlg")
    made = [d for p_, d in site.intake.posts if p_ == "/profile"][-1]
    assert made["email"] == ""
    key = page.input_value("#profile-link").split("#", 1)[1]
    page.click(".profile-dlg .btn.primary")
    page.wait_for_function("() => !JSON.parse(localStorage.getItem('amble.done')).prefs_dirty")
    assert (site.intake.profiles[key]["prefs"] or {}).get("settings", {}).get("display_name") == "Max", "the display name goes to the profile"


def t_pin_on_a_new_device(site, catalog):
    key = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(22))
    m = catalog["missions"][2]
    site.intake.profiles[key] = {"done": {"r1": {"rid": "r1aaaa", "mission": m["full_id"], "slug": m["id"],
                                               "name": "A mission", "done_at": "2026-11-01T12:00:00Z", "snapshot": {}, "as_date": False,
                                               "rating": None, "note": "", "updated_at": "2026-11-01T12:00:00Z"}},
                                 "removed": [], "prefs": None, "email": True, "vault": {"wk": None, "we": None, "salt": None},
                                 "pin": "482913", "devices": set()}
    page = site.open("/me/#" + key)
    page.wait_for_selector(".profile-bar .me-pin-open")
    assert page.locator(".me-list li").count() == 0, "nothing comes in before the PIN"
    page.fill("#me-pin-open", "111222")
    page.click(".me-pin-open button[type=submit]")
    page.wait_for_selector(".pin-error:has-text('not the right PIN')")
    page.fill("#me-pin-open", "482913")
    page.click(".me-pin-open button[type=submit]")
    page.wait_for_selector(".profile-bar.is-saved")
    page.wait_for_selector(".me-list li")
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.profile')).device"), "this device keeps its token"


def t_settings_pin_and_devices(site, catalog):
    page = site.open("/me/settings/")
    key = give_profile(site, page)
    page.wait_for_selector(".me-pin-add")
    page.wait_for_function("() => !!JSON.parse(localStorage.getItem('amble.profile')).device")
    page.click(".me-pin-add")
    page.fill("#me-pin-new", "1234")
    page.fill("#me-pin-again", "1234")
    assert page.locator(".pin-four").is_visible(), "4 digits: 6 is safer"
    page.click(".me-pin-form button[type=submit]")
    page.wait_for_selector(".me-security .form-status.bad:has-text('too easy')")
    page.fill("#me-pin-new", "5823")
    page.fill("#me-pin-again", "5832")
    page.click(".me-pin-form button[type=submit]")
    page.wait_for_selector(".me-security .form-status.bad:has-text(\"don't match\")")
    page.fill("#me-pin-again", "5823")
    page.click(".me-pin-form button[type=submit]")
    page.wait_for_selector(".me-security .form-status.bad:has-text('I understand')")   # no recovery email: the caution first
    page.check("#me-pin-understand")
    page.click(".me-pin-form button[type=submit]")
    page.wait_for_selector(".me-pin-change")
    assert site.intake.profiles[key]["pin"] == "5823"
    site.intake.profiles[key]["devices"].add("o" * 22)
    page.click(".me-devices-show")
    page.wait_for_selector(".device-list li")
    assert page.locator(".device-list li").count() == 2 and "This device" in page.inner_text(".device-list")
    page.click(".me-signout-others")
    page.wait_for_function("() => document.querySelectorAll('.device-list li').length === 1")
    assert len(site.intake.profiles[key]["devices"]) == 1


def t_messages_red_dot_and_reply(site, catalog):
    page = site.open("/me/")
    key = give_profile(site, page)
    now = datetime.now(timezone.utc)
    site.intake.profiles[key]["messages"] = {
        "c7": {"ref": "c7", "kind": "contact", "label": "Message", "title": "Winter pack?", "first_line": "Is there a winter pack?",
               "status": "Waiting on you", "created_at": (now - timedelta(days=2)).isoformat(), "last_at": now.isoformat(), "unread": True,
               "closed": False, "closed_at": None, "leaves_at": None,
               "thread": [{"who": "them", "at": (now - timedelta(days=2)).isoformat(), "body": "Is there a winter pack?"},
                          {"who": "us", "at": now.isoformat(), "body": "Not yet, but soon!"}]},
        "s3": {"ref": "s3", "kind": "idea", "label": "Suggestion", "title": "Lava caves", "first_line": "Great in winter",
               "status": "Declined", "created_at": (now - timedelta(days=100)).isoformat(), "last_at": (now - timedelta(days=85)).isoformat(),
               "unread": False, "closed": True, "closed_at": (now - timedelta(days=85)).isoformat(), "leaves_at": (now + timedelta(days=5)).isoformat(),
               "thread": [{"who": "them", "at": (now - timedelta(days=100)).isoformat(), "body": "Great in winter"}]}}
    page.evaluate("() => { const p = JSON.parse(localStorage.getItem('amble.profile')); p.last = 0; localStorage.setItem('amble.profile', JSON.stringify(p)); }")
    page.reload()
    page.wait_for_selector(".top .nav-profile .nav-dot.is-reply", state="visible")
    assert "1 new reply" in page.inner_text(".top .nav-profile .sr")
    assert page.locator(".top .nav-profile").get_attribute("aria-haspopup") is None, "the button is a plain link now"
    page.wait_for_selector(".me-tab[data-tab='messages'] .me-tab-dot.is-reply", state="visible")   # the same dot on the tab
    page.click(".me-tab[data-tab='messages']")
    page.wait_for_selector(".msg-list li")
    assert page.locator(".msg-list li").count() == 2 and "is-unread" in page.get_attribute(".msg-list li >> nth=0", "class")
    closed = page.inner_text(".msg-list li.is-closed")
    assert "removed in 5 days" in closed and page.locator(".msg-list li.is-closed .msg-countdown.is-soon").count() == 1, closed
    page.click(".msg-list a[href='#c7']")
    page.wait_for_selector(".msg-thread li >> nth=1")
    assert "AmbleBee" in page.inner_text(".msg-thread .msg-us") and "Not yet, but soon!" in page.inner_text(".msg-thread")
    page.fill("#msg-reply", "Thanks!")
    page.click(".msg-reply button[type=submit]")
    page.wait_for_function("() => document.querySelectorAll('.msg-thread li').length === 3")
    page.click(".msg-back a")
    page.wait_for_selector(".msg-list li")
    page.wait_for_selector(".top .nav-profile .nav-dot.is-reply", state="hidden")
    page.click(".msg-list a[href='#s3']")
    page.wait_for_selector(".msg-about")
    assert "removed from Messages" in page.inner_text(".msg-about") and page.locator("#msg-reply").count() == 0
    assert "Start a new message" in page.inner_text(".messages-app")


def t_display_name_fills_in_the_forms(site, catalog):
    page = site.open("/contact/")
    give_profile(site, page)
    # let the new profile's first sync (and its notes key) finish: a reload mid-request is reported by WebKit as an
    # "access control" error, which isn't one
    page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.last > 0 && p.dk; }")
    page.evaluate("AmbleDone.setSettings({ display_name: 'Max' })")
    page.wait_for_function("() => !JSON.parse(localStorage.getItem('amble.done')).prefs_dirty")
    page.reload()
    page.wait_for_selector(".intake-form", state="visible")
    assert page.input_value("#contact-name") == "Max", "the display name fills in the contact name"
    assert "Filled in from your profile" in page.inner_text(".intake-form")
    page.goto(site.base + "/suggest/idea/")
    page.wait_for_selector(".intake-form", state="visible")
    assert page.input_value(".intake-form input[name=name]") == "Max", "and the suggestion form's"


def t_forms_sign_in_box_and_link(site, catalog):
    page = site.open("/contact/")
    page.wait_for_selector(".intake-form", state="visible")
    assert page.locator(".signin-box").is_visible(), "no profile: the sign-in box"
    page.click(".signin-skip")
    assert page.locator(".signin-box").count() == 0, "Continue without hides it"
    rep = site.open("/report/")
    rep.wait_for_selector(".intake-form", state="visible")
    assert rep.locator(".signin-box").count() == 0, "reports stay one tap away"
    key = give_profile(site, page)
    page.wait_for_selector(".intake-form", state="visible")
    assert page.locator(".signin-box").count() == 0 and "Linked to your profile" in page.inner_text(".signed-in-line")
    page.fill("#contact-name", "Max")
    page.fill("#contact-email", "max@example.com")
    page.fill("#contact-subject", "Hello")
    page.fill("#contact-message", "Is there a winter pack?")
    page.wait_for_timeout(1200)                                   # the bot check wants a person-sized pause
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-done", state="visible")
    sent = [h for p_, h in site.intake.headers if p_ == "/contact"][-1]
    assert sent.get("authorization") == "Profile " + key and sent.get("x-amble-device"), sent
