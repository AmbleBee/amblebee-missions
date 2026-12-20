"""Browser tests: Suggest, the mission builder, Report, Contact and the Status page, against the stand-in Intake
(site/js/intake.js, site/js/builder.js).

Run just these: SMOKE_FILE=forms python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import json
import re

from smoke.harness import PHONE


def t_suggest_page_offers_both_ways(site, catalog):
    # old /suggest/ links land on Contribute. A plain page: the instant redirect cuts off the font downloads,
    # which Firefox reports as errors, so the redirect is checked without collecting page errors
    old = site.browser.new_page()
    old.goto(site.base + "/suggest/")
    old.wait_for_url(re.compile(r".*/contribute/#suggest$"))
    old.close()
    page = site.open("/contribute/")
    assert page.locator(".suggest-paths a[href='/suggest/idea/']").count() == 1
    assert page.locator(".suggest-paths a[href='/suggest/mission/']").count() == 1
    text = page.inner_text(".suggest-paths")
    assert "takes us longer" in text and "Helps us most" in text and "goes live sooner" in text, "each way says what it means for us"


def t_suggest_form_sends_and_keeps_the_status_link(site, catalog):
    page = site.open("/suggest/idea/")
    page.wait_for_selector(".intake-form", state="visible")
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-form .err")
    assert page.get_attribute("#idea-title", "aria-invalid") == "true", "a missing title is pointed out"
    page.fill("#idea-title", "Tide pools at Haystack Rock")
    page.fill("#idea-body", "Go at low tide and find three different sea stars.")
    assert "first name and last initial" in page.inner_text("#idea-name-hint").lower()
    page.fill("#idea-name", "sam rivera")
    page.check("input[name=credit]")
    assert page.input_value("#idea-name") == "Sam R.", "a full name is shortened to a first name and last initial"
    page.fill("#idea-email", "sam@example.com")
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-done .link-box")
    note = page.inner_text(".intake-done .spam-note")
    assert "sam@example.com" in note and "spam folder" in note, "the thank-you says where the email went"
    assert page.input_value(".intake-done .link-box") == "https://amblebee.com/status/#tok123"
    path, sent = site.intake.posts[-1]
    assert path == "/submit/idea" and sent["credit"] is True and sent["website"] == "" and sent["elapsed_ms"] > 0
    assert sent["name"] == "Sam R."
    page.reload()
    page.wait_for_selector(".intake-mine li a")
    assert page.inner_text(".intake-mine li a") == "Tide pools at Haystack Rock", "the link is kept under Your submissions"
    card = page.evaluate("(() => { const s = getComputedStyle(document.querySelector('.intake-mine')); return [s.boxShadow, s.paddingLeft]; })()")
    assert card[0] != "none" and card[1] != "0px", "Your submissions sits in a card"
    assert page.input_value("#idea-title") == "", "a sent suggestion doesn't come back as a draft"


def t_builder_walks_through_and_sends(site, catalog):
    page = site.open("/suggest/mission/", PHONE)
    page.wait_for_selector(".builder-panel h2")
    assert not page.locator(".builder-back").is_visible(), "no Back on the first step"
    page.click(".builder-next")                                        # nothing filled in: it says what's missing
    page.wait_for_selector(".builder-panel .err")
    named = page.evaluate("""() => { const g = document.getElementById('b-mode'), l = document.getElementById(g.getAttribute('aria-labelledby'));
      return [g.getAttribute('role'), l && l.textContent, g.getAttribute('aria-describedby')]; }""")
    assert named == ["radiogroup", "Date or adventure?", "err-mode"], f"the choice group is named and points at its error: {named}"
    page.select_option("#b-pack", "oregon")
    page.fill("#b-name", "Tide Pools at Haystack Rock")
    page.focus("#b-mode input[value=adventure]")
    page.keyboard.press("Space")                                       # from the keyboard: Who else appears, focus stays put
    page.wait_for_selector("#b-who")
    assert page.evaluate("document.activeElement.matches('#b-mode input[value=adventure]')"), "focus stays on the choice just made"
    page.click("#b-mode label:has-text('Date or adventure')")
    page.click("#b-who label:has-text('kids')")
    page.click(".builder-next")
    page.wait_for_selector("#b-place_name")                             # Oregon needs a place
    page.click(".builder-next")
    page.wait_for_selector(".field[data-field=place_name] .err")
    page.fill("#b-place_name", "Haystack Rock")
    page.fill("#b-coords", "45.88456, -123.96875")
    assert "Right-click" in page.inner_text(".field[data-field=coords] .tip"), "each field has its tip"
    page.click(".builder-next")
    page.wait_for_selector("#b-short")
    page.fill("#b-short", "Find three kinds of sea stars at low tide.")
    page.fill("#b-description", "Go at low tide, hold hands and find three kinds of sea stars.")
    page.fill("#b-for_kids", "Find a crab hiding in the rocks!")
    page.fill("#b-kids_steps", "Something orange")
    page.click(".builder-next")
    page.wait_for_selector(".field[data-field=description] .err")      # couple words on a mission kids can come on
    page.fill("#b-description", "Go at low tide and find three kinds of sea stars, then photograph the biggest one with the rock behind it.")
    page.click(".builder-next")
    page.wait_for_selector("#b-duration")
    page.focus("#b-gear-items input[value=headlamps]")
    page.keyboard.press("Space")
    page.wait_for_selector(".gear-row select")
    assert page.evaluate("document.activeElement.matches('#b-gear-items input[value=headlamps]:checked')"), "ticking gear keeps focus"
    page.select_option(".gear-row select", "on-site")
    page.click(".builder-next")
    page.wait_for_selector("#b-themes")
    page.click("#b-themes label:has-text('Beaches & coast')")
    page.click("#b-themes label:has-text('Wine, beer & cocktails')")
    page.click(".builder-next")
    page.wait_for_selector(".field[data-field=themes] .err")           # no drinks when kids can come
    page.click("#b-themes label:has-text('Wine, beer & cocktails')")
    page.click(".builder-next")
    page.wait_for_selector("#b-about")
    page.reload()                                                       # answers survive a reload, on the same step
    page.wait_for_selector("#b-about")
    page.click(".builder-next")
    page.fill("#b-email", "sam@example.com")
    page.click(".builder-next")
    page.wait_for_selector(".review-part")
    review = page.inner_text(".builder-panel")
    assert "Haystack Rock" in review and "headlamps" in review and "spam folder" in review
    page.click(".builder-next")                                         # Send my mission
    page.wait_for_selector(".intake-done .link-box")
    path, sent = site.intake.posts[-1]
    m = sent["mission"]
    assert path == "/submit/mission" and m["pack"] == "oregon" and m["who"] == ["kids"] and m["gear"] == [{"item": "headlamps", "rent": "on-site"}]
    assert m["themes"] == ["beach"] and m["season"] == "any" and m["place"]["coords"] == "45.88456, -123.96875" and sent["email"] == "sam@example.com"
    assert "spam folder" in page.inner_text(".intake-done .spam-note")
    page.goto(site.base + "/suggest/mission/")
    page.wait_for_selector(".builder-panel h2")
    assert page.input_value("#b-name") == "", "a sent mission doesn't come back as a draft"


def t_report_from_a_mission_fills_it_in(site, catalog):
    mission = catalog["missions"][0]
    page = site.open(f"/missions/{mission['id']}/")
    page.click(".report a")
    page.wait_for_selector(".intake-form", state="visible")
    assert mission["name"] in page.inner_text(".report-about"), "the report names its mission"
    page.fill("#report-body", "The parking lot is closed for the winter.")
    page.check("input[name=follow]")
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-done .link-box")
    path, sent = site.intake.posts[-1]
    assert path == "/report" and sent["mission_id"] == mission["id"] and sent["follow"] is True
    ticket = site.home()
    ticket.click("#roll-btn")
    ticket.wait_for_selector("#reveal-title")
    href = ticket.get_attribute("#reveal .report a", "href")
    assert href.startswith("/report/?id="), "a picked mission links to the report page too"


def t_contact_form_sends_and_keeps_a_draft(site, catalog):
    page = site.open("/contact/")
    page.wait_for_selector(".intake-form", state="visible")
    page.fill("#contact-name", "Riley")
    page.fill("#contact-message", "Any plans for a Montana pack?")
    page.reload()                                                     # typing survives a reload
    page.wait_for_selector(".intake-form", state="visible")
    assert page.input_value("#contact-message") == "Any plans for a Montana pack?"
    page.fill("#contact-email", "riley@example.com")
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector("#contact-subject[aria-invalid=true], .form-status.bad")   # the subject is required
    page.fill("#contact-subject", "A Montana pack?")
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-done h2")
    assert "token" not in json.dumps(site.intake.posts[-1][1])
    assert page.input_value(".intake-done .link-box") == "https://amblebee.com/status/#msg123", "a private link to the conversation"
    assert "riley@example.com" in page.inner_text(".intake-done .spam-note") and "spam" in page.inner_text(".intake-done .spam-note")
    assert page.inner_text(".intake-mine li a") == "A Montana pack?" and "Message" in page.inner_text(".intake-mine li small")


def t_forms_say_when_the_mailbox_is_closed(site, catalog):
    site.intake.mode = "paused"                       # switched off on purpose: closed, and no backup
    for path in ("/suggest/idea/", "/suggest/mission/", "/report/", "/contact/"):
        page = site.open(path)
        page.wait_for_selector(".intake-down", state="visible")
        assert not page.is_visible(".intake-form, .builder-form") and not page.is_visible(".intake-backup"), f"{path} paused must stay closed"
    site.intake.mode = "down"                         # server unreachable: the Google Form backups
    for path in ("/suggest/idea/", "/suggest/mission/"):
        page = site.open(path)
        page.wait_for_selector(".intake-backup", state="visible")
        assert page.get_attribute(".backup-link", "href").startswith("https://forms.gle/"), path
    mission = catalog["missions"][0]
    page = site.open(f"/report/?id={mission['id']}&name={mission['name']}")
    page.wait_for_selector(".intake-backup", state="visible")
    href = page.get_attribute(".backup-link", "href")
    assert "docs.google.com/forms" in href and f"entry.872618061={mission['id']}" in href, "the backup report keeps the mission"
    page = site.open("/contact/")
    page.wait_for_selector(".intake-down", state="visible")   # contact has no Google Form: email instead
    site.intake.mode = "up"
    page = site.open("/suggest/idea/")
    page.wait_for_selector(".intake-form", state="visible")       # the health check has had its "up" answer
    site.intake.mode = "down"                                     # only now: switched any sooner, a late health check sees "down"
    page.fill("#idea-title", "Tide pools")
    page.fill("#idea-body", "Go at low tide and find three different sea stars.")
    page.click(".intake-form button[type=submit]")                # the server vanishes mid-send
    page.wait_for_selector(".form-status.bad a")
    assert "forms.gle" in page.get_attribute(".form-status.bad a", "href"), "a failed send offers the backup too"
    assert page.input_value("#idea-title") == "Tide pools", "and nothing typed is lost"
    site.intake.mode = "up"


def t_status_page_shows_where_it_is(site, catalog):
    page = site.open("/status/#tok123")
    page.wait_for_selector(".status-card")
    assert page.inner_text(".status-headline") == "In review"
    assert page.locator(".steps li.done").count() == 1 and page.locator(".steps li.now").count() == 1
    assert "Nov 12" in page.inner_text(".steps li.done") and "Nov 14" in page.inner_text(".steps li.now"), "each step reached shows its date"
    assert page.locator(".steps li:not(.done):not(.now) .step-date").count() == 0, "steps not reached yet have no date"
    assert "What's happened so far" in page.inner_text(".status-view") and page.locator(".status-history li").count() == 2
    assert "November 14, 2026" in page.inner_text(".status-history li:last-child")
    page = site.open("/status/#nope")
    page.wait_for_selector(".status-view h2")
    assert "couldn't find" in page.inner_text(".status-view h2")
    page = site.open("/status/")
    page.fill("#status-link", "https://amblebee.com/status/#tok123")
    page.click(".link-form button")
    page.wait_for_selector(".status-card")
    for path in ("/status/", "/report/"):
        assert site.open(path).locator('meta[name="robots"][content="noindex"]').count() == 1, f"{path} stays out of search"
    for path in ("/suggest/idea/", "/suggest/mission/"):
        assert site.open(path).locator('meta[name="robots"]').count() == 0, f"{path} can be found in search"


def t_status_page_shows_a_contact_conversation_and_takes_a_reply(site, catalog):
    page = site.open("/status/#msg123")
    page.wait_for_selector(".status-thread")
    assert page.inner_text(".status-headline") == "We wrote back"
    assert page.locator(".status-thread li").count() == 2 and page.locator(".status-thread li.us").count() == 1
    assert "Any favorite spots?" in page.inner_text(".status-thread li.us")
    hints = page.inner_text(".status-answer")
    assert "closes on December 13, 2026" in hints and "waiting to hear from you" in hints
    assert "not by email" in hints, "it says to reply here, not by email"
    page.fill("#status-answer", "Glacier, for sure.")
    page.click(".status-answer button[type=submit]")
    page.wait_for_selector(".status-thanks")
    assert site.intake.posts[-1][0] == "/status/msg123/reply" and site.intake.posts[-1][1]["message"] == "Glacier, for sure."
    assert re.fullmatch(r"[A-Za-z0-9_-]{16,64}", site.intake.posts[-1][1]["request_id"]), "a reply carries a request ID (WEB-39)"
    assert page.locator(".status-thread li").count() == 3 and "Glacier, for sure." in page.inner_text(".status-thread li:last-child")
    assert page.inner_text(".status-headline") == "Received"
    assert page.locator(".status-answer").count() == 1, "they can write again"
    del site.intake.thread[2:]


def t_a_contact_conversation_can_be_closed_from_the_page_or_an_email(site, catalog):
    site.intake.closed = False
    page = site.open("/status/#msg123")
    page.wait_for_selector(".status-close button")
    assert page.locator(".status-closeask").count() == 0, "no question unless the email's Close button was used"
    page.click(".status-close button")
    page.wait_for_function("() => document.querySelector('.status-headline') && document.querySelector('.status-headline').textContent === 'Closed'")
    assert site.intake.posts[-1][0] == "/status/msg123/close"
    assert "Closed. Thanks" in page.inner_text(".status-thanks")
    assert page.locator(".status-close").count() == 0 and page.locator(".status-answer").count() == 1, "closed, but they can still write"

    site.intake.closed = False   # the Close button in an email: the page asks first
    before = len(site.intake.posts)
    page = site.open("/status/#msg123&close")
    page.wait_for_selector(".status-closeask")
    assert len(site.intake.posts) == before and not site.intake.closed, "opening the link doesn't close anything by itself"
    assert page.locator(".status-thread li").count() == 2, "the conversation is there to read first"
    page.click(".status-closeask-actions button:has-text('Keep it open')")
    page.wait_for_selector(".status-close button")
    assert page.locator(".status-closeask").count() == 0 and not site.intake.closed
    assert page.evaluate("location.hash") == "#msg123", "the close request is dropped from the address"
    page = site.open("/status/#msg123&close")
    page.click(".status-closeask-actions button:has-text('Yes, close it')")
    page.wait_for_selector(".status-thanks")
    assert site.intake.closed and page.inner_text(".status-headline") == "Closed"
    assert page.evaluate("location.hash") == "#msg123"
    site.intake.closed = False


def t_status_page_asks_a_question_and_takes_the_answer(site, catalog):
    site.intake.answered = False
    page = site.open("/status/#ask123")
    page.wait_for_selector(".status-answer")
    assert page.inner_text(".status-headline") == "We have a question"
    assert page.inner_text(".status-question") == "Which bridge do you start at?"
    assert page.locator(".steps li.now").count() == 1 and page.inner_text(".steps li.now").startswith("working"), \
        "while a question waits, the progress steps still show where it'll go back to"
    assert "December 12, 2026" in page.inner_text(".status-answer .hint"), "it says when to answer by"
    page.click(".status-answer button[type=submit]")
    assert page.get_attribute("#status-answer", "aria-invalid") == "true", "an empty answer is pointed out"
    assert not site.intake.answered
    page.fill("#status-answer", "The red one on Mill Road.")
    page.click(".status-answer button[type=submit]")
    page.wait_for_selector(".status-thanks")
    assert site.intake.posts[-1][0] == "/status/ask123/reply" and site.intake.posts[-1][1]["message"] == "The red one on Mill Road."
    assert page.inner_text(".status-headline") == "Working on it", "it carries on from where it was"
    assert page.locator(".status-answer").count() == 0, "the question is gone once it's answered"
