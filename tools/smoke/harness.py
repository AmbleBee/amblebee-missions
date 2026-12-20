"""The browser-test harness: a local server for the built site, and Site, which opens a fresh page per test with the
stand-in Intake and records browser errors. Used by every module in tools/smoke/.
"""
import functools
import http.server
import re
import threading
from pathlib import Path
from urllib.parse import urlsplit

from smoke.fake_intake import FakeIntake, INTAKE


ROOT = Path(__file__).resolve().parent.parent.parent
PHONE = {"width": 375, "height": 812}
DESKTOP = {"width": 1280, "height": 800}
TIMEOUT_MS = 8000


from serve import PagesHandler  # noqa: E402  tools/serve.py

class QuietHandler(PagesHandler):   # GitHub Pages' 404.html for unknown addresses, like tools/serve.py
    def log_message(self, *args):
        pass

    def do_GET(self):
        # The site notice (INT-29) as "nothing planned", whatever the built notice.json says: this build may be the very
        # one that carries a maintenance notice, and the tests still need the intake. The notice tests answer for it.
        if self.path.split("?", 1)[0] == "/notice.json":
            body = b'{"id": "test", "notice": null}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


def serve(folder):
    handler = functools.partial(QuietHandler, directory=str(folder))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def expected(message, missing=()):
    """The browser logs an API's 400 (a form with a mistake) or an outage as an error. Those are the forms
    working as designed, so they don't fail a test; every other console error still does. A request for an Intake
    route the fake doesn't list never counts as designed: FakeIntake.unknown fails the test instead. `missing` lists
    the addresses a test opens knowing they don't exist; any other 404 fails the test."""
    where = (message.location or {}).get("url", "")
    page = where.split("?")[0].split("#")[0]
    if "404" in message.text and re.search(r"/fieldnotes/[^/]+/$", page):   # a Field notes post that isn't built yet opens
        return True                                                          # through 404.html with a 404 status, as on GitHub Pages
    if "404" in message.text and urlsplit(page).path in missing:   # a test opening a missing address on purpose
        return True
    return message.type == "error" and (INTAKE in where or INTAKE in message.text)   # Chromium and WebKit word it differently


def said(message):
    """A console error, with the address that failed when it's a failed load (the text alone doesn't say which)."""
    where = (message.location or {}).get("url", "")
    return f"{message.text} ({where})" if where and where not in message.text else message.text


class Site:
    """A fresh page for each test. Motion is reduced so envelopes open right away."""

    def __init__(self, browser, base):
        self.browser, self.base, self.errors = browser, base, []
        self.missing = set()   # addresses the current test opens knowing they're missing (their 404 is expected)
        self.intake = FakeIntake()

    def open(self, path="/", viewport=DESKTOP, first_visit=False, watch=None):
        """watch(page), if given, runs before the first page loads: to see every request, the first load's too."""
        ctx = self.browser.new_context(viewport=viewport, reduced_motion="reduce", accept_downloads=True)
        ctx.route(INTAKE + "/**", self.intake.handle)
        if not first_visit:   # the home page's first tap asks where you are once; most tests are past that
            ctx.add_init_script("try { localStorage.setItem('amble.asked', '1') } catch (e) {}")
        page = ctx.new_page()
        page.set_default_timeout(TIMEOUT_MS)
        page.on("pageerror", lambda e: self.errors.append(f"{path}: {e}"))
        page.on("console", lambda m: self.errors.append(f"{path}: {said(m)}") if m.type == "error" and not expected(m, self.missing) else None)
        if watch:
            watch(page)
        page.goto(self.base + path)
        return page

    def home(self, path="/", viewport=DESKTOP, first_visit=False):
        page = self.open(path, viewport, first_visit)
        page.wait_for_selector("#ticket-slot .env, #reveal:not([hidden])", state="attached")
        return page
