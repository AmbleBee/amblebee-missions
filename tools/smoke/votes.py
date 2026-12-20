"""Browser tests: votes with friends: starting, voting, results into a plan, expired links, failed ballots, finishing,
its stamp, sharing and the menu (site/js/votes.js).

Run just these: SMOKE_FILE=votes python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import os
from datetime import datetime, timedelta, timezone

from smoke.helpers import give_profile, plan_mission, put_plan


# ---------- votes with friends (docs/systems/voting.md) ----------

def t_start_a_vote_from_a_mission(site, catalog):
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    page = site.open(f"/missions/{m1['id']}/")
    key = give_profile(site, page)
    page.click(".plan-slot .vote-start")
    page.wait_for_selector(".vote-builder")
    assert m1["name"] in page.inner_text(".vote-picks"), "the mission comes along"
    page.fill("#v-search", m2["name"][:6])
    page.click(f".vote-add:has-text('{m2['name']}')")
    page.fill("#v-name", "4th of July plans")
    # typed by hand, digit by digit, the whole year fits (it used to stop after one digit: 05/20/1997 became 09/09/0001)
    if os.environ.get("SMOKE_ENGINE", "chromium") == "chromium":
        page.evaluate("document.getElementById('v-day').dataset.mark = 'same'")
        page.click("#v-day")
        page.keyboard.press("Home")
        page.keyboard.type(f"0520{datetime.now().year + 1}", delay=40)
        assert page.input_value("#v-day") == f"{datetime.now().year + 1}-05-20", page.input_value("#v-day")
        assert page.evaluate("document.getElementById('v-day').dataset.mark") == "same", "the box isn't rebuilt while typing"
    before = len(site.intake.votes)
    page.fill("#v-day", "0002-10-31")                             # a year typed by hand skips the picker's limits
    page.dispatch_event("#v-day", "change")
    page.click(".vote-go")
    page.wait_for_selector(".vote-builder .form-status.bad:has-text('two years ahead')")
    assert len(site.intake.votes) == before, "a day in year 2 never reaches the server"
    july4 = f"{datetime.now().year + 1}-07-04"
    page.fill("#v-day", july4)
    page.dispatch_event("#v-day", "change")
    page.click(".vote-go")
    page.wait_for_selector(".vote-shared #vote-link")
    v = list(site.intake.votes.values())[-1]
    assert v["creator"] == key and [o["mission"] for o in v["options"]] == [m1["full_id"], m2["full_id"]], v["options"]
    assert v["sent"]["for_date"] == july4 and v["sent"]["hours"] == 24 and v["sent"]["names_public"] is True
    assert page.input_value("#vote-link").endswith("/vote/?v=" + v["pub"]), "the link keeps the vote where apps like Discord can't drop it"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.vote.draft'))") is None, "the draft is cleared once it starts"


def t_vote_then_the_results_become_a_plan(site, catalog):
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    page = site.open("/")
    owner = give_profile(site, page)
    pub = "Vtestvote0000001"
    site.intake.votes[pub] = {"pub": pub, "kind": "friends", "style": "pick", "name": "Saturday plans", "for_date": "2026-01-03",
                              "status": "open", "closes_at": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
                              "profiles_only": False, "names_public": True, "creator": owner, "started_by": "Max", "ballots": {},
                              "options": [{"id": 1, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 2, "mission": m2["full_id"], "slug": m2["id"], "name": m2["name"], "place": "", "season": ["any"]}]}
    friend = site.open("/vote/#" + pub)
    friend.wait_for_selector(".vote-option")
    head = friend.inner_text(".vote-head")
    assert "You're invited to vote!" in head and "Saturday plans" in head and "Started by Max" in head, head
    assert friend.locator(".flip-clock .flip").count() == 3, "the flip-clock countdown"
    assert "0 people have voted" in friend.inner_text(".vote-count")
    friend.click(".vote-option >> nth=0 >> .vote-expand")
    friend.focus(".vote-option >> nth=1 >> .vote-option-tap")
    friend.keyboard.press("Space")                     # picking from the keyboard: focus stays on the option, details stay open
    assert friend.evaluate("document.activeElement.matches('.vote-option:nth-child(2) .vote-option-tap[aria-pressed=true]')"), \
        "the picked option keeps focus"
    assert friend.locator(".vote-option >> nth=0 >> .vote-more").is_visible(), "details opened before picking stay open"
    friend.fill("#vote-name", "Sam")
    friend.click(".vote-cast")
    friend.wait_for_selector(".vote-in")
    token = friend.evaluate("JSON.parse(localStorage.getItem('amble.voter'))")
    assert site.intake.votes[pub]["ballots"][token] == {"choice": [2], "name": "Sam"}, site.intake.votes[pub]["ballots"]
    assert "Sam" in friend.inner_text(".vote-voted"), "Voted so far shows the name"
    friend.click(".vote-option >> nth=1 >> .vote-expand")
    assert friend.locator(".vote-option >> nth=1 >> .vote-more").is_visible(), "each mission opens for its details"
    site.intake.finish_vote(site.intake.votes[pub])
    friend.reload()
    friend.wait_for_selector(".podium")
    assert "And the winner is" in friend.inner_text(".vote-head") and m2["name"] in friend.inner_text(".vote-plan")
    plans = friend.evaluate("JSON.parse(localStorage.getItem('amble.done')).plans")
    assert any(p["source"] == "vote" and p["vote_id"] == pub and p["mission"] == m2["full_id"] for p in plans), "the winner is this voter's own plan"
    assert friend.locator(".vote-didyougo").count() == 1, "the day has passed: Did you go?"
    assert friend.evaluate(f"JSON.parse(localStorage.getItem('amble.votes')).find(x => x.pub === '{pub}').seen") is True, "the ended vote's been seen"


def t_expired_vote_links(site, catalog):
    """WEB-4: a vote that was cancelled says so, and one that's gone (30 days after it ended) says it was removed.
    Both offer to start a new one, and neither is an error."""
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    pub = "Vcancelled000001"
    site.intake.votes[pub] = {"pub": pub, "kind": "friends", "style": "pick", "name": "Rainy Sunday", "for_date": "2026-01-04",
                              "status": "cancelled", "closes_at": (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat(),
                              "profiles_only": False, "names_public": True, "creator": "someone-else", "started_by": "Max", "ballots": {},
                              "options": [{"id": 1, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 2, "mission": m2["full_id"], "slug": m2["id"], "name": m2["name"], "place": "", "season": ["any"]}]}
    page = site.open("/vote/#" + pub)
    page.wait_for_selector(".vote-head:has-text('cancelled')")
    body = page.inner_text("#vote-app") if page.locator("#vote-app").count() else page.inner_text("main")
    assert "no results" in body and page.locator("a[href='/vote/new/']").count() >= 1, body
    assert page.locator(".vote-cast").count() == 0, "no voting on a cancelled vote"
    page = site.open("/vote/#Vgone00000000001")
    page.wait_for_selector("h2:has-text('This vote has been removed')")
    assert "30 days after they end" in page.inner_text("main") and page.locator("a[href='/vote/new/']").count() >= 1
    assert page.locator(".form-status.bad").count() == 0, "a removed vote isn't shown as an error"


def t_a_failed_ballot_says_so_and_can_be_cast_again(site, catalog):
    """WEB-4: casting a vote while the server is in trouble or unreachable says what happened, never "Your vote is in",
    and the same vote goes through once it's back."""
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    pub = "Vfailedballot001"
    site.intake.votes[pub] = {"pub": pub, "kind": "friends", "style": "pick", "name": "Friday night", "for_date": "2026-01-09",
                              "status": "open", "closes_at": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
                              "profiles_only": False, "names_public": True, "creator": "someone-else", "started_by": "Max", "ballots": {},
                              "options": [{"id": 1, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 2, "mission": m2["full_id"], "slug": m2["id"], "name": m2["name"], "place": "", "season": ["any"]}]}
    page = site.open("/vote/#" + pub)
    page.wait_for_selector(".vote-option")
    page.click(".vote-option >> nth=0 >> .vote-option-tap")
    try:
        site.intake.mode = "raw502"
        page.click(".vote-cast")
        page.wait_for_selector("text=hit a snag")
        site.intake.mode = "down"
        page.click(".vote-cast")
        page.wait_for_selector("text=couldn't reach our server")
        assert "Your vote is in" not in page.inner_text("main") and not site.intake.votes[pub]["ballots"]
        assert page.is_enabled(".vote-cast"), "the button is back for another try"
    finally:
        site.intake.mode = "up"
    page.click(".vote-cast")
    page.wait_for_selector(".vote-in")
    assert len(site.intake.votes[pub]["ballots"]) == 1


