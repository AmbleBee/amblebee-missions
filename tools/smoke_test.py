"""Open the built site in a real browser and try the things people actually do.

    python tools/smoke_test.py              # tests _site/
    python tools/smoke_test.py other/folder
    SMOKE_ONLY=stamp python tools/smoke_test.py         # only the tests with "stamp" in their name
    SMOKE_FILE=votes,stamps python tools/smoke_test.py  # only the tests in tools/smoke/votes.py and stamps.py

Needs Playwright (see README.md). Set SMOKE_ENGINE=firefox or webkit to test in that engine, or SMOKE_CHROME=1
to use an installed Google Chrome instead of Playwright's Chromium. Any failure, or any error in the browser
console, exits with an error, which stops the deploy.

The tests live in tools/smoke/, one module per part of the site, and run in the order of MODULES below, each module's
tests in the order they're written. SMOKE_FILE and SMOKE_ONLY can be used together. docs/workflows/testing.md says
which module covers what.
"""
import importlib
import json
import os
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from smoke.harness import DESKTOP, PHONE, ROOT, Site, serve  # noqa: F401  DESKTOP, PHONE and Site: tools/contrast_audit.py uses them

MODULES = ["home_search", "reveal_share", "places_nav_pages", "forms", "mark_done", "photo_cards", "profiles", "stamps",
           "plans", "profile_page", "votes", "toolbars_packs", "contribute", "privacy_reach", "fieldnotes", "maps", "errors",
           "packs", "notice"]


def collect(files=None):
    """Every test (t_ function) as (name, function), module by module in MODULES order. files: "votes,stamps" keeps only
    those modules; an unknown name stops the run, and so does a choice that leaves no tests."""
    names = MODULES
    if files is not None:
        names = [n.strip() for n in files.split(",") if n.strip()]
        unknown = [n for n in names if n not in MODULES]
        if unknown or not names:
            raise SystemExit(f"SMOKE_FILE: no module {', '.join(unknown) or '(empty)'} in tools/smoke/. Choose from: {', '.join(MODULES)}")
        names = [n for n in MODULES if n in names]   # always in the usual order
    tests = []
    for name in names:
        module = importlib.import_module("smoke." + name)
        tests += [(n, f) for n, f in vars(module).items() if n.startswith("t_") and getattr(f, "__module__", "") == module.__name__]
    return tests


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_site"
    if not (folder / "catalog.json").exists():
        raise SystemExit(f"No built site in {folder}. Run bash tools/preview.sh or the build steps first.")
    catalog = json.loads((folder / "catalog.json").read_text(encoding="utf-8"))
    tests = collect(os.environ.get("SMOKE_FILE"))
    only = os.environ.get("SMOKE_ONLY")   # e.g. SMOKE_ONLY=stamp runs just the tests with "stamp" in the name
    if only: tests = [(n, f) for n, f in tests if only in n]
    if os.environ.get("SMOKE_FILE") is not None and not tests:
        raise SystemExit(f"No browser tests match SMOKE_FILE={os.environ['SMOKE_FILE']} and SMOKE_ONLY={only}.")
    server = serve(folder)
    failed = []
    with sync_playwright() as p:
        engine = getattr(p, os.environ.get("SMOKE_ENGINE", "chromium"))
        browser = engine.launch(channel="chrome" if os.environ.get("SMOKE_CHROME") else None)
        site = Site(browser, f"http://127.0.0.1:{server.server_address[1]}")
        site.folder = folder   # the built site, for tests that depend on what was built (Field notes posts)
        for name, fn in tests:
            label = re.sub(r"^t_", "", name).replace("_", " ")
            site.errors = []
            site.intake.mode = "up"   # a test that fails halfway can't leave the fake intake down for every test after it
            site.intake.unknown = []
            site.missing = set()
            try:
                fn(site, catalog)
                if site.intake.unknown:
                    raise AssertionError("asked Intake for a route it doesn't have: " + "; ".join(sorted(set(site.intake.unknown))[:3]))
                if site.errors:
                    raise AssertionError("browser errors: " + "; ".join(sorted(set(site.errors))[:3]))
                print(f"  ok    {label}")
            except Exception as e:  # noqa: BLE001  every failure gets reported, not just the first
                failed.append(label)
                print(f"  FAIL  {label}\n        {str(e).splitlines()[0] if str(e) else type(e).__name__}")
                if os.environ.get("SMOKE_TRACE"):
                    import traceback; traceback.print_exc()
            for ctx in browser.contexts:
                ctx.close()
        browser.close()
    server.shutdown()
    if failed:
        raise SystemExit(f"{len(failed)} of {len(tests)} browser tests failed.")
    print(f"All {len(tests)} browser tests passed.")


if __name__ == "__main__":
    main()

