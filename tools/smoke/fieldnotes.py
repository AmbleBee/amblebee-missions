"""Browser tests: Field notes, the blog: the list, topics, posts at their own address, safe formatting, drafts, the Intake
being down, built posts, no JavaScript, and its links (site/js/fieldnotes.js, tools/build_fieldnotes.py).

Run just these: SMOKE_FILE=fieldnotes python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
from smoke.harness import DESKTOP, PHONE
from smoke.fake_intake import FakeIntake, INTAKE


# ---------- Field notes, the blog: /fieldnotes/ and each post, read live from the intake ----------
def fn_mission(catalog):
    m = catalog["missions"][0]
    FakeIntake.FN_POSTS[1]["blocks"][5]["mission"] = m["id"]
    return m


def t_fieldnotes_list_pinned_search_and_topics(site, catalog):
    page = site.open("/fieldnotes/")
    page.wait_for_selector(".fn-feat")
    assert "Our first fall" in page.inner_text(".fn-feat h2") and "Pinned" in page.inner_text(".fn-feat")
    assert page.locator(".fn-feat img").get_attribute("src") == INTAKE + "/fieldnotes/photo/aaa.png"
    titles = page.locator("#fn-list .fn-card h3").all_inner_texts()
    assert titles == ["Five rainy-day dates that beat the couch", "The camera, take three"], titles
    assert page.locator("#fn-list .fn-card").first.get_attribute("href") == "/fieldnotes/rainy-day-dates/"
    assert page.locator("#fn-list .fn-ph").count() == 1          # no cover or header: a placeholder picture
    pic = page.locator("#fn-list .fn-card").first.locator(".fn-pic").bounding_box()
    assert page.locator("#fn-list .fn-card .fnh").count() == 1 and pic["width"] > 200 and pic["height"] > 100, pic   # the header shows on its card
    sizes = page.evaluate("[...document.querySelectorAll('.fnh img.bg')].map(i => [i.getAttribute('width'), i.getAttribute('height')])")
    assert sizes and all(w == "1200" and h == "630" for w, h in sizes), f"every backdrop says its size, so its space is kept: {sizes}"
    bg = page.locator("#fn-list .fn-card .fnh img.bg").bounding_box()
    assert abs(bg["width"] - pic["width"]) < 2 and abs(bg["height"] - pic["height"]) < 2, (bg, pic)   # and still fills the header
    assert page.locator("#fn-more").is_hidden(), "no 'See more posts' when there aren't any"
    assert page.inner_text("#fn-count") == "3 posts", "everything's showing: just the count"
    assert page.locator(".fn-chip").all_inner_texts() == ["All", "Dates", "Hive", "Oregon", "Site updates"]
    page.focus('.fn-chip:has-text("Hive")')
    page.keyboard.press("Enter")                       # from the keyboard: the posts change, focus stays on the topic
    page.wait_for_function("() => document.querySelectorAll('#fn-list .fn-card').length === 1")
    assert page.evaluate("document.activeElement.matches('.fn-chip[aria-pressed=true]') && document.activeElement.textContent === 'Hive'"), \
        "the topic just picked keeps focus"
    assert page.locator(".fn-feat").is_hidden() and "topic=Hive" in page.url
    assert page.inner_text("#fn-latest") == "Matching posts"
    page.click('.fn-chip:has-text("All")')
    page.wait_for_selector(".fn-feat")
    page.fill("#fn-search", "theater")
    page.wait_for_function("() => document.querySelectorAll('#fn-list .fn-card').length === 1 && document.querySelector('#fn-feature').hidden")
    assert page.inner_text("#fn-list .fn-card h3") == "Five rainy-day dates that beat the couch"
    page.fill("#fn-search", "zzz-nothing")
    page.wait_for_selector(".fn-empty")
    page.click(".fn-empty button")
    page.wait_for_selector(".fn-feat")
    assert page.input_value("#fn-search") == ""


def t_fieldnotes_see_more_posts(site, catalog):
    """The list shows a page of posts at a time (12 on the real intake; 1 here) with one wide See more posts button,
    and the pinned post above the grid doesn't use up a place in it."""
    site.intake.FN_PAGE = 1
    try:
        page = site.open("/fieldnotes/")
        page.wait_for_selector(".fn-feat")
        assert page.locator("#fn-list .fn-card h3").all_inner_texts() == ["Five rainy-day dates that beat the couch"]
        assert page.inner_text("#fn-count") == "Showing 2 of 3"
        more = page.locator("#fn-more")
        assert more.is_visible() and more.inner_text() == "See more posts"
        grid = page.locator("#fn-list").bounding_box()
        assert abs(more.bounding_box()["width"] - grid["width"]) < 2, "as wide as the grid"
        more.click()
        page.wait_for_function("() => document.querySelectorAll('#fn-list .fn-card').length === 2")
        assert page.locator("#fn-list .fn-card h3").all_inner_texts()[1] == "The camera, take three"
        assert more.is_hidden() and page.inner_text("#fn-count") == "3 posts"
        page.click("#fn-order")                    # oldest first: no pinned card, so one a page
        page.wait_for_function("() => document.querySelector('#fn-count').textContent === 'Showing 1 of 3'")
        assert page.locator(".fn-feat").is_hidden() and more.is_visible()
    finally:
        site.intake.FN_PAGE = FakeIntake.FN_PAGE