def t_finishing_a_vote_asks_first(site, catalog):
    """Finish is easy to tap by mistake on a phone and can't be undone (Adam), so the first tap asks, the second finishes."""
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    page = site.open("/")
    owner = give_profile(site, page)
    pub = "Vtestfinish00001"
    site.intake.votes[pub] = {"pub": pub, "kind": "friends", "style": "pick", "name": "Friday plans", "for_date": "2027-01-08",
                              "status": "open", "closes_at": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
                              "profiles_only": False, "names_public": True, "creator": owner, "started_by": "Max", "ballots": {},
                              "options": [{"id": 1, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 2, "mission": m2["full_id"], "slug": m2["id"], "name": m2["name"], "place": "", "season": ["any"]}]}
    page.goto(site.base + "/vote/#" + pub)
    page.wait_for_selector(".vote-finish")
    page.click(".vote-finish")
    assert "Finish now?" in page.inner_text(".vote-finish"), "the first tap asks"
    assert site.intake.votes[pub]["status"] == "open", "and finishes nothing"
    page.click(".vote-finish")
    page.wait_for_selector(".vote-finish", state="detached")
    assert site.intake.votes[pub]["status"] == "finished", "the second tap finishes it"


def t_put_it_to_a_vote_stamp(site, catalog):
    m = plan_mission(catalog)
    page = site.open(f"/missions/{m['id']}/")
    put_plan(page, m, -2, -2, "vvvvvv01")
    page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('amble.done'));
        st.plans.forEach(p => { p.source = 'vote'; p.vote_id = 'Vtestvote0000003'; p.vote_name = 'Saturday plans'; });
        localStorage.setItem('amble.done', JSON.stringify(st)); }""")
    page.reload()
    page.wait_for_selector(".done-box .plan-ask-box")
    page.click(".plan-ask-box .plan-yes")
    page.wait_for_selector(".done-entry")
    assert page.evaluate("AmbleDone.list()[0].via") == "vote"
    earned = [s["id"] for s in page.evaluate("AmbleStamps.earned()")]
    assert "put-it-to-a-vote" in earned and "planned-ahead" not in earned, earned
    assert "Put It to a Vote" in page.inner_text(".done-box")


def t_share_a_vote_and_open_it_on_a_phone(site, catalog):
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    page = site.open("/")
    key = give_profile(site, page)
    pub = "Vtestvote0000004"
    site.intake.votes[pub] = {"pub": pub, "kind": "friends", "style": "pick", "name": "Game night", "for_date": "2027-01-09",
                              "status": "open", "closes_at": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
                              "profiles_only": False, "names_public": True, "creator": key, "ballots": {},
                              "options": [{"id": 1, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 2, "mission": m2["full_id"], "slug": m2["id"], "name": m2["name"], "place": "", "season": ["any"]}]}
    page.goto(site.base + "/vote/#" + pub)
    page.wait_for_selector(".vote-share")
    assert page.input_value("#vote-share-link").endswith("/vote/?v=" + pub), "anyone can copy the vote's link"
    page.click(".vote-qr-show")
    assert page.locator(".vote-share .vote-qr svg").count() == 1, "and show its QR code"
    page.click(".vote-phone-show")
    phone_link = page.input_value("#vote-phone-link")
    assert "/me/?next=" in phone_link and phone_link.endswith("#" + key) and page.locator(".vote-phone svg").count() == 1, phone_link
    phone = site.open("/about/")                                      # another device
    phone.goto(phone_link)
    phone.wait_for_url("**/vote/?v=" + pub)
    phone.wait_for_selector(".vote-share")
    assert phone.evaluate("JSON.parse(localStorage.getItem('amble.profile')).key") == key, "signed in on the phone"
    assert phone.locator(".vote-phone-show").count() == 1, "as the person who started it"
    friend = site.open("/vote/?v=" + pub)                                  # the link as shared now
    friend.wait_for_selector(".vote-share")
    assert friend.locator(".vote-phone-show").count() == 0, "friends get the vote's link, never the profile one"

    # Voted so far, for the person who started it: one line of names; a tap hides one (greyed here, gone for others)
    site.intake.votes[pub]["ballots"] = {"a": {"choice": [1], "name": "Max W"}, "b": {"choice": [2], "name": "Chelsie"},
                                         "c": {"choice": [1], "name": "LE"}, "d": {"choice": [2], "name": None}}
    page.reload()
    page.wait_for_selector(".vote-voted .voted-name")
    assert page.inner_text(".vote-voted .voted-line") == "Max W, Chelsie, LE, plus 1 other person", page.inner_text(".vote-voted .voted-line")
    page.click(".voted-name:has-text('LE')")
    page.wait_for_selector(".voted-name.is-hidden:has-text('LE')")
    assert page.get_attribute(".voted-name.is-hidden", "aria-pressed") == "true"
    friend.reload()
    friend.wait_for_selector(".vote-voted .voted-line")
    assert friend.inner_text(".vote-voted .voted-line") == "Max W, Chelsie, plus 2 other people", "others don't see a hidden name"


def t_votes_in_the_menu(site, catalog):
    page = site.open("/")
    page.evaluate("""localStorage.setItem('amble.votes', JSON.stringify([{ pub: 'Vtestvote0000002', name: 'Movie night', role: 'voter',
                     closes_at: new Date(Date.now() - 60000).toISOString() }]))""")
    page.reload()
    page.wait_for_selector(".top .nav-profile .nav-dot", state="visible")
    page.click(".top .nav-profile")
    page.wait_for_url("**/me/")
    page.wait_for_selector(".me-tab[data-tab='votes'] .me-tab-dot", state="visible")   # the ended vote's dot is on Votes
    assert page.locator(".me-welcome:visible").count() == 0, "a list of votes counts as something saved here"
    page.click(".me-tab[data-tab='votes']")
    page.wait_for_selector(".vote-app .vote-row")
    assert "Movie night" in page.inner_text(".vote-app")
