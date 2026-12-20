"""Browser tests: the Contribute page's polls, the Had my say and Thank you stamps, stamp sharing and counts from the sync,
the home notice when your vote ends, and feedback after a thumb (site/js/contribute.js, home-notes.js, done.js).

Run just these: SMOKE_FILE=contribute python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import json
from datetime import datetime, timedelta, timezone

from smoke.helpers import done_list, give_profile, mark


def t_contribute_page_polls(site, catalog):
    """AmbleBee's own polls live on Contribute, with suggesting a mission and a link to report a problem."""
    m1 = catalog["missions"][2]
    pub = "Opoll00000000001"
    site.intake.votes[pub] = {"pub": pub, "kind": "official", "style": "pick", "name": "Which pack next?", "for_date": None,
                              "status": "open", "closes_at": (datetime.now(timezone.utc) + timedelta(days=10)).isoformat(),
                              "profiles_only": False, "names_public": False, "creator": None, "ballots": {}, "allow_other": True,
                              "options": [{"id": 1, "mission": None, "slug": None, "name": "Montana", "place": None, "explain": "Big skies", "season": ["any"]},
                                          {"id": 2, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 3, "mission": None, "slug": None, "name": "Utah", "place": None, "explain": None, "season": ["any"]}]}
    page = site.open("/contribute/")
    page.wait_for_selector(".poll-rows .poll-row")
    assert page.locator(".suggest-paths a[href='/suggest/idea/']").count() == 1, "suggesting a mission moved here"
    assert page.locator(".contact-paths a[href='/report/']").count() == 1, "report a problem is linked"
    row = page.locator(".poll-row")
    assert row.count() == 1
    text = row.inner_text()
    assert "Which pack next?" in text and "Closes in" in text, "an open poll: its question and when it closes"
    assert "Montana" not in text and page.locator(".poll-pick").count() == 0, "no options on Contribute: they're on the poll's page"
    assert page.get_attribute(".poll-go", "href") == f"/poll/?p={pub}" and page.inner_text(".poll-go") == "Vote now →"
    page.goto(site.base + f"/poll/?p={pub}&pick=other")         # a shared link with a pick still fills it in
    page.wait_for_function("() => document.activeElement && document.activeElement.id === 'poll-other'")
    page.goto(site.base + "/contribute/")
    page.wait_for_selector(".poll-rows .poll-row")
    page.click(".poll-go")                                       # the whole voting process, from Contribute to a recorded vote
    page.wait_for_url("**/poll/?p=" + pub)
    page.wait_for_selector(".vote-cast")
    page.locator(".vote-option", has_text="Montana").locator("button").first.focus()
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.matches('.vote-option:nth-child(1) .vote-option-tap[aria-pressed=true]')"), \
        "the picked option keeps focus"
    page.click(".vote-cast")
    for _ in range(50):
        if site.intake.votes[pub]["ballots"]: break
        page.wait_for_timeout(100)
    assert site.intake.votes[pub]["ballots"], "the vote is recorded"
    for width in (390, 1280):                                    # phone and desktop: nothing spills sideways
        page.set_viewport_size({"width": width, "height": 800})
        page.goto(site.base + "/contribute/")
        page.wait_for_selector(".poll-rows .poll-row")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), f"no sideways scroll at {width}px"
        box = page.locator(".poll-go").bounding_box()
        assert box and box["width"] > 40 and box["height"] >= 38, "Vote now is easy to tap"
    v = site.intake.votes[pub]
    v["opens_at"] = (datetime.now(timezone.utc) + timedelta(hours=2, minutes=5, seconds=30)).isoformat()
    page.reload()
    page.wait_for_selector(".poll-list a")
    assert "Coming up" in page.inner_text(".poll-app"), "a scheduled poll is listed as coming up"
    page.click(".poll-list a:has-text('Which pack next?')")
    page.wait_for_url("**/poll/?p=" + pub)
    page.wait_for_selector(".poll-clock")
    assert page.locator(".suggest-paths").count() == 0, "a poll has its own page, not inside Contribute"
    clock = page.inner_text(".poll-clock")
    assert "Poll opens in" in clock and page.locator(".poll-clock .flip").count() == 3, "the flip clock: hours, minutes, seconds"
    assert page.inner_text(".poll-clock .flip >> nth=0") .startswith("02"), clock
    assert page.get_attribute(".vote-share .link-box", "value").endswith("/poll/?p=" + pub), "share links to the poll itself"
    assert page.locator("meta[property='og:url']").count() == 0, "link previews open the poll that was shared, not Contribute"
    assert page.locator(".vote-cast").count() == 0 and page.locator(".vote-option").count() == 3, "options shown, no voting yet"
    assert page.locator(".vote-option.is-picked").count() == 0, "shown, not picked"
    v["opens_at"] = None
    page.reload()
    page.wait_for_selector(".vote-option")
    assert "Poll closes in" in page.inner_text(".poll-clock") and page.locator(".poll-clock .flip").count() == 4, "a days card while days are left"
    assert page.inner_text(".poll-clock .flip >> nth=0").replace("\n", " ").lower().startswith(("09 days", "10 days")), page.inner_text(".poll-clock")
    assert page.locator(".vote-expand").count() == 0, "no dropdowns on AmbleBee polls"
    assert "Big skies" in page.inner_text(".vote-option >> nth=0 >> small"), "the explanation shows right under the name"
    assert page.locator(".vote-count").count() == 0 and "voted" not in page.inner_text(".poll-app"), "no vote count on a public poll"
    head = page.inner_text(".vote-head")
    assert "AmbleBee poll" in head and "AmbleBee makes the final call" in head, head
    assert page.eval_on_selector("#poll-other", "e => getComputedStyle(e).borderTopLeftRadius") == "12px", "the Other box is rounded"
    box = page.locator(".poll-other-card #poll-other").bounding_box(); tap = page.locator(".poll-other-card .vote-option-tap").bounding_box()
    card = page.locator(".poll-other-card").bounding_box()
    assert box["y"] >= tap["y"] + tap["height"] - 2 and box["y"] + box["height"] <= card["y"] + card["height"], "two rows: Other and its line, then the box, inside the card"
    assert "your opinion matters" in page.inner_text(".poll-other-card")
    page.click(".vote-option >> nth=0 >> .vote-option-tap")
    page.fill("#poll-other", "Idaho")
    assert page.locator(".vote-option.is-picked").count() == 1 and "Other" in page.inner_text(".vote-option.is-picked"), \
        "typing an idea picks Other and drops Montana: never both"
    page.click(".vote-option >> nth=0 >> .vote-option-tap")
    assert "Montana" in page.inner_text(".vote-option.is-picked") and page.locator(".vote-option.is-picked").count() == 1, "and back"
    page.click(".vote-cast")
    page.wait_for_selector(".vote-in")
    b = list(site.intake.votes[pub]["ballots"].values())[0]
    assert b["choice"] == [1] and "other" not in b, b
    v = site.intake.votes[pub]
    v.update(status="finished", result={"scores": [{"option": 1, "points": 1, "place": 1}, {"option": 2, "points": 0, "place": 2}], "voters": 1, "winner": 1},
             staff={"pick": 2, "reason": "Closer for most of you.", "decided_at": datetime.now(timezone.utc).isoformat()})
    page.reload()
    page.wait_for_selector(".poll-results")
    text = page.inner_text(".poll-results")
    assert page.locator(".poll-results .vote-option.is-winner").count() == 1 and "Montana" in page.inner_text(".poll-results .is-winner"), "✓ on the most votes"
    assert page.locator(".poll-results button.vote-option-tap").count() == 0, "results can't be tapped"
    assert page.get_attribute(".poll-results .is-winner", "style").replace(" ", "") == "--share:100%;", "the bar shows its share"
    assert "Montana" in text and ("Staff pick: " + m1["name"]) in text and "Closer for most of you." in text, text
    assert "100%" in text and "voted" not in text and " vote" not in text, "results show shares, never how many voted"
    contact = site.open("/contact/")
    assert contact.locator(".contact-paths a[href='#message']").count() == 0, "no Send a message card: the form is right below"
    assert contact.locator(".contact-paths a[href='/report/']").count() == 1, "report a problem stays on Contact"


