"""Helpers shared by more than one test module: the sheet and filters, setting a place, Mark done, profiles and plans.
A helper used by one module only lives in that module.
"""
import secrets
import string
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from smoke.harness import DESKTOP


def sheet(page):
    """Opens the home page's sheet: Where are you? and the filters (the Filters button under Give me a mission)."""
    if not page.evaluate("document.querySelector('#pick-sheet').open"):
        page.click("#filters-toggle")
    page.wait_for_selector("#pick-sheet[open]")


def more_filters(page, tab="basics"):
    """The sheet's filter tabs: The basics (who, how long, cost, inside or out, effort, time of day, right now, done
    ones) or Kinds of mission (the themes)."""
    sheet(page)
    if page.get_attribute(f"#ft-{tab}", "aria-selected") != "true":
        page.click(f"#ft-{tab}")


def set_place(page, text):
    """Types a ZIP or city into the sheet's Where are you? and presses Set."""
    sheet(page)
    page.fill("#zip-input", text)
    page.click("#zip-form button")


def done(page):
    """Closes the sheet with Done."""
    page.click("#filters-done")
    page.wait_for_selector("#pick-sheet", state="hidden")


def shown_cards(page):
    """The names on the Search page's (or a vibe page's) cards that aren't hidden by search or filters, in order."""
    return page.eval_on_selector_all(".pack-cards a.card:not([hidden]) h2", "hs => hs.map(h => h.textContent)")


def all_missions(site, path="/search/?in=missions", viewport=DESKTOP):
    """Search in the Missions scope, with the whole toolbar (moods, Distance from, Filters); Search opens on All."""
    page = site.open(path, viewport)
    page.wait_for_selector(".pf-search")
    return page


def mark(page, within=""):
    """Press Mark done, and answer "Not now" if it asks "Start a free profile?" (after one Not now it stops asking)."""
    page.click((within + " " if within else "") + ".done-mark")
    if page.locator(".profile-dlg[open]").count():
        page.click(".profile-dlg .profile-later")
        page.wait_for_selector(".profile-dlg[open]", state="detached")


def use_local(page):
    """This browser picked "Use local for now" (site/js/me.js), so an empty /me/ is the normal profile, not the full page."""
    page.evaluate("localStorage.setItem('amble.local', '1')")


def give_profile(site, page):
    """This browser gets a profile on FakeIntake (Settings only shows its other sections with one). Reloads the page."""
    key = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(22))
    site.intake.profiles[key] = {"done": {}, "removed": [], "prefs": None, "email": False, "vault": {"wk": None, "we": None, "salt": None}}
    page.evaluate("k => localStorage.setItem('amble.profile', JSON.stringify({ key: k, since: null, email: false, last: 0 }))", key)
    page.reload()
    # Let the first sync and the notes key (/profile/vault) finish before the test moves on: a request cut off by
    # leaving the page is reported as an error in WebKit. Pages that don't sync just go on after 5 seconds.
    try:
        page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.last > 0 && p.dk; }",
                               timeout=5000)
    except PlaywrightTimeout:
        pass
    return key


def done_list(page, ids):
    """This browser has done these missions (full ids), as if marked done."""
    page.evaluate("ids => localStorage.setItem('amble.done', JSON.stringify({v: 1, hidden: [], "
                  "done: ids.map(i => ({mission: i, done_at: '2026-11-01T18:00:00Z'}))}))", ids)


def start_profile(page, email="", name=""):
    """The start-a-profile steps (decision 44): Start my profile, then an email and display name. Without an email it
    takes "I understand" first."""
    page.click(".profile-dlg .profile-start")
    page.wait_for_selector("#profile-email")
    if email:
        page.fill("#profile-email", email)
    if name:
        page.fill("#profile-name", name)
    page.click(".profile-dlg .profile-continue")
    if not email:
        page.check("#profile-understand")
        page.click(".profile-dlg .profile-without")


def plan_mission(catalog):
    """A mission with a place, a short duration and no winter season, so every part of the dialog shows."""
    return next(m for m in catalog["missions"] if isinstance(m.get("season"), list) and "winter" not in m["season"]
                and (m.get("place") or {}).get("address") and m.get("duration") == "short")


JS_DAY = "n => { const t = new Date(); t.setDate(t.getDate() + n); return t.getFullYear() + '-' + String(t.getMonth() + 1).padStart(2, '0') + '-' + String(t.getDate()).padStart(2, '0'); }"


def put_plan(page, m, day_offset, added_offset, pid="pppppp01"):
    """A plan made added_offset days ago for a day day_offset days from today, written straight into this browser."""
    page.evaluate("""([m, d, a, pid, js]) => {
        const day = eval(js);
        const added = new Date(); added.setDate(added.getDate() + a);
        const st = JSON.parse(localStorage.getItem('amble.done') || '{"v":1,"done":[],"hidden":[],"settings":{},"dirty":[],"removed":[]}');
        st.plans = (st.plans || []).concat([{ id: pid, mission: m.full_id, slug: m.id, name: m.name, day: day(d), time: null,
                                              source: 'calendar', added_at: added.toISOString(), updated_at: added.toISOString() }]);
        localStorage.setItem('amble.done', JSON.stringify(st));
    }""", [m, day_offset, added_offset, pid, JS_DAY])
