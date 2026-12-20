"""Browser tests: starting and opening a free profile, sync, full storage, signing out with unsent changes, the notes lock,
profile links and the backup code (site/js/profile.js, site/js/me.js).

Run just these: SMOKE_FILE=profiles python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import secrets
import string

from smoke.helpers import give_profile, mark, start_profile


def t_start_a_profile_and_it_keeps_up(site, catalog):
    mission = catalog["missions"][6]
    page = site.open(f"/missions/{mission['id']}/")
    page.click(".done-mark")
    page.wait_for_selector(".profile-dlg[open]")
    start_profile(page, "max@example.com")
    page.wait_for_selector("#profile-link")
    link = page.input_value("#profile-link")
    key = link.split("#", 1)[1]
    assert link.startswith(site.base + "/me/#") and len(key) == 22, link
    assert page.inner_text(".profile-dlg .recovery-code") == key and "emailed both" in page.inner_text(".profile-dlg")
    made = [d for p, d in site.intake.posts if p == "/profile"][-1]
    assert made["key"] == key and made["email"] == "max@example.com"
    assert set(made["vault"]) == {"wk", "we", "salt"}, "the notes key goes along, locked with the link and with the email"
    page.wait_for_function("k => (JSON.parse(localStorage.getItem('amble.profile')) || {}).since", arg=key)
    prof = site.intake.profiles[key]
    assert [c["mission"] for c in prof["done"].values()] == [mission["full_id"]], "the mission went to the profile"
    page.click(".profile-dlg .btn.primary")
    page.click('[data-rate="up"]')
    page.wait_for_function("() => (JSON.parse(localStorage.getItem('amble.done')).dirty || []).length === 0")
    assert [c["rating"] for c in prof["done"].values()] == ["up"], "a change follows on its own"
    page.wait_for_selector(".done-box .hint:has-text('Saved to your profile')")   # once the sync has finished (WEB-33)
    page.click(".done-mark")
    page.wait_for_selector(".done-times")
    assert page.locator(".profile-dlg[open]").count() == 0, "with a profile, no more asking"
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-saved:has-text('Saved to your profile')")
    page.goto(site.base + "/me/settings/")
    page.click(".me-show-link")
    assert page.input_value("#me-link").endswith("#" + key) and page.inner_text(".me-profile .recovery-code") == key
    assert not page.is_visible(".me-show-link"), "the button steps aside once it's done its job"
    qr = page.locator(".me-qr svg.qr")
    assert qr.get_attribute("aria-label") == "QR code for your profile link" and qr.bounding_box()["width"] >= 150, "a QR code to scan"
    assert page.evaluate("JSON.stringify(AmbleQR.matrix('https://amblebee.com/me/#' + 'k'.repeat(22)).length)") == "33", "a profile link fits a small, easy code"
    assert "stays signed in" in page.inner_text(".me-qr")
    page.goto(site.base + "/contact/")   # the email given with the profile fills in the forms on this device
    page.wait_for_selector("#contact-email")
    page.wait_for_function("() => document.querySelector('#contact-email').value === 'max@example.com'")
    page.goto(site.base + "/report/")
    page.wait_for_function("() => document.querySelector('#report-email').value === 'max@example.com'")
    page.goto(site.base + "/me/settings/")
    page.click(".me-show-link")
    page.click(".me-profile .linkish:has-text('Remove the recovery email')")
    page.wait_for_selector("text=Recovery email removed")
    assert prof["email"] is False
    assert page.evaluate("localStorage.getItem('amble.email')") is None, "removing it forgets it here too"
    page.click(".me-sign-out")
    page.click(".me-out-yes")
    page.wait_for_selector(".me-start")
    assert page.evaluate("localStorage.getItem('amble.profile')") is None
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 0, "signing out forgets the missions here"
    assert key in site.intake.profiles, "but the profile is still there"

    other = site.open("/me/#" + key)   # the link on another device
    other.wait_for_selector(".me-list li")
    assert mission["name"] in other.inner_text(".me-list") and other.evaluate("location.hash") == "", "it opens, and the key leaves the address"
    other.wait_for_selector(".profile-bar.is-saved")
    other.goto(site.base + "/me/settings/")
    other.click(".me-remove-btn")
    other.click(".me-remove-yes")
    other.wait_for_selector("text=Your account was removed")
    assert key not in site.intake.profiles, "Remove account removes the profile from the server"
    assert other.evaluate("localStorage.getItem('amble.profile')") is None


def t_a_full_browser_storage_keeps_the_mission_and_says_so(site, catalog):
    """When the browser won't save (its storage is full), what was just marked stays for this tab, and the page says so."""
    mission = catalog["missions"][4]
    page = site.open(f"/missions/{mission['id']}/")
    page.evaluate("""() => { localStorage.setItem('amble.done', AmbleDone.exportJson());   // something already stored here
      const set = Storage.prototype.setItem;
      Storage.prototype.setItem = function (k, v) {
        if (k === 'amble.done') throw new DOMException('full', 'QuotaExceededError');
        return set.call(this, k, v);
      }; }""")
    mark(page)
    page.wait_for_selector("[data-storage-warning]")
    bar = page.locator("[data-storage-warning]")
    assert "didn't save your change" in bar.inner_text() and bar.get_attribute("role") == "alert"
    assert page.evaluate("JSON.parse(AmbleDone.exportJson()).done.length") == 1, "the mission is still there for this tab"
    page.click('[data-rate="up"]')
    assert page.evaluate("JSON.parse(AmbleDone.exportJson()).done[0].rating") == "up", "and later changes build on it"
    assert bar.count() == 1, "said once, not on every change"