def t_had_my_say_stamp(site, catalog):
    """Voting in an AmbleBee poll while signed in earns Had My Say: it lands on the poll page and sits in the stamp book."""
    page = site.open("/")
    give_profile(site, page)
    # let the homepage's first sync (and its notes key) finish: leaving mid-request is reported as an error in WebKit
    page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.last > 0 && p.dk; }")
    pub = "Opoll00000000002"
    site.intake.votes[pub] = {"pub": pub, "kind": "official", "style": "pick", "name": "Next pack?", "for_date": None, "status": "open",
                              "closes_at": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(), "profiles_only": False,
                              "names_public": False, "creator": None, "ballots": {},
                              "options": [{"id": 1, "mission": None, "name": "Montana", "explain": None}, {"id": 2, "mission": None, "name": "Utah", "explain": None}]}
    page.goto(site.base + "/poll/?p=" + pub)
    page.wait_for_selector(".vote-option")
    page.click(".vote-option >> nth=1 >> .vote-option-tap")
    page.click(".vote-cast")
    page.wait_for_selector(".stamp-landing")
    assert "Had My Say" in page.inner_html(".stamp-landing") or page.locator(".stamp-landing img[src='/stamps/had-my-say.svg']").count() == 1
    page.goto(site.base + "/me/")
    page.wait_for_selector(".stamp[data-key='had-my-say']")
    page.click(".stamp[data-key='had-my-say']")
    assert "by voting in an AmbleBee poll" in page.inner_text(".stamp-dialog-body")