def t_fieldnotes_post_opens_at_its_own_address(site, catalog):
    m = fn_mission(catalog)
    page = site.open("/fieldnotes/rainy-day-dates/")
    page.wait_for_selector(".fn-post h1")
    assert page.inner_text(".fn-post h1") == "Five rainy-day dates that beat the couch"
    assert page.locator("#nf").is_hidden()                        # the "page not found" words never show
    assert page.title().startswith("Five rainy-day dates")
    meta = page.text_content(".fn-post .fn-meta")   # the words, not the small capitals they show in
    assert page.inner_text(".fn-dek.lift .fn-dek-sum") == "Indoor ideas for wet weekends."   # the summary in its card under the header
    assert "Posted November 12, 2026" in meta and "Last edited November 15, 2026" in meta and "4 min read" in meta, meta
    assert page.locator(".fn-prose h2").inner_text() == "1. The old theater"
    assert page.locator(".fn-gallery figure").count() == 3 and page.locator(".fn-gallery figcaption").all_inner_texts() == ["The marquee", "Row F"]
    assert page.locator(".fn-quote").count() == 1 and page.locator(".fn-prose li").count() == 2
    card = page.locator(".fn-mission")
    assert card.count() == 1, "a mission no longer on the site is left out"
    assert card.get_attribute("href") == f"/missions/{m['id']}/" and m["name"] in card.inner_text()
    assert page.locator(".fn-post .fn-tags a").first.get_attribute("href") == "/fieldnotes/?topic=Dates"
    assert page.locator(".fn-draft").count() == 0


def t_fieldnotes_post_formatting_is_safe(site, catalog):
    page = site.open("/fieldnotes/first-fall/")
    page.wait_for_selector(".fn-prose p")
    p = page.locator(".fn-prose p").first
    assert p.locator("strong").inner_text() == "there"
    assert p.locator("s").inner_text() == "don't" and "~~" not in p.inner_text()
    assert page.inner_text(".fn-prose h2") == "A ~~plain~~ heading"   # headings stay plain words
    assert p.locator("a").count() == 1 and p.locator("a").get_attribute("href") == "/safety/"
    assert "[evil](javascript:alert(1))" not in p.inner_text() and "evil" in p.inner_text()


def t_fieldnotes_draft_preview_and_missing_post(site, catalog):
    page = site.open("/fieldnotes/holiday-gifts/?preview=tok")
    page.wait_for_selector(".fn-draft")
    assert "Not published yet" in page.inner_text(".fn-post .fn-meta")
    img = page.locator(".fn-gallery img")
    assert img.get_attribute("src").endswith("/fieldnotes/photo/eee.png?preview=tok")
    page.wait_for_function("() => document.querySelector('.fn-gallery img').naturalWidth === 1")
    page = site.open("/fieldnotes/holiday-gifts/")
    page.wait_for_selector(".fn-post h1")
    assert page.inner_text(".fn-post h1") == "This post isn't here"
    site.missing.add("/no-such-page/")
    page = site.open("/no-such-page/")
    page.wait_for_selector("#nf h1")
    assert "doesn't go anywhere" in page.inner_text("#nf h1") and page.locator(".fn-post").count() == 0


