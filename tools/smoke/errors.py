"""Browser tests: the error handling audit follow-ups: what the ZIP and vote date boxes say, failed sends, retries kept
once, late errors announced, and profile sync failures and retries (site/js/intake.js, profile.js, votes.js).

Run just these: SMOKE_FILE=errors python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import re
from datetime import datetime, timedelta, timezone

from smoke.harness import DESKTOP, TIMEOUT_MS
from smoke.fake_intake import INTAKE
from smoke.helpers import give_profile, mark, set_place


# ---------- error handling audit follow-ups (WEB-4: WEB-9, WEB-10, WEB-34, WEB-36) ----------

def t_zip_box_says_us_and_foreign_cities_say_us_only(site, catalog):
    page = site.home()
    assert "(US)" in page.get_attribute("#zip-input", "placeholder")
    set_place(page, "London")                                    # London, OH / KY / AR…: the US towns, plus the note
    page.wait_for_selector("#zip-status:has-text('US-only for now')")
    assert "London, " in page.inner_text("#zip-status"), "the US Londons are still offered"
    set_place(page, "Portland")                                  # a US city: no note
    page.wait_for_function("!document.getElementById('zip-status').textContent.includes('Looking')")
    assert "US-only" not in page.inner_text("#zip-status")
    set_place(page, "Helsinki")                                  # no US town by that name
    page.wait_for_selector("#zip-status:has-text('in the US. Missions are US-only for now.')")
    pack = next(p for p in catalog["packs"] if p.get("count", 0) > 2 and p["id"] != "anywhere")
    page = site.open(f"/packs/{pack['id']}/")
    page.wait_for_selector(".pf-place")
    assert "(US)" in page.get_attribute(".pf-place", "placeholder")
    page.fill(".pf-place", "Paris")
    page.press(".pf-place", "Enter")
    page.wait_for_selector(".pf-place-msg:has-text('US-only for now')")


def t_vote_date_box_says_the_day(site, catalog):
    m1 = catalog["missions"][2]
    page = site.open(f"/missions/{m1['id']}/")
    give_profile(site, page)
    page.click(".plan-slot .vote-start")
    page.wait_for_selector(".vote-builder")
    assert not page.is_visible("#v-day-said"), "nothing said before a day is picked"
    year = datetime.now().year + 1                               # next year: the year is shown
    page.fill("#v-day", f"{year}-11-28")
    page.dispatch_event("#v-day", "input")
    said = datetime(year, 11, 28).strftime("%A, %b %-d, ") + str(year)
    page.wait_for_selector(f"#v-day-said:has-text('{said}')")
    assert "passed" not in page.inner_text("#v-day-said")
    assert page.get_attribute("#v-day", "aria-describedby") == "v-day-said"
    later = datetime.now() + timedelta(days=3)                   # this year: no year
    if later.year == datetime.now().year:
        page.fill("#v-day", later.strftime("%Y-%m-%d"))
        page.dispatch_event("#v-day", "input")
        page.wait_for_selector(f"#v-day-said:text-is('{later.strftime('%A, %b %-d')}')")
    past = datetime.now() - timedelta(days=2)                    # a day gone by gets a gentle warning
    page.fill("#v-day", past.strftime("%Y-%m-%d"))
    page.dispatch_event("#v-day", "input")
    page.wait_for_selector("#v-day-said.vote-day-past:has-text('already passed')")


def t_failed_sends_say_what_happened(site, catalog):
    site.intake.mode = "raw429"                                  # a busy proxy, not the intake's own JSON
    page = site.open("/contact/")
    page.wait_for_selector(".intake-form", state="visible")
    for sel, text in (("#contact-name", "Riley"), ("#contact-email", "riley@example.com"), ("#contact-subject", "Hello"),
                      ("#contact-message", "Just saying hi.")):
        page.fill(sel, text)
    page.wait_for_timeout(1200)
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".form-status.bad:has-text('getting a lot right now')")
    assert "Bad Gateway" not in page.inner_text(".intake-form") and page.input_value("#contact-message") == "Just saying hi."
    site.intake.mode = "raw502"
    page = site.open("/suggest/idea/")
    page.wait_for_selector(".intake-form", state="visible")
    page.fill("#idea-title", "Tide pools")
    page.fill("#idea-body", "Go at low tide and find three different sea stars.")
    page.wait_for_timeout(1200)
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".form-status.bad:has-text('hit a snag')")
    status = page.inner_text(".form-status.bad:has-text('hit a snag')")   # (the sign-in box has its own, empty, error line)
    assert "Everything you typed is still here" in status and "Bad Gateway" not in status and "100.64" not in status, status
    assert page.get_attribute(".form-status.bad:has-text('hit a snag') a", "href").startswith("https://forms.gle/"), "a 5xx offers the backup form"
    assert not page.is_visible(".intake-done"), "never a thank-you for a failed send"
    site.intake.mode = "up"


def t_a_retry_after_a_lost_answer_is_kept_once(site, catalog):
    """WEB-35: a send that arrived but whose answer was lost, sent again unchanged, carries the same request ID, so the
    intake keeps one copy and the page says so. Changing the words makes it a new send."""
    site.intake.mode = "lost"
    page = site.open("/contact/")
    page.wait_for_selector(".intake-form", state="visible")
    for sel, text in (("#contact-name", "Riley"), ("#contact-email", "riley@example.com"), ("#contact-subject", "Hello"),
                      ("#contact-message", "Just saying hi.")):
        page.fill(sel, text)
    page.wait_for_timeout(1200)
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".form-status.bad:has-text(\"couldn't reach\")")
    first = site.intake.posts[-1][1]["request_id"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{16,64}", first), first
    site.intake.mode = "up"
    page.click(".intake-form button[type=submit]")             # Send again, nothing changed
    page.wait_for_selector(".intake-done", state="visible")
    assert site.intake.posts[-1][1]["request_id"] == first, "the same send keeps its ID"
    note = page.inner_text(".intake-done .repeat-note")
    assert "already reached us" in note and "email we sent" in note, note
    assert page.locator(".intake-done .link-box").count() == 0
    assert page.evaluate("sessionStorage.getItem('amble.rid.contact')") is None, "the ID is let go once it's through"

    site.intake.mode = "lost"
    page = site.open("/suggest/idea/")
    page.wait_for_selector(".intake-form", state="visible")
    page.fill("#idea-title", "Tide pools")
    page.fill("#idea-body", "Go at low tide and find three different sea stars.")
    page.wait_for_timeout(1200)
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".form-status.bad:has-text(\"couldn't reach\")")
    first = site.intake.posts[-1][1]["request_id"]
    page.reload()                                                # the draft comes back, and so does its ID
    page.wait_for_selector(".intake-form", state="visible")
    page.fill("#idea-title", "Tide pools")
    page.fill("#idea-body", "Go at low tide and find four different sea stars.")   # changed: a new send
    site.intake.mode = "up"
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-done .link-box")
    assert site.intake.posts[-1][1]["request_id"] != first, "changed words get a new ID"
    assert page.locator(".intake-done .repeat-note").count() == 0


def t_retried_feedback_and_replies_are_kept_once(site, catalog):
    """WEB-39: like the forms (WEB-35), mission feedback, a status-page reply and a Messages reply that arrived but whose
    answer was lost carry the same request ID when sent again, so Intake keeps one copy and the page goes on as if the
    first answer had come back."""
    # mission feedback: the repeat gets the first ref back, so the permission question still works
    mission = catalog["missions"][2]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    page.click('[data-rate="up"]')
    page.fill(".done-fb textarea", "The view at sunset was perfect.")
    before = len(site.intake.feedback)                     # (other tests send feedback too)
    site.intake.mode = "lost"
    page.click(".done-fb-send")
    page.wait_for_selector(".done-fb .form-status.bad")
    assert len(site.intake.feedback) == before + 1, "it arrived, only the answer was lost"
    site.intake.mode = "up"
    page.click(".done-fb-send")
    page.wait_for_selector(".done-fb-yes")
    assert len(site.intake.feedback) == before + 1, "the retry isn't a second copy"
    page.click(".done-fb-yes")
    page.wait_for_selector(".done-fb-thanks")
    assert site.intake.feedback[-1]["consent"] == "yes", "the permission answer reaches the one copy"
    assert not [k for k in page.evaluate("Object.keys(sessionStorage)") if k.startswith("amble.rid.feedback")], "the ID is let go"

    # a reply on the status page
    page = site.open("/status/#msg123")
    page.wait_for_selector(".status-thread")
    before = len(site.intake.thread)
    page.fill("#status-answer", "See you there.")
    site.intake.mode = "lost"
    page.click(".status-answer button[type=submit]")
    page.wait_for_selector(".status-answer .form-status.bad")
    first = site.intake.posts[-1][1]["request_id"]
    site.intake.mode = "up"
    page.click(".status-answer button[type=submit]")
    page.wait_for_selector(".status-thanks")
    assert site.intake.posts[-1][1]["request_id"] == first, "the same reply keeps its ID"
    assert len(site.intake.thread) == before + 1, "and is kept once"

    # a reply in Messages
    page = site.open("/me/")
    key = give_profile(site, page)
    now = datetime.now(timezone.utc).isoformat()
    site.intake.profiles[key]["messages"] = {
        "c9": {"ref": "c9", "kind": "contact", "label": "Message", "title": "Dogs?", "first_line": "Are dogs allowed?",
               "status": "Waiting on you", "created_at": now, "last_at": now, "unread": False, "closed": False,
               "closed_at": None, "leaves_at": None, "thread": [{"who": "them", "at": now, "body": "Are dogs allowed?"},
                                                                {"who": "us", "at": now, "body": "On a leash, yes."}]}}
    page.goto(site.base + "/me/messages/#c9")              # same browser, so the profile comes along
    page.wait_for_selector("#msg-reply")
    page.fill("#msg-reply", "Great, thank you!")
    site.intake.mode = "lost"
    page.click(".msg-reply button[type=submit]")
    page.wait_for_function("() => !document.querySelector('.msg-reply button[type=submit]').disabled")
    site.intake.mode = "up"
    page.click(".msg-reply button[type=submit]")
    page.wait_for_function("() => document.querySelectorAll('.msg-thread li').length >= 3")
    bodies = [m["body"] for m in site.intake.profiles[key]["messages"]["c9"]["thread"]]
    assert bodies.count("Great, thank you!") == 1, bodies


def t_late_errors_are_announced(site, catalog):
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    ctx.route("**/catalog.json*", lambda route: route.fulfill(status=500, body=""))
    page = ctx.new_page()
    page.set_default_timeout(TIMEOUT_MS)
    page.goto(site.base + "/")
    page.wait_for_selector("#ticket-slot [role=alert]:has-text(\"The missions didn't load\")")
    ctx.close()
    site.intake.mode = "down"
    page = site.open("/contact/")
    page.wait_for_selector(".intake-down[role=alert]", state="visible")
    page = site.open("/suggest/idea/")
    page.wait_for_selector(".intake-backup[role=alert]", state="visible")
    page = site.open("/fieldnotes/not-a-post-here/")
    page.wait_for_selector("h1:has-text(\"This post\")")
    assert page.evaluate("document.activeElement && document.activeElement.tagName") == "H1", "focus moves to the message"
    site.intake.mode = "up"


def t_profile_never_says_saved_when_the_sync_failed(site, catalog):
    """WEB-33: with the intake down, nothing claims "Saved to your profile" and the bar offers Try now; once it's back,
    Try now gets through and the same lines say so."""
    mission = catalog["missions"][3]
    page = site.open(f"/missions/{mission['id']}/")
    key = give_profile(site, page)
    site.intake.mode = "down"
    mark(page)
    hint = page.locator(".done-box .saved-where")
    page.wait_for_function("() => document.querySelector('.done-box .saved-where').textContent.includes('on this device')", timeout=15000)
    assert "Saved to your profile" not in hint.inner_text() and "back online" in hint.inner_text()
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-local:has-text('Not synced yet')", timeout=15000)
    bar = page.inner_text(".profile-bar")
    assert "Saved to your profile" not in bar and "✓" not in bar, bar
    page.goto(site.base + "/me/plans/")
    page.wait_for_selector(".plans-app .saved-where")
    page.wait_for_function("() => !document.querySelector('.plans-app .saved-where').textContent.includes('Saved to your profile')")
    page.goto(site.base + "/me/")                                # still down: the bar offers Try now
    page.wait_for_selector(".profile-bar.is-local:has-text('Not synced yet')", timeout=15000)
    assert "keep trying" in page.inner_text(".profile-bar")
    page.click(".profile-bar .try-now")                          # down still: it fails again, and focus comes back
    page.wait_for_function("() => document.activeElement && document.activeElement.matches('.profile-bar .try-now')", timeout=15000)
    site.intake.mode = "up"                                      # back online: Try now gets through, without a reload
    page.click(".profile-bar .try-now")
    page.wait_for_selector(".profile-bar.is-saved:has-text('Saved to your profile')", timeout=15000)
    assert not page.locator(".profile-bar .try-now").count(), "no Try now once it's saved"
    assert mission["full_id"] in [c["mission"] for c in site.intake.profiles[key]["done"].values()], "the waiting mission arrived"


def t_profile_retries_a_failed_sync_on_a_widening_schedule(site, catalog):
    """WEB-33: after a failed sync the profile tries again at about 1, 2, 4, 8, 15, then every 30 minutes (failed Try now
    clicks don't push that back), and the bar switches to saved on its own once a retry gets through."""
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    ctx.route(INTAKE + "/**", site.intake.handle)
    ctx.add_init_script("try { localStorage.setItem('amble.asked', '1') } catch (e) {}")
    page = ctx.new_page()
    page.set_default_timeout(TIMEOUT_MS)
    page.clock.install()
    # counted in the page, since Playwright's request events can arrive after the clock has moved on
    page.add_init_script("""(() => { window.__syncs = 0; const f = window.fetch;
      window.fetch = function (u) { if (String(u).endsWith('/profile/sync')) window.__syncs++; return f.apply(this, arguments); }; })()""")
    tries = lambda: page.evaluate("window.__syncs")
    mission = catalog["missions"][5]
    page.goto(site.base + f"/missions/{mission['id']}/")
    key = give_profile(site, page)
    site.intake.mode = "down"
    mark(page)
    page.clock.run_for(3000)                                     # the sync after Mark done fails
    page.wait_for_function("() => document.querySelector('.done-box .saved-where').textContent.includes('on this device')")
    for _ in range(4):                                           # someone keeps pressing Try now while it's down
        page.evaluate("AmbleProfile.sync(true)")
    n = tries()
    page.clock.run_for(10 * 60_000)                              # still ~1, ~3 and ~7 minutes in: the clicks didn't push it back
    assert tries() - n == 3, f"{tries() - n} tries in 10 minutes"
    n = tries()
    page.clock.run_for(60 * 60_000)                              # the next hour: ~15, then every ~30 minutes
    assert 2 <= tries() - n <= 3, f"{tries() - n} tries in the next hour: twice an hour at most once it settles"
    site.intake.mode = "up"                                      # back online: the next retry gets through
    # move page time forward until a retry is on its way, then stop the clock while it gets its answer (its own 15-second
    # time limit runs on the same fake clock). Asks the page, not request events, since those can arrive late.
    for _ in range(40 * 6):
        page.clock.run_for(10_000)
        if page.evaluate("AmbleProfile.state().syncing || !AmbleProfile.state().error"):
            break
    page.wait_for_function("() => document.querySelector('.done-box .saved-where').textContent.includes('Saved to your profile')")
    assert "Saved to your profile" in page.inner_text(".done-box .saved-where"), "the bar and hints switch on their own"
    assert mission["full_id"] in [c["mission"] for c in site.intake.profiles[key]["done"].values()]
    n = tries()
    page.clock.run_for(90 * 60_000)
    assert tries() == n, "once it's saved, the retries stop"
    ctx.close()