def t_thank_you_stamp_lands_once(site, catalog):
    """A thank-you stamp given from the admin (Valuable Feedback, for Adam) lands on the homepage once, with its reason,
    then lives in the stamp book."""
    page = site.open("/")
    key = give_profile(site, page)
    page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.last > 0; }")
    site.intake.profiles[key]["gifts"] = {"valuable-feedback": "2026-11-19"}
    # a page checks for news at most every 30 seconds; pretend the last check was long ago
    page.evaluate("() => { const p = JSON.parse(localStorage.getItem('amble.profile')); p.last = 1; localStorage.setItem('amble.profile', JSON.stringify(p)); }")
    page.reload()
    page.wait_for_selector(".home-gift")
    text = page.inner_text(".home-gift")
    assert "Valuable Feedback" in text and "Your feedback made real changes to AmbleBee." in text and "Thank you!" in text, text
    assert page.locator(".home-gift img[src^='/stamps/valuable-feedback.svg']").count() == 1
    page.reload()
    page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.gifts && p.gifts['valuable-feedback']; }")
    page.wait_for_timeout(300)
    assert page.locator(".home-gift").count() == 0, "it lands once"
    page.goto(site.base + "/me/")
    page.wait_for_selector(".stamp[data-key='valuable-feedback']")
    page.click(".stamp[data-key='valuable-feedback']")
    body = page.inner_text(".stamp-dialog-body")
    assert "A thank-you from AmbleBee, given Nov 19, 2026" in body and "Your feedback made real changes" in body, body