def t_signing_out_or_switching_offline_keeps_unsent_changes(site, catalog):
    """Switching profiles or signing out wipes this device's copy, so it waits until the profile has every change."""
    mission = catalog["missions"][3]
    page = site.open(f"/missions/{mission['id']}/")
    key = give_profile(site, page)
    site.intake.mode = "down"
    mark(page)
    page.goto(site.base + "/me/settings/")
    page.click(".me-sign-out")
    page.click(".me-out-yes")
    page.wait_for_selector(".me-out-yes:has-text('Sign out anyway')")
    assert "haven't reached your profile yet" in page.inner_text("body")
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.profile')).key") == key, "still signed in"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 1, "and the mission is still here"

    # another profile's link opened here: it asks before switching, and saying no changes nothing
    other = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(22))
    site.intake.profiles[other] = {"done": {}, "removed": [], "prefs": None, "email": False, "vault": {"wk": None, "we": None, "salt": None}}
    asked = []
    def answer(d):
        asked.append(d.message)
        d.accept() if len(asked) == 1 else d.dismiss()   # yes, switch; then no, don't lose the changes
    page.on("dialog", answer)
    page.goto(site.base + "/me/#" + other)
    for _ in range(150):
        if len(asked) >= 2:
            break
        page.wait_for_timeout(100)
    page.remove_listener("dialog", answer)
    assert len(asked) == 2 and "haven't reached your profile yet" in asked[1], asked
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.profile')).key") == key, "still the first profile"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 1

    site.intake.mode = "up"                      # back online: signing out sends what waited, then signs out
    page.goto(site.base + "/me/settings/")
    page.click(".me-sign-out")
    page.click(".me-out-yes")
    page.wait_for_selector(".me-start")
    assert page.evaluate("localStorage.getItem('amble.profile')") is None
    assert mission["full_id"] in [c["mission"] for c in site.intake.profiles[key]["done"].values()], "the profile got it first"


