"""Browser tests: the site notice for planned maintenance (INT-29): heads-up, maintenance, until further notice, the
profile waiting to sync, and notice.json (site/js/util.js).

Run just these: SMOKE_FILE=notice python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import json
from datetime import datetime, timedelta, timezone

from smoke.harness import DESKTOP, TIMEOUT_MS, expected, said
from smoke.fake_intake import INTAKE
from smoke.helpers import give_profile, mark


# ---------- site notice: planned maintenance (INT-29) ----------

def notice_page(site, path, notice, viewport=DESKTOP):
    """A page with /notice.json answering `notice` (None = nothing planned), counting every call to the intake."""
    ctx = site.browser.new_context(viewport=viewport, reduced_motion="reduce")
    ctx.route(INTAKE + "/**", site.intake.handle)
    box = {"notice": notice}
    ctx.route("**/notice.json", lambda route: route.fulfill(status=200, headers={"content-type": "application/json"},
                                                            body=json.dumps({"id": "t", "notice": box["notice"]})))
    ctx.add_init_script("try { localStorage.setItem('amble.asked', '1') } catch (e) {}")
    page = ctx.new_page()
    page.set_default_timeout(TIMEOUT_MS)
    page.on("pageerror", lambda e: site.errors.append(f"{path}: {e}"))
    page.on("console", lambda m: site.errors.append(f"{path}: {said(m)}") if m.type == "error" and not expected(m, site.missing) else None)
    page.intake_calls = []
    page.on("request", lambda r: page.intake_calls.append(r.url) if r.url.startswith(INTAKE) else None)
    page.notice_box = box
    page.goto(site.base + path)
    return page


def iso(minutes):
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def t_notice_heads_up_before_maintenance(site, catalog):
    """INT-29: a notice that hasn't started yet is a heads-up banner on every page, and everything still works."""
    n = {"start": iso(90), "until": iso(210), "note": "Updating our server."}
    for path in ("/", "/roadmap.html", f"/missions/{catalog['missions'][0]['id']}/", "/contact/"):
        page = notice_page(site, path, n)
        page.wait_for_selector(".site-notice.is-upcoming")
        text = page.inner_text(".site-notice")
        assert "Heads-up" in text and "Updating our server." in text and " until " in text, (path, text)
    page.wait_for_selector(".intake-form:not([hidden])")     # /contact/: the form still opens before the start


def t_notice_maintenance_stops_everything(site, catalog):
    """INT-29: during maintenance the banner says when we're back, the forms say so too (no backup Google Form, since
    it's on purpose), and not a single call goes to the intake, counting included."""
    n = {"start": iso(-5), "until": iso(60), "note": "Updating our server."}
    page = notice_page(site, "/contact/", n)
    page.wait_for_selector(".site-notice.is-active")
    assert "under maintenance" in page.inner_text(".site-notice") and "expect to be back" in page.inner_text(".site-notice")
    page.wait_for_selector(".intake-down:not([hidden])")
    assert "down for maintenance" in page.inner_text(".intake-down") and "Updating our server." in page.inner_text(".intake-down")
    assert page.is_hidden(".intake-form")
    page.goto(site.base + "/suggest/idea/")
    page.wait_for_selector(".intake-down:not([hidden])")
    assert page.is_hidden(".intake-backup"), "planned maintenance: no Google Form backup"
    page.goto(site.base + f"/missions/{catalog['missions'][1]['id']}/")
    mark(page)                                                # Mark done still works, on this device
    page.wait_for_selector(".done-head")
    page.wait_for_timeout(500)
    assert not page.intake_calls, page.intake_calls


def t_notice_until_further_notice_and_taking_longer(site, catalog):
    """INT-29: no end time says "as soon as we can"; past the end time it stays up and says it's taking longer."""
    page = notice_page(site, "/", {"start": iso(-5), "until": None, "note": ""})
    page.wait_for_selector(".site-notice.is-active")
    assert "as soon as we can" in page.inner_text(".site-notice")
    page = notice_page(site, "/", {"start": iso(-120), "until": iso(-10), "note": "Moving to a new server."})
    page.wait_for_selector(".site-notice.is-overdue")
    text = page.inner_text(".site-notice")
    assert "taking a little longer" in text and "Moving to a new server." in text, text


def t_notice_profile_waits_then_syncs(site, catalog):
    """INT-29: with a profile, a mission marked during maintenance stays on this device, Try now is greyed out, and once
    the notice is gone it reaches the profile on its own."""
    mission = catalog["missions"][2]
    page = notice_page(site, f"/missions/{mission['id']}/", None)
    key = give_profile(site, page)
    page.notice_box["notice"] = {"start": iso(-5), "until": iso(60), "note": ""}
    page.reload()
    page.wait_for_selector(".site-notice.is-active")
    before = len(page.intake_calls)
    mark(page)
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-local:has-text('down for maintenance')", timeout=15000)
    assert page.is_disabled(".profile-bar .try-now"), "Try now waits for the notice to go"
    assert len(page.intake_calls) == before, page.intake_calls[before:]
    assert mission["full_id"] not in [c["mission"] for c in site.intake.profiles[key]["done"].values()]
    page.notice_box["notice"] = None                          # we're back: cleared
    page.reload()
    page.wait_for_selector(".profile-bar.is-saved:has-text('Saved to your profile')", timeout=15000)
    assert not page.locator(".site-notice").count()
    assert mission["full_id"] in [c["mission"] for c in site.intake.profiles[key]["done"].values()]


def t_notice_json_is_built(site, catalog):
    """The built site has a notice.json the pages can read (nothing planned, or the notice the intake posted)."""
    got = json.loads((site.folder / "notice.json").read_text(encoding="utf-8"))
    assert "id" in got and "notice" in got, got
    n = got["notice"]
    assert n is None or (n.get("start") and "until" in n and isinstance(n.get("note", ""), str)), n