def built_posts(site):
    """The Field notes posts this site was built with (data/fieldnotes/, sent by the intake): their folder names."""
    return sorted(f.parent.name for f in (site.folder / "fieldnotes").glob("*/index.html"))


def t_fieldnotes_when_the_intake_is_down(site, catalog):
    site.intake.mode = "down"
    try:
        page = site.open("/fieldnotes/")
        page.wait_for_function("() => !document.querySelector('#fn-list').hasAttribute('aria-busy')")
        if built_posts(site):   # the cards it was built with stay, 12 at a time like the live list
            assert page.locator("#fn-list .fn-card").count() == min(12, len(built_posts(site))) and page.locator(".fn-empty").count() == 0
            assert page.locator("#fn-more").is_hidden() == (len(built_posts(site)) <= 12)
        else:
            assert "couldn't load" in page.inner_text(".fn-empty")
        page = site.open("/fieldnotes/rainy-day-dates/")
        page.wait_for_selector(".fn-post h1")
        assert page.inner_text(".fn-post h1") == "This post couldn't load"
    finally:
        site.intake.mode = "up"


def t_fieldnotes_built_posts_open_without_the_intake(site, catalog):
    """Each published post is a real page (tools/build_fieldnotes.py): its words and its photos (small copies on this
    site) are there even when the intake is down."""
    posts = built_posts(site)
    if not posts:
        return   # nothing published yet when this was built
    site.intake.mode = "down"
    try:
        page = site.open(f"/fieldnotes/{posts[0]}/")
        page.wait_for_selector(".fn-post h1")
        assert page.locator("#fn-static").count() == 1 and page.locator(".fn-prose").count() == 1
        assert "couldn't load" not in page.inner_text(".fn-post") and "isn't here" not in page.inner_text(".fn-post")
        page.wait_for_timeout(500)
        assert page.evaluate("[...document.querySelectorAll('.fn-gallery img')].every(i => i.src.includes('/fn-photos/') && i.naturalWidth > 0)"), \
            "every photo in a built post comes from this site"
        assert page.locator(".fn-photo-miss").count() == 0
        assert page.evaluate("[...document.querySelectorAll('.fnh img.bg')].every(i => i.getAttribute('width') && i.getAttribute('height'))"), \
            "built backdrops say their size too"
    finally:
        site.intake.mode = "up"
    page = site.open(f"/fieldnotes/{posts[0]}/")   # the intake says that post doesn't exist (its fake has other posts)
    page.wait_for_function("() => /isn't here/.test(document.querySelector('.fn-post').innerText)")


def t_fieldnotes_list_without_javascript(site, catalog):
    """With scripts off, the built list is just posts: no button that does nothing, nothing left saying it's loading."""
    ctx = site.browser.new_context(viewport=DESKTOP, java_script_enabled=False)
    page = ctx.new_page()
    page.goto(site.base + "/fieldnotes/")
    assert page.locator("[aria-busy=true]").count() == 0, "nothing stays marked busy"
    assert page.locator("#fn-order").is_hidden(), "the sort button needs the script, so it waits for it"
    unnamed = page.evaluate("""[...document.querySelectorAll('button, a[href], input, select')].filter(e => e.offsetParent !== null
      && !(e.getAttribute('aria-label') || e.textContent.trim() || (e.labels && e.labels.length) || e.title)).map(e => e.outerHTML.slice(0, 80))""")
    assert not unnamed, f"every visible control has a name: {unnamed}"


def t_fieldnotes_is_in_the_header_menu_and_footer(site, catalog):
    page = site.open("/about/")
    assert page.locator('.menu-panel a[href="/fieldnotes/"]').count() == 1
    bar = page.eval_on_selector_all(".top nav > a:not(.nav-profile)", "els => els.map(e => e.getAttribute('href'))")
    assert bar[:2] == ["/about/", "/fieldnotes/"], f"Field notes sits in the header, right after About: {bar}"
    assert page.locator('.foot a[href="/fieldnotes/"]').count() == 1
    page = site.open("/fieldnotes/", viewport=PHONE)
    page.wait_for_selector(".fn-feat")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "nothing wider than a phone"