def t_notes_are_locked_with_the_link(site, catalog):
    mission = catalog["missions"][9]
    page = site.open(f"/missions/{mission['id']}/")
    page.click(".done-mark")
    start_profile(page)
    page.wait_for_selector("#profile-link")
    key = page.input_value("#profile-link").split("#", 1)[1]
    page.click(".profile-dlg .btn.primary")
    page.fill(".done-note textarea", "Sarah's birthday, best cocoa")
    page.locator(".done-note textarea").blur()
    page.wait_for_function("() => !JSON.parse(localStorage.getItem('amble.done')).dirty.length")
    stored = list(site.intake.profiles[key]["done"].values())[0]["note"]
    assert stored.startswith("n1:") and "Sarah" not in stored and "cocoa" not in stored, f"the server only gets a locked note: {stored[:40]}"
    assert site.intake.profiles[key]["vault"]["wk"], "with the notes key, locked with the link"
    other = site.open("/me/#" + key)
    other.wait_for_selector(".me-note")
    assert other.inner_text(".me-note") == "Sarah's birthday, best cocoa", "the link opens them on another device"

def t_opening_a_profile_link_keeps_its_settings(site, catalog):
    page = site.open(f"/missions/{catalog['missions'][7]['id']}/")
    page.click(".done-mark")
    start_profile(page)
    page.wait_for_selector("#profile-link")
    key = page.input_value("#profile-link").split("#", 1)[1]
    page.goto(site.base + "/me/settings/")
    page.select_option("#me-home", "oregon")
    page.wait_for_function("() => !JSON.parse(localStorage.getItem('amble.done')).prefs_dirty")
    other = site.open("/me/#" + key)   # a fresh device has no settings of its own: it mustn't send empty ones
    other.wait_for_selector(".profile-bar.is-saved")
    other.goto(site.base + "/me/settings/")
    assert other.input_value("#me-home") == "oregon", "the profile's home state survives"
    assert site.intake.profiles[key]["prefs"]["settings"] == {"home_state": "oregon"}

def t_a_profile_link_that_stopped_working(site, catalog):
    page = site.open("/me/#" + "x" * 22)
    page.wait_for_selector(".profile-bar.is-gone")
    assert "stopped working" in page.inner_text(".profile-bar")
    page.goto(site.base + "/me/settings/")
    page.wait_for_selector(".me-profile .form-status.bad")
    page.fill("#me-lost", "max@example.com")
    page.click(".me-lost-form button")
    page.wait_for_selector("text=a new link is on its way")
    sent = [d for p, d in site.intake.posts if p == "/profile/lost"][-1]
    assert sent["email"] == "max@example.com" and sent["website"] == "" and sent["elapsed_ms"] >= 0

def t_backup_code_moves_the_list(site, catalog):
    mission = catalog["missions"][3]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    page.goto(site.base + "/me/settings/")
    give_profile(site, page)
    page.click('button:has-text("Copy a backup code")')
    page.wait_for_selector("#me-code:not([hidden])")
    code = page.input_value("#me-code")
    assert code.startswith("AMB1:")
    with page.expect_download() as saved:
        page.click('button:has-text("Download a backup file")')
    assert saved.value.suggested_filename.startswith("amblebee-missions-")
    other = site.open("/me/")   # a fresh browser: nothing there yet, so the full page
    other.wait_for_selector(".me-welcome")
    other.goto(site.base + "/me/settings/")
    give_profile(site, other)
    other.fill("#me-paste", "not a real code")
    other.click('button:has-text("Add from this code")')
    other.wait_for_selector(".form-status.bad")
    other.fill("#me-paste", code)
    other.click('button:has-text("Add from this code")')
    other.wait_for_selector("text=Added 1 mission")
    other.fill("#me-paste", code)
    other.click('button:has-text("Add from this code")')
    other.wait_for_selector("text=already here")
    other.goto(site.base + "/me/")
    other.wait_for_selector(".me-list li")
    assert mission["name"] in other.inner_text(".me-list")
    assert other.locator(".me-list li").count() == 1, "the same backup twice doesn't double up"