def t_stamp_share_and_counts_from_the_sync(site, catalog):
    """The sync sends the book's stamp names (only), and the pop-up shows how common a stamp is once the server has totals."""
    page = site.open("/")
    key = give_profile(site, page)
    done_list(page, [catalog["missions"][0]["full_id"]])
    page.evaluate("() => { const p = JSON.parse(localStorage.getItem('amble.profile')); p.last = 1; p.since = null; localStorage.setItem('amble.profile', JSON.stringify(p)); }")
    site.intake.stamp_counts = {"profiles": 40, "counts": {"first-steps": 10, "our-year-2026": 1}}
    page.goto(site.base + "/me/")
    page.wait_for_selector(".stamp[data-key='first-steps']")
    page.wait_for_timeout(1500)
    sent = site.intake.profiles[key].get("stamps") or []
    assert "first-steps" in sent and all(isinstance(x, str) for x in sent), sent
    page.click(".stamp[data-key='first-steps']")
    page.wait_for_selector(".stamp-share:not([hidden])")
    assert page.inner_text(".stamp-share") == "25% of AmbleBee profiles have this stamp."
    page.keyboard.press("Escape")
    site.intake.stamp_counts = {"profiles": None, "counts": None}
    page.reload()
    page.wait_for_selector(".stamp[data-key='first-steps']")
    page.click(".stamp[data-key='first-steps']")
    page.wait_for_timeout(600)
    assert page.locator(".stamp-share:not([hidden])").count() == 0, "no totals yet: no line"


def t_home_notice_when_your_vote_ends(site, catalog):
    """The homepage shows one line only when a vote you started has ended, until you open it."""
    page = site.open("/")
    assert page.locator(".home-notes").is_hidden() and "null" not in page.inner_text("main"), "nothing (and no stray text) by default"
    page.evaluate("""localStorage.setItem('amble.votes', JSON.stringify([
        {pub: 'Vtestvote0000008', role: 'voter', name: 'Not mine', closes_at: new Date(Date.now() - 60000).toISOString(), status: 'open'},
        {pub: 'Vtestvote0000009', role: 'creator', name: 'Game night', closes_at: new Date(Date.now() - 60000).toISOString(), status: 'open'}]))""")
    page.reload()
    page.wait_for_selector(".home-note-link")
    assert "Voting's over for Game night" in page.inner_text(".home-notes") and \
        page.get_attribute(".home-note-link", "href") == "/vote/?v=Vtestvote0000009", "only votes you started"
    page.evaluate("""(() => { const l = JSON.parse(localStorage.getItem('amble.votes')); l[1].seen = true;
                     localStorage.setItem('amble.votes', JSON.stringify(l)); })()""")
    page.reload()
    page.wait_for_timeout(300)
    assert page.locator(".home-notes").is_hidden(), "gone once you've opened it"


def t_feedback_after_thumbs(site, catalog):
    """Thumbs alone ask nothing; written feedback goes to AmbleBee, then asks permission with nothing pre-chosen.
    The personal note is separate and never sent."""
    mission = catalog["missions"][1]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    assert page.locator(".done-fb").count() == 0, "no feedback box before a thumbs up or down"
    page.fill(".done-note textarea", "Secret: our first kiss here.")
    page.locator(".done-note textarea").blur()
    page.click('[data-rate="down"]')
    assert page.locator(".done-fb").count() == 1 and "the AmbleBee team reads this" in page.inner_text(".done-fb")
    assert "just for you" in page.inner_text(".done-note"), "the note says it's private"
    assert page.input_value(".done-fb textarea") == "", "nothing copied from the note"
    assert page.is_disabled(".done-fb-send"), "Send only when something's typed"
    assert site.intake.feedback == [], "a thumbs alone sends no feedback and asks nothing"
    page.fill(".done-fb textarea", "Parking was full by nine.")
    page.click(".done-fb-send")
    page.wait_for_selector(".done-fb-yes")
    sent = site.intake.feedback[0]
    assert sent["text"] == "Parking was full by nine." and sent["thumb"] == "down" and sent["mission"] == mission["full_id"], sent
    assert sent["consent"] is None, "nothing pre-chosen"
    assert not any("first kiss" in json.dumps(x) for x in site.intake.feedback + [d for _, d in site.intake.posts]), "the note is never sent"
    assert "your personal notes stay private" in page.inner_text(".done-fb")
    page.click(".done-fb-no")
    page.wait_for_selector(".done-fb-thanks")
    assert site.intake.feedback[0]["consent"] == "no"
