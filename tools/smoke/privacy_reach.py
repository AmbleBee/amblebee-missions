"""Browser tests: which pages may reach Intake, that a local preview never calls the live Intake, that count.js stays
quiet off the real site, and the profile pages' shared tabs (site/js/util.js, site/js/count.js, site/js/metabs.js).

Run just these: SMOKE_FILE=privacy_reach python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
import sys
from datetime import datetime, timedelta

from smoke.harness import DESKTOP, ROOT, TIMEOUT_MS
from smoke.fake_intake import INTAKE


def t_every_page_may_reach_intake(site, catalog):
    """Every page gets the same <head> start from tools/build_pages.py (the homepage and the Bee trail too): the
    security policy must let the page reach amblebee-intake, and the shared helpers (util.js) must load before
    any other script, or profile sync, feedback and votes break."""
    for path in ("/", "/roadmap.html", f"/missions/{catalog['missions'][0]['id']}/", "/poll/", "/contribute/", "/vote/new/", "/me/plans/"):
        page = site.open(path)
        csp = page.get_attribute("meta[http-equiv='Content-Security-Policy']", "content") or ""
        assert "https://amblebee-intake.tail58116.ts.net" in csp.split("connect-src", 1)[-1].split(";", 1)[0], path
        srcs = page.eval_on_selector_all("script[src]", "ss => ss.map(s => s.getAttribute('src').split('?')[0])")
        first = next(i for i, x in enumerate(srcs) if x.startswith("/js/") or x.startswith("js/"))
        assert srcs[first] == "/js/util.js", (path, srcs)
        assert page.evaluate("typeof window.AmbleUtil.el") == "function", path


def t_local_preview_never_calls_the_live_intake(site, catalog):
    """tools/preview.sh builds with --intake off: the page's calls stay on the preview server, and the security policy
    doesn't allow the live Intake at all, so trying forms on your computer sends nothing to it (Field notes photos,
    which are only fetched, still show)."""
    import importlib
    sys.path.insert(0, str(ROOT / "tools"))
    import build_pages as bp
    live_head = bp.SHARED_HEAD.split("\n", 1)[0]
    bp.use_intake("off")
    off_head = bp.SHARED_HEAD.split("\n", 2)
    importlib.reload(bp)   # back to the live settings for anything else in this process
    html_ = (site.folder / "contribute" / "index.html").read_text(encoding="utf-8")
    assert live_head in html_
    html_ = html_.replace(live_head, off_head[0] + "\n" + off_head[1])
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    ctx.route(site.base + "/contribute/", lambda r: r.fulfill(status=200, content_type="text/html", body=html_))
    page = ctx.new_page()
    seen = []
    page.on("request", lambda r: seen.append(r.url))
    page.goto(site.base + "/contribute/")
    page.wait_for_timeout(1500)
    assert page.evaluate("window.AmbleUtil.API") == site.base + "/intake-off"
    assert not [u for u in seen if u.startswith(INTAKE)], [u for u in seen if u.startswith(INTAKE)]
    assert [u for u in seen if "/intake-off/" in u], "the page still tries the intake, on the preview server"
    csp = page.get_attribute("meta[http-equiv='Content-Security-Policy']", "content")
    assert INTAKE not in csp.split("connect-src", 1)[1].split(";", 1)[0] and INTAKE in csp.split("img-src", 1)[1].split(";", 1)[0]


def t_count_js_stays_quiet_off_the_real_site(site, catalog):
    """count.js loads on every page, but only counts on amblebee.com: test browsers and previews send nothing, not even
    for the first page a visit opens. The same pages served as amblebee.com do count, so the test can see a hit."""
    sent = []
    watch = lambda page: page.on("request", lambda r: sent.append(r.url) if r.url.startswith(INTAKE + "/hit") else None)
    page = site.open("/", watch=watch)
    page.wait_for_load_state("load")
    assert page.locator("script[src^='/js/count.js']").count() == 1
    page.goto(site.base + f"/missions/{catalog['missions'][0]['id']}/")
    page.wait_for_load_state("load")
    page.wait_for_timeout(300)
    assert not sent, sent
    assert not site.intake.hits, site.intake.hits
    assert page.evaluate("typeof window.ambleTrack") == "function", "the site's own actions still work"

    # The control: the built pages at https://amblebee.com, in a browser that doesn't say it's automated. The first
    # load sends one hit, so an empty list above means nothing was sent, not that the test wasn't looking.
    ua = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce", user_agent=ua)
    ctx.route(INTAKE + "/**", site.intake.handle)
    ctx.route("https://amblebee.com/**", lambda r: r.fulfill(response=r.fetch(url=r.request.url.replace("https://amblebee.com", site.base, 1))))
    ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => false})")
    real = ctx.new_page()
    real.set_default_timeout(TIMEOUT_MS)
    asked = []   # every request to /hit, with its method: a CORS check (OPTIONS) may come before the hit itself
    real.on("request", lambda r: asked.append(f"{r.method} {r.resource_type}") if r.url.startswith(INTAKE + "/hit") else None)
    real.goto("https://amblebee.com/")
    deadline = datetime.now() + timedelta(seconds=10)
    posts = lambda: [a for a in asked if a.startswith("POST")]
    while not posts() and datetime.now() < deadline:
        real.wait_for_timeout(100)
    real.wait_for_timeout(300)
    assert posts(), f"the first page load on amblebee.com sent no hit: {asked}"
    # The page view is the hit with a page (p); the home page can also count what it does, like the mission it opens.
    # WebKit doesn't show a beacon's body, so there the hits are counted but not read.
    if any(site.intake.hits):
        views = [h for h in site.intake.hits if "p" in h]
        assert len(views) == 1 and views[0]["p"] == "/", site.intake.hits


def t_profile_pages_share_tabs(site, catalog):
    """Your profile's six pages share one top with tabs; Plans counts dated plans to come, Saved for later what's saved."""
    page = site.open("/me/plans/")
    tabs = page.locator(".me-tabs .me-tab")
    assert tabs.all_inner_texts() == ["Stamps", "Plans", "Saved for later", "Messages", "Votes", "Settings"], tabs.all_inner_texts()
    assert page.inner_text('.me-tab[aria-current="page"]').startswith("Plans") and page.inner_text("h1") == "My plans"
    assert page.locator(".me-tab-n:visible").count() == 0, "no plans yet: no count"
    m = catalog["missions"][0]
    page.evaluate("m => window.AmbleDone.addPlan({mission: m.full_id, slug: m.id, name: m.name}, '', '')", m)
    page.wait_for_function("""() => document.querySelector('[data-tab="saved"] .me-tab-n').textContent === '1'
                                    && document.querySelector('[data-tab="plans"] .me-tab-n').hidden""")
    assert "1 mission saved for later" in page.inner_text(".plans-app"), "My plans points to Saved for later"
    page.click('.me-tab[data-tab="saved"]')
    page.wait_for_url("**/me/saved/")
    assert page.inner_text('.me-tab[aria-current="page"]').startswith("Saved for later") and page.inner_text("h1") == "Saved for later"
    page.wait_for_selector(".saved-app .plan-item")
    assert m["name"] in page.inner_text(".saved-app .plan-item")
    page.click('.me-tab[data-tab="settings"]')
    page.wait_for_url("**/me/settings/")
    assert page.inner_text('.me-tab[aria-current="page"]') == "Settings"
