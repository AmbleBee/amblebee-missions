"""Build plain web pages for search engines and shared links, from the live missions only.

    python tools/build_pages.py --out _site

Writes, inside the built site:
    search/index.html            Search: start with a place, every live mission in one list, and the posts and FAQ
                                 answers its All and Field notes scopes search (built in, so nothing typed is sent)
    missions/, missions/all/     the old Every mission and All missions addresses: small pages that send you to Search
    <collection>/index.html      missions gathered by idea ("Rainy Day Date Ideas"), from collections.yaml
    packs/<pack>/index.html      one pack's missions, under its icon, description and long "about" text
    missions/<id>/index.html     one mission, with its own title, preview, structured data and nearby missions
    about/, safety/, privacy/, contact/, suggest/, report/, status/  written in pages/, wrapped in the same header and footer
                                 (report/ and status/ are noindex and left out of the sitemap)
    fieldnotes/<post>/index.html one Field notes post, from data/fieldnotes/ (sent by AmbleBee Intake; tools/build_fieldnotes.py)
    404.html                     shown by GitHub Pages for any address that doesn't exist
    sitemap.xml, robots.txt      with each page's last-changed date from git, when there's a full checkout
    cards/cards.json             what each share card says; tools/build_cards.py then draws them

Finally it adds a version to every script and stylesheet link (style.css?v=1a2b...), so visitors get new
files as soon as a deploy lands. Drafts never get a page. URLs use the mission id, which is permanent (SCHEMA.md), so moving a mission
to another pack doesn't break its link. Runs after the site is copied; a failure here stops the deploy.
"""
# Contents. Grep for the quoted text, then read only that range (this file is too long to read whole):
#   Settings and tables     "BASE = ", "CSP = ", "SHARED_HEAD = ", "INFO_PAGES = " (pages/<name>.html pages), "WIDE_PAGES = ",
#                           "NOINDEX_PAGES = ", "PAGE_PATHS = ", "CARD_EYEBROW = ", "MODE = " (labels, as in site/js/core.js)
#   Page shell              "def nav_html(" (header and menus), "def page(" (every page's <head> and layout),
#                           "SOCIAL = " and "def footer_html(" (the footer), "ME_TABS = " and "def profile_page(" (Your profile tabs)
#   Mission page parts      "def mission_html(", "def about_html(", "def checked_html(", "NEAR_NOTE = ", "def nearby_missions("
#   Pack page parts         "def welcome_html(", "def tier_card(", "def suggest_nudge(", "def pack_heading(", "def mini_map("
#   Collections and vibes   "def load_collections(", "VIBE_ICONS = ", "def vibes_html(", "def ideas_html(", "def vibe_card("
#   Build steps, in order, inside "def build_pages(":
#     mission pages "    for m in missions:", pack pages "    for p in packs:", "    # programs (", idea pages
#     "    for c in collections:   #", "    # Field notes posts", "    # Search (/search/)", "    # The old addresses",
#     info pages "    for name, (title, desc) in INFO_PAGES", "404.html", sitemap "sitemap.xml", home and roadmap
#     "<!--shared-head-->", then "version_files(" (the ?v= versions on scripts and stylesheets)
# Comments only: nothing here changes what is built.
import argparse
import datetime
import hashlib
import html
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, urlencode

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_cards import look_version  # noqa: E402
from build_catalog import build  # noqa: E402
from build_icons import load as load_icons  # noqa: E402
import build_fieldnotes as fieldnotes  # noqa: E402
import build_programs  # noqa: E402
import state_borders  # noqa: E402
from missions_lib import MISSION_LINK, PACK_TIERS, TIER_INVITE, load_catalog, load_programs, pack_tier, tier_place  # noqa: E402

BASE = "https://amblebee.com"
SITE_NAME = "AmbleBee"
NEARBY = 3         # "More missions nearby" at the bottom of each mission page: one full row on a computer
META_MAX = 158     # Google cuts search snippets off at about this many characters
COLLECTION_MIN = 8 # a collection page (collections.yaml) is built and linked once it has this many live missions
NEARBY_KM = 160    # about 100 miles; past that, a mission page shows more from its own pack instead
OG_IMAGE = {"url": f"{BASE}/og-image.png?v=3",   # for pages without their own share card; the same as site/index.html
            "alt": "AmbleBee: date ideas and adventures near you. A sealed envelope with a honey wax seal, and a bee flying off to deliver it"}
LIVE_INTAKE = "https://amblebee-intake.tail58116.ts.net"   # AmbleUtil.API in site/js/util.js
CSP = f"default-src 'self'; script-src 'self' https://www.googletagmanager.com; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: {LIVE_INTAKE} https://www.googletagmanager.com https://*.google-analytics.com; connect-src 'self' {LIVE_INTAKE} https://www.googletagmanager.com https://*.google-analytics.com https://*.google.com; object-src 'none'; base-uri 'self'; form-action 'self'"  # the Google hosts are for the optional stats in site/js/stats.js; amblebee-intake is the server behind the forms, profiles, votes and Field notes, whose photos it also serves (AmbleUtil.API in site/js/util.js)
# Every page's <head> starts with this: generated pages here, and site/index.html and site/roadmap.html at their
# <!--shared-head--> line, so the security policy and the site-wide scripts are written once. util.js comes first:
# the other scripts use its helpers.
SHARED_HEAD = (f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n'
               '<script src="/nav.js" defer></script>\n'
               '<script src="/js/util.js" defer></script>\n'
               '<script src="/js/stats.js" defer></script>\n'
               '<script src="/js/count.js" defer></script>\n'
               '<script src="/js/current.js" defer></script>')   # the "On a mission" bar, on every page


def use_intake(where):
    """A local preview's pages talk to `where` instead of the live Intake: "off" (calls stay on the preview server, so
    nothing leaves your computer) or a local Intake such as http://127.0.0.1:8000. Changes the security policy and adds
    <meta name="amble-intake">, which site/js/util.js reads. GitHub's build never calls this."""
    global CSP, SHARED_HEAD
    where = (where or "").strip().rstrip("/")
    if where != "off" and not re.fullmatch(r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d{1,5})?", where):
        raise SystemExit(f"--intake must be off or a local address like http://127.0.0.1:8000, not {where!r}")
    # connect-src (forms, counts, profiles) loses the live Intake; img-src keeps it for published Field notes photos
    head, connect = CSP.split("connect-src", 1)
    CSP = head.replace("img-src 'self'", "img-src 'self'" + ("" if where == "off" else " " + where)) + "connect-src" + \
        connect.replace(" " + LIVE_INTAKE, "" if where == "off" else " " + where, 1)
    SHARED_HEAD = (f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n'
                   f'<meta name="amble-intake" content="{where}">\n' + SHARED_HEAD.split("\n", 1)[1])

# a pack page's filters and sorting (site/js/packfilter.js): the homepage's own rules from core.js and filters.js
PACK_FILTER_SCRIPTS = ('<script src="/js/core.js" defer></script>\n'
                       '<script src="/js/filters.js" defer></script>\n'
                       '<script src="/js/packfilter.js" defer></script>\n')

# the same "Report a problem" page as site/js/core.js: opens with the mission's id and name already filled in
REPORT_PAGE = "/report/"
INFO_PAGES = {   # pages/<name>.html holds the words; edit those, not this
    "about": ("About", "How AmbleBee started, where the missions came from, and where the camera and Hive are going."),
    "safety": ("Safety", "How to stay safe on an AmbleBee mission, and what's up to you."),
    "privacy": ("Privacy", "What AmbleBee keeps, what stays on your device, and what goes to Google or GitHub."),
    "contact": ("Contact", "How to reach AmbleBee: report a problem, suggest a place, or ask for a change."),
    "faq": ("Questions and answers", "Quick answers about AmbleBee missions, suggesting a place, what each status means, and your information."),
    "contribute": ("Contribute", "Vote in AmbleBee polls, suggest a mission, or report a problem."),
    "fieldnotes": ("Field notes", "The AmbleBee blog: mission round-ups, how the missions get made, and progress on the camera and the Hive."),
    "suggest": ("Suggest a mission", "Know a great date spot or adventure? Suggest it for AmbleBee and it might become a mission."),
    "suggest-idea": ("Share an idea", "Tell AmbleBee about a date spot or adventure you love, in your own words."),
    "suggest-mission": ("Build a mission", "Build a full AmbleBee mission step by step, with tips along the way."),
    "report": ("Report a problem", "Tell AmbleBee about a closed place, a wrong pin, or anything off with a mission."),
    "status": ("Submission status", "Check where your AmbleBee suggestion or report is at."),
    "me": ("Your profile", "Your AmbleBee stamp book and the missions you've marked done, kept on your own device."),
    "me-settings": ("Profile settings", "Your stamp details, missions set aside and a copy of your AmbleBee profile, kept on your own device."),
    "me-plans": ("My plans", "The missions you've added to your calendar, and whether you went."),
    "me-saved": ("Saved for later", "The missions you've starred to do some day, waiting until you pick a day."),
    "me-messages": ("Messages", "Your conversations with AmbleBee, with our replies."),
    "me-votes": ("Voting", "The votes you've started with friends, and the ones you've joined."),
    "poll": ("AmbleBee poll", "Help AmbleBee decide what comes next. Cast your vote!"),
    "vote": ("You're invited to vote!", "Help your crew pick the plan. Cast your vote!"),
    "vote-new": ("Start a vote", "Pick a few AmbleBee missions, send your friends a link, and everyone votes."),
    "map": ("Mission map", "Where the AmbleBee missions are: every state by how many it has, and each state as a honeycomb of areas."),
}
WIDE_PAGES = {"contribute": "page-wide contribute", **{n: "page-wide pg" for n in ("about", "contact", "faq", "privacy", "safety")},
              "fieldnotes": "page-wide pg fieldnotes", "map": "page-wide pg",
              **{n: "page-wide pg me-page" for n in ("me", "me-plans", "me-saved", "me-messages", "me-votes", "me-settings")}}   # laid out across the full width, not as a column of text
NOINDEX_PAGES = {"suggest", "report", "status", "me", "me-settings", "me-plans", "me-saved", "me-messages", "me-votes", "vote", "vote-new", "poll"}   # useful only through a link: kept out of search engines and the sitemap
PAGE_PATHS = {"suggest-idea": "/suggest/idea/", "suggest-mission": "/suggest/mission/", "me-settings": "/me/settings/", "me-plans": "/me/plans/", "me-saved": "/me/saved/", "me-messages": "/me/messages/", "me-votes": "/me/votes/", "vote": "/vote/", "vote-new": "/vote/new/", "poll": "/poll/"}   # pages/<name>.html → this address

# the small line above the title on each info page's share card
CARD_EYEBROW = {"about": "Our story", "safety": "Before you go", "privacy": "Your info", "contact": "Say hello", "faq": "Quick answers",
                "contribute": "Help shape AmbleBee", "fieldnotes": "The AmbleBee blog", "suggest": "Know a great spot?", "report": "Help keep it accurate", "status": "Your submission",
                "suggest-idea": "Know a great spot?", "suggest-mission": "Know a great spot?", "me": "Your profile", "me-settings": "Your profile", "me-plans": "Your profile", "me-saved": "Your profile", "me-messages": "Your profile", "me-votes": "Your profile", "vote": "Votes with friends", "vote-new": "Votes with friends", "poll": "AmbleBee poll", "map": "Where the missions are"}

# the same wording as the labels at the top of site/js/core.js
MODE = {"date": "Date", "adventure": "Adventure", "both": "Date or adventure"}
DURATION = {"short": "1-3 hours", "half-day": "Half day", "all-day": "All day"}
EFFORT = {"easy": "Easy", "moderate": "Moderate", "hard": "Hard"}
COST = {"free": "Free", "$": "Under $20", "$$": "$20-60", "$$$": "Over $60"}
SETTING = {"indoor": "Indoors", "outdoor": "Outdoors", "either": "Indoors or out"}
TIME = {"morning": "Best in the morning", "daytime": "Daytime", "evening": "Best in the evening", "night": "At night"}
CHECK = {"hours": "opening hours", "tickets": "tickets", "reservation": "a reservation",
         "conditions": "weather and trail conditions", "seasonal": "whether it's open this season"}  # in display order
WHO = {"solo": "just you", "friends": "friends", "family": "family", "kids": "kids"}
DISCOUNT = {"senior": "seniors", "military": "military and veterans", "first-responder": "first responders",
            "healthcare": "healthcare workers", "educator": "teachers and educators", "student": "students",
            "government": "government employees", "local": "local residents", "birthday": "birthdays"}

esc = lambda v: html.escape(str(v), quote=True)  # noqa: E731


def join(parts):
    parts = list(parts)
    if len(parts) < 2:
        return "".join(parts)
    comma = ", and " if len(parts) > 2 or any(" and " in p for p in parts) else " and "
    return ", ".join(parts[:-1]) + comma + parts[-1]


def icon(markup, size):
    return (f'<svg aria-hidden="true" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">{markup}</svg>')


def nav_html(current=""):
    """The one site menu, on every page: links on computers with a More menu, one Menu button on phones."""
    # About and Field notes side by side: both are "more about AmbleBee"
    main = [("/about/", "About"), ("/fieldnotes/", "Field notes"), ("/roadmap.html", "Bee trail"), ("/search/#search", "Search"),
            ("/contribute/", "Contribute")]
    extra = [("/map/", "Mission map"), ("/safety/", "Safety"), ("/privacy/", "Privacy"), ("/faq/", "FAQ"), ("/contact/", "Contact")]

    # When the links don't fit beside the logo, site/nav.js folds them into More, highest number first; 0 never folds
    FOLD = {"Bee trail": 6, "Field notes": 5, "About": 4, "Search": 2}
    # The page each link opens, as page() names it in current=, so that link shows as "you are here" (aria-current).
    # Search (a magnifier and the word) opens the Search page with the cursor in its box (site/js/packfilter.js).
    HERE = {"/about/": "about", "/fieldnotes/": "fieldnotes", "/search/#search": "search",
            "/roadmap.html": "roadmap", "/contribute/": "contribute", "/map/": "map", "/safety/": "safety",
            "/privacy/": "privacy", "/faq/": "faq", "/contact/": "contact"}

    def link(href, text, cls=""):
        cls = " nav-share" if cls != "phone-only" and text == "Contribute" else cls
        here = ' aria-current="page"' if HERE.get(href) == current else ""
        fold = f' data-fold="{FOLD[text]}"' if text in FOLD else ""
        label = f'{icon(UI_ICON["search"], 18)}<span>{text}</span>' if text == "Search" else text
        cls = (cls + " nav-search").strip() if text == "Search" else cls
        attr = f' class="{cls.strip()}"' if cls else ""
        return f'<a href="{href}"{attr}{fold}{here}>{label}</a>'
    burger = ('<svg class="menu-burger" aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
              'stroke-width="2.6" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg>')
    # Profile: your stamp book and missions (/me/) and their settings (/me/settings/), one tap away on every page.
    # With a saved profile it's also the way in: a profile link opens /me/#<key> (docs/systems/profiles.md).
    mine = ' aria-current="page"' if current in ("me", "me-settings", "me-plans", "me-saved", "me-messages", "me-votes") else ""
    profile = (f'<a class="nav-profile" href="/me/" title="Profile"{mine}><svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" '
               'fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
               '<circle cx="12" cy="8" r="4"/><path d="M4.5 20.5c1.2-4 4.2-6 7.5-6s6.3 2 7.5 6"/></svg><span class="sr">Profile</span></a>')
    return (f'<nav aria-label="Main">{"".join(link(h, t) for h, t in main)}{profile}'
            f'<details class="menu"><summary>{burger}<span class="menu-phone">Menu</span><span class="menu-wide">More</span></summary>'
            f'<div class="menu-panel">{"".join(link(h, t, "phone-only") for h, t in main)}{"".join(link(h, t) for h, t in extra)}</div>'
            '</details></nav>')


def faq_jsonld(body, path):
    """pages/faq.html as FAQPage data for search engines: each question is a <details class="faq-item">, its <summary>
    the question and its <div class="faq-a"> the answer."""
    strip = lambda t: " ".join(html.unescape(re.sub(r"<[^>]+>", " ", t)).split())  # noqa: E731
    items = []
    for q, a in re.findall(r'<details class="faq-item"[^>]*>\s*<summary>(.*?)</summary>\s*<div class="faq-a">(.*?)</div>\s*</details>', body, re.S):
        answer = re.sub(r"\s+([.,:;!?])", r"\1", strip(a))
        items.append({"@type": "Question", "name": strip(q), "acceptedAnswer": {"@type": "Answer", "text": answer}})
    return {"@context": "https://schema.org", "@type": "FAQPage", "url": BASE + path, "mainEntity": items}


SHARED_BY_LINK = {"/poll/", "/vote/"}

# The link-preview pictures for polls and votes: the same for every poll and every vote, so they're drawn once
# (tools/vote-preview.html and tools/vote-preview-friends.html, by tools/draw_vote_previews.py) and kept in site/.
POLL_PIC = ("vote-preview.png", "AmbleBee poll: Your vote matters! Help us pick the next big thing. Three option cards, the first one ticked")
FRIENDS_PIC = ("vote-preview-friends.png", "You're invited to vote! Help your crew pick the plan. Three mission cards ranked 1st, 2nd and tap")
VOTE_PREVIEWS = {"poll": POLL_PIC, "contribute": POLL_PIC, "vote": FRIENDS_PIC, "vote-new": FRIENDS_PIC}


def page(title, description, path, main, jsonld, brand, extra_script="", current="", image=None, canonical=True):
    url = BASE + path
    if 'class="card"' in main and "/js/done.js" not in main + extra_script:
        extra_script += ('<script src="/js/done.js" defer></script>\n'      # the "Done" chip on cards of missions you've done
                         '<script src="/js/profile.js" defer></script>\n')  # kept up to date with the profile
    image = image or OG_IMAGE
    # pages shared with a ?p= or ?v= link: no og:url, so a link preview (Discord, iMessage) opens the poll or vote that was shared
    og_url = "" if path in SHARED_BY_LINK else f'<meta property="og:url" content="{esc(url)}">\n'
    data = json.dumps(jsonld, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
{SHARED_HEAD}
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="theme-color" content="#EFE7D8" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#211B16" media="(prefers-color-scheme: dark)">
{f'<link rel="canonical" href="{esc(url)}">' + chr(10) if canonical else ""}<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{SITE_NAME}">
{og_url}<meta property="og:image" content="{esc(image["url"])}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(image["alt"])}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{esc(image["url"])}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="icon" href="/favicon-192.png" sizes="192x192" type="image/png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="/fonts/fonts.css">
<link rel="stylesheet" href="/style.css">
<script type="application/ld+json">{data}</script>
</head>
<body>
<a class="skip" href="#main">Skip to the content</a>
<header class="top">
  {brand}
  {nav_html(current)}
</header>
<main id="main">
{main}
</main>
{footer_html()}
{extra_script}</body>
</html>
"""


# The one site footer, on every page (site/index.html and site/roadmap.html at their <!--site-footer--> line).
# build_pages() fills in the live count and date once the catalog is built.
FOOT = {"line": ""}
# Follow along: each account with its platform's official mark, unaltered and in one color (paths from Simple Icons 16.41.0,
# simpleicons.org, CC0). Brand rules forbid redrawing or reshaping these marks, so only the honey hexagon around them is ours.
SOCIAL = [("Pinterest", "https://www.pinterest.com/AmbleBeeHQ/", "M12.017 0C5.396 0 .029 5.367.029 11.987c0 5.079 3.158 9.417 7.618 11.162-.105-.949-.199-2.403.041-3.439.219-.937 1.406-5.957 1.406-5.957s-.359-.72-.359-1.781c0-1.663.967-2.911 2.168-2.911 1.024 0 1.518.769 1.518 1.688 0 1.029-.653 2.567-.992 3.992-.285 1.193.6 2.165 1.775 2.165 2.128 0 3.768-2.245 3.768-5.487 0-2.861-2.063-4.869-5.008-4.869-3.41 0-5.409 2.562-5.409 5.199 0 1.033.394 2.143.889 2.741.099.12.112.225.085.345-.09.375-.293 1.199-.334 1.363-.053.225-.172.271-.401.165-1.495-.69-2.433-2.878-2.433-4.646 0-3.776 2.748-7.252 7.92-7.252 4.158 0 7.392 2.967 7.392 6.923 0 4.135-2.607 7.462-6.233 7.462-1.214 0-2.354-.629-2.758-1.379l-.749 2.848c-.269 1.045-1.004 2.352-1.498 3.146 1.123.345 2.306.535 3.55.535 6.607 0 11.985-5.365 11.985-11.987C23.97 5.39 18.592.026 11.985.026L12.017 0z"),
          ("Bluesky", "https://bsky.app/profile/amblebeehq.bsky.social", "M5.202 2.857C7.954 4.922 10.913 9.11 12 11.358c1.087-2.247 4.046-6.436 6.798-8.501C20.783 1.366 24 .213 24 3.883c0 .732-.42 6.156-.667 7.037-.856 3.061-3.978 3.842-6.755 3.37 4.854.826 6.089 3.562 3.422 6.299-5.065 5.196-7.28-1.304-7.847-2.97-.104-.305-.152-.448-.153-.327 0-.121-.05.022-.153.327-.568 1.666-2.782 8.166-7.847 2.97-2.667-2.737-1.432-5.473 3.422-6.3-2.777.473-5.899-.308-6.755-3.369C.42 10.04 0 4.615 0 3.883c0-3.67 3.217-2.517 5.202-1.026"),
          ("X", "https://x.com/AmbleBeeHQ", "M14.234 10.162 22.977 0h-2.072l-7.591 8.824L7.251 0H.258l9.168 13.343L.258 24H2.33l8.016-9.318L16.749 24h6.993zm-2.837 3.299-.929-1.329L3.076 1.56h3.182l5.965 8.532.929 1.329 7.754 11.09h-3.182z"),
          ("Facebook", "https://www.facebook.com/AmbleBeeHQ/", "M9.101 23.691v-7.98H6.627v-3.667h2.474v-1.58c0-4.085 1.848-5.978 5.858-5.978.401 0 .955.042 1.468.103a8.68 8.68 0 0 1 1.141.195v3.325a8.623 8.623 0 0 0-.653-.036 26.805 26.805 0 0 0-.733-.009c-.707 0-1.259.096-1.675.309a1.686 1.686 0 0 0-.679.622c-.258.42-.374.995-.374 1.752v1.297h3.919l-.386 2.103-.287 1.564h-3.246v8.245C19.396 23.238 24 18.179 24 12.044c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.628 3.874 10.35 9.101 11.647Z"),
          ("GitHub", "https://github.com/AmbleBee/amblebee-missions", "M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12")]


def footer_html():
    # Each column's six links sit in a 3 x 2 grid (.foot-links), which keeps the footer short
    col = lambda title, links: (f'<nav class="foot-col" aria-label="{title}"><h2>{title}</h2><div class="foot-links">'
                                + "".join(f'<a href="{h}"{extra}>{t}</a>' for t, h, extra in links) + "</div></nav>")
    # The platform's name shows in a tooltip on hover and keyboard focus; screen readers get it from aria-label alone
    social = "".join(f'<a href="{h}" target="_blank" rel="me noopener" aria-label="AmbleBee on {t} (opens in a new tab)">'
                     f'<svg aria-hidden="true" focusable="false" width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><path d="{d}"/></svg>'
                     f'<span class="foot-tip" aria-hidden="true">{t}</span></a>'
                     for t, h, d in SOCIAL)
    clock = ('<svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
             'stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>')
    return f"""<footer class="foot">
  <div class="foot-top">
    <div class="foot-brand"><a class="foot-bee" href="/" aria-label="AmbleBee, home"><img src="/favicon.svg" alt="" width="46" height="46" loading="lazy"></a>
      <p class="foot-tag">A little nudge to get out the door together.</p></div>
    {col("AmbleBee Missions", [("Give me a mission", "/", ""), ("Search", "/search/", ""),
                      ("Browse by vibe", "/#browse", ""), ("Mission map", "/map/", ""), ("Suggest a mission →", "/contribute/#suggest", ' class="foot-suggest"')])}
    {col("AmbleBee", [("About", "/about/", ""), ("Contribute", "/contribute/", ""), ("Field notes", "/fieldnotes/", ""), ("Bee trail", "/roadmap.html", ""), ("FAQ", "/faq/", ""), ("Contact", "/contact/", "")])}
    <nav class="foot-col foot-social" aria-label="Follow along"><h2>Follow along</h2><div class="foot-hexes">{social}</div></nav>
  </div>
  <p class="foot-safe">{clock}<span>Check hours, tickets and conditions before you go. Places change.</span><a href="/safety/">Safety tips →</a></p>
  <div class="foot-bottom"><p>Missions are shared under <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a><span id="catalog-meta">{FOOT["line"]}</span></p><p><a href="/privacy/">Privacy</a></p></div>
</footer>"""


# Your profile: one top for its six pages, with tabs between them (and metabs.js for the Plans and Saved for later
# counts and the Messages dot). Each page keeps its own title; the line under it comes from the page itself.
ME_TABS = [("me", "/me/", "Stamps", "Your profile",
            '<circle cx="12" cy="12" r="8"/><path d="M12 7l1.5 3.2 3.5.4-2.6 2.3.8 3.4L12 14.6 8.8 16.3l.8-3.4L7 10.6l3.5-.4z"/>'),
           ("me-plans", "/me/plans/", "Plans", "My plans", '<rect x="3" y="5" width="18" height="16" rx="2.5"/><path d="M3 10h18M8 3v4M16 3v4"/>'),
           ("me-saved", "/me/saved/", "Saved for later", "Saved for later",
            '<path d="M12 3.5l2.6 5.3 5.8.8-4.2 4.1 1 5.8L12 16.8l-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z"/>'),
           ("me-messages", "/me/messages/", "Messages", "Messages", '<path d="M4 5h16v11H9l-5 4z"/>'),
           ("me-votes", "/me/votes/", "Votes", "Votes with friends", '<path d="M5 20v-6M12 20V5M19 20v-9"/>'),
           ("me-settings", "/me/settings/", "Settings", "Profile settings",
            '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>')]
ME_PAGES = {t[0] for t in ME_TABS}
CURRENT = ' aria-current="page"'


def profile_page(name, body):
    """A Your profile page: the shared top (title, its line, the tabs), then the page's own content on a band."""
    head = re.search(r'<h1>(.*?)</h1>', body, re.S)
    line = re.search(r'<p class="hand">(.*?)</p>', body, re.S) if name == "me" else re.search(r'</h1>\s*<p>(.*?)</p>', body, re.S)
    body = re.sub(r'<p class="crumbs">.*?</p>\s*', "", body, count=1, flags=re.S)
    if name == "me":
        body = re.sub(r'<div class="me-head">.*?</a>\s*</div>\s*', "", body, count=1, flags=re.S)   # the title, line and Settings button
    else:
        body = re.sub(r'<h1>.*?</h1>\s*<p>.*?</p>\s*', "", body, count=1, flags=re.S)
    title = next(t[3] for t in ME_TABS if t[0] == name)
    tabs = "".join(
        f'<a class="me-tab{" me-settings-link" if n == "me-settings" else ""}" data-tab="{label.lower().split()[0]}" href="{href}"'
        f'{CURRENT if n == name else ""}><svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">{art}</svg>{label}'
        + ('<span class="me-tab-n" hidden></span>' if label in ("Plans", "Saved for later") else "")
        + ('<span class="me-tab-dot is-reply" hidden><span class="sr">New reply</span></span>' if label == "Messages" else
           '<span class="me-tab-dot" hidden><span class="sr">Waiting for you</span></span>' if label in ("Plans", "Votes") else "") + "</a>"
        for n, href, label, _, art in ME_TABS)
    return (f'<section class="pg-hero me-hero">\n  <p class="eyebrow">Your profile</p>\n  <h1>{title}</h1>\n'
            f'  <p class="hand">{line.group(1).strip() if line else ""}</p>\n'
            f'  <nav class="me-tabs" aria-label="Your profile">{tabs}</nav>\n</section>\n'
            f'<section class="pg-band me-band">\n{body.strip()}\n</section>\n')


def crumbs_ld(items):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": name, "item": BASE + path}
        for i, (name, path) in enumerate(items, 1)]}


def card(href, top, title, short, meta, level=2):
    tags = "".join(f"<span>{esc(t)}</span>" for t in meta)
    return (f'<a class="card" href="{esc(href)}"><span class="card-top"><span class="no">{esc(top)}</span></span>'
            f'<h{level}>{esc(title)}</h{level}><p class="s">{esc(short)}</p><span class="meta">{tags}</span></a>')


def age_label(m):
    """ "21+" for a mission with min_age (alcohol, Global Guidelines rule 1.6), like ageLabel() in site/js/core.js."""
    a = m.get("min_age")
    return f"{a}+" if isinstance(a, int) and not isinstance(a, bool) and a > 18 else ""


def age_note(m):
    return f"Ages {m['min_age']} and up. Bring ID, and plan a sober ride home."


def mission_html(m, pack, icons, today):
    """The ticket, in the same markup as ticket() in site/js/ticket.js, with the title as the page's h1."""
    age = age_label(m)
    tags = [("age", age)] if age else []
    tags += [("sage", MODE[m["mode"]]), ("", DURATION[m["duration"]]), ("", EFFORT[m["effort"]]),
             ("", COST[m["cost"]]), ("", SETTING[m["setting"]])]
    if m.get("season") not in (None, "any"):
        tags.append(("honey", join(m["season"]).capitalize()))
    if m.get("time_of_day") in TIME:
        tags.append(("", TIME[m["time_of_day"]]))
    tag_html = "".join(f'<li{f" class={chr(34)}{c}{chr(34)}" if c else ""}>{esc(t)}</li>' for c, t in tags)

    notes = [age_note(m)] if age else []
    if m.get("who"):
        notes.append("Good with " + join(WHO[w] for w in m["who"]))
    if m.get("check_ahead"):
        notes.append("Check before you go: " + join(CHECK[k] for k in CHECK if k in m["check_ahead"]))
    if m.get("discounts"):
        notes.append("Ask about discounts: " + join(DISCOUNT[k] for k in DISCOUNT if k in m["discounts"]))
    if m.get("gear"):
        items = lambda rent: [g["item"].replace("-", " ") for g in m["gear"] if g.get("rent", "no") == rent]  # noqa: E731
        bits = []
        if items("no"):
            bits.append("Bring " + join(items("no")))
        if items("on-site"):
            bits.append(("rent " if bits else "Rent ") + join(items("on-site")) + " there")
        if items("nearby"):
            bits.append(("rent " if bits else "Rent ") + join(items("nearby")) + " nearby")
        notes.append("; ".join(bits))
    notes_html = f'<div class="notes">{"".join(f"<p>{esc(n)}</p>" for n in notes)}</div>' if notes else ""

    # a caution that ends between builds is hidden by the small script on the page
    caution, until = str(m.get("caution") or "").strip(), m.get("caution_until")
    caution_html = ""
    if caution and not (until and until < today):
        attr = f' data-until="{esc(until)}"' if until else ""
        caution_html = f'<div class="caution" role="note" aria-label="Caution"{attr}><p>{esc(caution)}</p></div>'

    place_html = ""
    if m.get("place"):
        pl, links = m["place"], []
        c = pl.get("coords")
        if c:
            links.append(("Google Maps", f"https://www.google.com/maps/search/?api=1&query={c[0]},{c[1]}"))
            links.append(("Apple Maps", f"https://maps.apple.com/?ll={c[0]},{c[1]}&q={quote(pl.get('name') or m['name'])}"))
        if pl.get("website"):
            links.append(("Website", pl["website"]))
        links += [(x["label"], x["url"]) for x in (pl.get("links") or [])[:3]]
        area = f", {esc(pl['area'])}" if pl.get("area") else ""
        address = f"<span>{esc(pl['address'])}</span>" if pl.get("address") else ""
        buttons = "".join(f'<a href="{esc(u)}" target="_blank" rel="noopener">{esc(t)}</a>' for t, u in links)
        place_html = (f'<div class="place"><span><b>{esc(pl.get("name") or "")}</b>{area}</span>{address}'
                      f'<div class="links">{buttons}</div></div>')

    def extra(title, inner):
        return f'<details class="extra"><summary>{esc(title)}</summary><div class="inner">{inner}</div></details>'
    steps = lambda rows: "<ol>" + "".join(f"<li>{esc(s)}</li>" for s in rows) + "</ol>"  # noqa: E731
    extras = extra("Photo prompts along the way", steps(m["steps"])) if m.get("steps") else ""
    if "kids" in (m.get("who") or []) and m.get("for_kids"):
        kids = m["for_kids"]
        extras += extra("Kids' version", f'<p style="margin:0;font-weight:800">{esc(kids["short"])}</p>{steps(kids.get("steps") or [])}')

    report = REPORT_PAGE + "?" + urlencode({"id": m["id"], "name": m["name"]})
    report_html = f'<p class="report">Closed, moved or something off? <a href="{esc(report)}">Report a problem</a></p>'
    credit = str(m.get("credit") or "").strip()
    credit_html = f'<p class="credit">Suggested by {esc(credit)}</p>' if credit else ""
    return f"""<article class="ticket">
  <div class="stub">{icon(icons["packs"].get(pack.get("icon"), ""), 34)}<span class="lbl">Mission</span><span class="num">{esc(m["number"])}</span></div>
  <div class="body">
    <h1>{esc(m["name"])}</h1>{credit_html}
    <p class="short">{esc(m["short"])}</p>
    <p class="desc">{esc(str(m["description"]).strip())}</p>
    <ul class="tags" aria-label="Details">{tag_html}</ul>
    {notes_html}{caution_html}{place_html}{extras}
    <div class="plan-slot" data-plan="{esc(plan_info(m))}"></div>
    <div class="ticket-foot"><div>{checked_html(m)}{report_html}</div><div class="foot-acts"><span class="skip-slot" data-mission="{esc(m["full_id"])}" data-name="{esc(m["name"])}"></span></div></div>
  </div>
</article>"""


def plan_info(m):
    """What "Add to calendar" needs (site/js/plans.js): the same fields catalog.json gives the mission popup."""
    keep = ("full_id", "id", "name", "short", "season", "duration", "gear",
            "pack", "mode", "setting", "time_of_day", "themes", "steps")   # the last ones are for Start mission (site/js/current.js)
    info = {k: m[k] for k in keep if m.get(k) is not None}
    if m.get("place"):
        info["place"] = {k: m["place"][k] for k in ("name", "address", "area", "coords") if m["place"].get(k)}
    return json.dumps(info, ensure_ascii=False, separators=(",", ":"))


def done_info(m):
    """What the "Mark done" box needs to know about a mission: the same fields site/js/done.js saves with each time
    it's done, so the stamps worked out later go by the mission as it was that day."""
    return json.dumps({"mission": m["full_id"], "slug": m["id"], "name": m["name"], "pack": m["pack"], "mode": m["mode"],
                       "setting": m.get("setting") or "either", "time_of_day": m.get("time_of_day") or "any",
                       "themes": m.get("themes") or []}, ensure_ascii=False, separators=(",", ":"))


UI_ICON = {   # the same artwork as ICON in site/js/core.js
    "share": '<circle cx="18" cy="5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="19" r="2.5"/><path d="M8.2 10.8l7.6-4.4M8.2 13.2l7.6 4.4"/>',
    "download": '<path d="M12 4v11"/><path d="M7 10.5l5 5 5-5"/><path d="M5 20h14"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5l5 5"/>',
    "book": '<path d="M12 6.5C10 5 7 4.5 3.5 5v13c3.5-.5 6.5 0 8.5 1.5 2-1.5 5-2 8.5-1.5V5c-3.5-.5-6.5 0-8.5 1.5z"/><path d="M12 6.5v13"/>',
}



def checked_html(m):
    """"Checked November 2026": when the place, hours and pin were last confirmed (the same line as site/js/ticket.js)."""
    d = re.fullmatch(r"(\d{4})-(\d{2})-\d{2}", str(m.get("checked") or ""))
    if not d:
        return ""
    month = datetime.date(int(d.group(1)), int(d.group(2)), 1).strftime("%B %Y")
    return f'<p class="checked">{icon(UI_ICON["check"], 16)}Checked {month}</p>\n    '


def about_html(m, text, names, live):
    """The mission's about: background, facts and tips, website only (the Hive and camera get the short description).
    [[mission-id]] becomes a link to that mission's page, showing its name; a draft's name shows as plain text."""
    text = str(text or "").strip()
    if not text:
        return ""

    def link(found):
        mid = found.group(1)
        name = esc(names.get(mid, mid))
        return f'<a href="/missions/{mid}/">{name}</a>' if mid in live else name
    paras = "".join(f"<p>{MISSION_LINK.sub(link, esc(' '.join(p.split())))}</p>" for p in text.split("\n") if p.strip())
    title = "About this place" if m.get("place") else "More about this mission"
    head = f'<div class="about-head"><span class="about-icon">{icon(UI_ICON["book"], 24)}</span><h2 id="about-title">{esc(title)}</h2></div>'
    return f'<section class="mission-about" aria-labelledby="about-title">{head}{paras}</section>'


# On Anywhere missions: there are real places too. Hidden until site/js/util.js shows it (no ZIP saved, and not closed
# before in this browser); ✕ closes it for good. The link opens "Where are you?" on the homepage (site/js/main.js, #where).
NEAR_NOTE = ('<p class="near-note" data-near-note hidden>These work anywhere. <a class="linkish" href="/#where">Add your ZIP or pick '
             'a state</a> to see places near you too. <button type="button" class="note-x" aria-label="Hide this tip" '
             'title="Hide this tip">✕</button></p>')


def welcome_html(pack, pack_path, live, collections):
    """A short "New to AmbleBee?" box on every mission page, for people who land there straight from Google
    or a shared link and have never seen the rest of the site."""
    more = (f'<a class="btn" href="{esc(pack_path)}">More in {esc(pack.get("name"))}</a>' if pack["id"] != "anywhere"
            else '<a class="btn" href="/search/">Every mission</a>')
    return f"""<section class="welcome" aria-labelledby="welcome-title">
  <h2 id="welcome-title">New to AmbleBee?</h2>
  <p>AmbleBee hands you date and adventure ideas, one mission at a time: a real place or a fun plan, a little
  challenge, and a few photos to take along the way. There are {live} live missions so far, and each one is checked
  before it goes live.</p>
  <div class="welcome-actions"><a class="btn primary" href="/">Open a mission</a>{more}</div>
  {ideas_html(collections)}
</section>"""


def mini_map(out, missions, packs):
    """mini-map.svg for the home page's "Browse by map" tile: the mission map's honeycomb (site/usmap.json), every cell a
    small light hexagon on the tile's green, brighter where the state has more missions (the same steps as the map)."""
    usmap = json.loads((ROOT / "site" / "usmap.json").read_text(encoding="utf-8"))
    names = dict(re.findall(r'(\w\w): "([^"]+)"', re.search(r"var NAMES = \{(.*?)\};", (ROOT / "site" / "js" / "map.js").read_text(encoding="utf-8"), re.S).group(1)))
    code_of = {v: k for k, v in names.items()}
    pack_code = {p["id"]: code_of.get(state_of(p) or "") for p in packs}
    counts = {}
    for m in missions:
        code = pack_code.get(m.get("pack"))
        if code and len((m.get("place") or {}).get("coords") or []) >= 2:
            counts[code] = counts.get(code, 0) + 1
    shade = lambda n: 0.95 if n >= 50 else 0.75 if n >= 25 else 0.55 if n >= 10 else 0.38 if n else 0.18  # noqa: E731
    w3 = 3 ** 0.5
    pts = [(w3 * (q + r / 2), 1.5 * r, st) for q, r, st, *_ in usmap["cells"]]
    x0, y0 = min(p[0] for p in pts) - 1, min(p[1] for p in pts) - 1
    by_shade = {}
    for x, y, st in pts:
        by_shade.setdefault(shade(counts.get(st, 0)), []).append((x - x0, y - y0))
    r, dx = 0.86, 0.86 * w3 / 2   # a little smaller than the cell, so the honeycomb shows
    paths = "".join(
        f'<path fill="#FFFDF8" fill-opacity="{a}" d="' + "".join(f"M{x:.1f} {y - r:.2f}l{dx:.2f} {r / 2:.2f}v{r:.2f}l-{dx:.2f} {r / 2:.2f}l-{dx:.2f}-{r / 2:.2f}v-{r:.2f}z" for x, y in cells) + '"/>'
        for a, cells in sorted(by_shade.items()))
    w = max(p[0] for p in pts) - x0 + 1
    h = max(p[1] for p in pts) - y0 + 1
    (Path(out) / "mini-map.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.1f} {h:.1f}">{paths}</svg>', encoding="utf-8")


def version_files(out):
    """Add ?v=<content hash> to script and stylesheet links, so a new file is fetched as soon as it's deployed."""
    names = ["style.css", "roadmap.css", "roadmap.js", "arrive.js", "until.js", "nav.js"]
    names += [f"js/{f.name}" for f in sorted((out / "js").glob("*.js"))]
    versions = {n: hashlib.sha256((out / n).read_bytes()).hexdigest()[:10] for n in names}
    links = re.compile(r'((?:href|src)="/?)(' + "|".join(map(re.escape, names)) + r')"')
    for f in out.rglob("*.html"):
        text = f.read_text(encoding="utf-8")
        f.write_text(links.sub(lambda m: f'{m.group(1)}{m.group(2)}?v={versions[m.group(2)]}"', text), encoding="utf-8")


def state_of(pack):
    """The state a pack covers ("Oregon"), or None for Amble Anywhere and other packs that aren't one place."""
    region = str(pack.get("region") or "").strip()
    return None if pack.get("id") in ("anywhere", "general") or region.lower() in ("", "anywhere") else region


NEW_STATE_MISSIONS = 20   # below this many missions, a state page asks for help filling the map


def suggest_nudge(pack_id, state, count):
    """The note under a state's missions asking people to suggest one; none for packs that aren't one place."""
    if not state:
        return ""
    text = (f"We're just getting started in {state}. Help us fill the map!" if count < NEW_STATE_MISSIONS
            else f"Don't see your favorite place in {state}?")
    return (f'<aside class="suggest-nudge"><p>{esc(text)}</p>'
            f'<a class="btn primary small" href="/contribute/?pack={esc(pack_id)}#suggest">Add it as a mission →</a></aside>')


def tier_card(pack, count):
    """How far along a place's pack is (docs/systems/mission-packs.md): its tier, how many missions the whole pack has, a few
    kind words, and for the smaller tiers a way to help. site/js/util.js draws the same card (AmbleUtil.tierCard) for the
    map and All Missions, from catalog.json's "tiers". "" for Amble Anywhere or without a proper count."""
    place, tid = tier_place(pack), pack_tier(count)
    if not place or not tid:
        return ""
    t = next(x for x in PACK_TIERS if x[2] == tid)
    links = ""
    if tid in TIER_INVITE:
        links = (f'<p class="tier-links"><a href="/contribute/?pack={esc(pack["id"])}#suggest">Know somewhere worth exploring? '
                 'Send us your spot.</a> <span aria-hidden="true">·</span> <a href="/packs/anywhere/">Explore Amble Anywhere</a></p>')
    return (f'<section class="tier-card tier-{tid}" aria-label="How far along {esc(pack.get("name") or place)} is">'
            f'<p class="tier-line"><span class="tier-dot" style="background:{t[4]};border-color:{t[5]}" aria-hidden="true"></span>'
            f'<b class="tier-name">{esc(t[3])}</b> <span class="tier-n">{count} mission{"" if count == 1 else "s"} in this pack</span></p>'
            f'<p class="tier-about">{esc(t[7].replace("{location}", place))}</p>{links}</section>')


def pack_heading(pack):
    """What people actually search for, used as the pack page's title."""
    state = state_of(pack)
    return f"Date & Adventure Ideas in {state}" if state else "Date & Adventure Ideas You Can Do Anywhere"


def km_between(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, h)))


def git_dates():
    """Path (relative to the repo) -> the date it last changed, from one git log. Empty outside a full checkout,
    and then the sitemap simply leaves the dates out."""
    try:
        out = subprocess.run(["git", "log", "--format=@%cs", "--name-only", "--", "missions", "pages", "roadmap.yaml", "collections.yaml"],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return {}
    dates, day = {}, None
    for line in out.splitlines():
        if line.startswith("@"):
            day = line[1:]
        elif line.strip() and day:
            dates.setdefault(line.strip(), day)   # newest commit first, so the first date seen is the latest
    return dates


def nearby_missions(m, missions):
    """The closest other missions with a place, within NEARBY_KM; or, failing that, the next ones in its own pack."""
    c = (m.get("place") or {}).get("coords")
    if c:
        near = sorted(((km_between(c, o["place"]["coords"]), o) for o in missions
                       if o is not m and (o.get("place") or {}).get("coords")), key=lambda x: x[0])
        near = [o for d, o in near if d <= NEARBY_KM][:NEARBY]
        if near:
            return near, "More missions nearby"
    same = sorted((o for o in missions if o["pack"] == m["pack"] and o is not m), key=lambda o: o["number"])
    after = [o for o in same if o["number"] > m["number"]] + [o for o in same if o["number"] < m["number"]]
    return after[:NEARBY], "More missions like this" if m["pack"] == "anywhere" else "More from this pack"


def matches(m, rule):
    """True when the mission fits every field in rule (collections.yaml). A list means any of these values;
    a list field on the mission (who) matches when it includes one of them."""
    for key, want in (rule or {}).items():
        want = want if isinstance(want, list) else [want]
        have = m.get(key)
        have = have if isinstance(have, list) else [have]
        if not set(map(str, want)) & set(map(str, have)):
            return False
    return True


def load_collections(missions):
    """collections.yaml with each collection's live missions; ones below COLLECTION_MIN are left out until they grow."""
    f = ROOT / "collections.yaml"
    if not f.exists():
        return []
    out = []
    for c in yaml.safe_load(f.read_text(encoding="utf-8")) or []:
        for key in ("id", "title", "label", "match", "description", "intro"):
            if not c.get(key):
                raise SystemExit(f"collections.yaml: '{c.get('id', '?')}' needs {key}")
        rows = [m for m in missions if matches(m, c["match"]) and not (c.get("exclude") and matches(m, c["exclude"]))]
        if len(rows) >= COLLECTION_MIN:
            out.append({**c, "missions": rows, "path": f"/{c['id']}/"})
    return out


# the little pictures on the home page's "browse by vibe" cards, by collection id (collections.yaml). A new
# collection without one gets the heart.
VIBE_ICONS = {
    "rainy-day-date-ideas": '<path d="M7 15a4 4 0 0 1 .5-8A5.5 5.5 0 0 1 18 8.5a3.5 3.5 0 0 1-.5 6.5z"/><path d="M8 18l-1 2M12 18l-1 2M16 18l-1 2"/>',
    "at-home-date-ideas": '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
    "free-date-ideas": '<path d="M20.6 13.4l-7.2 7.2a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
    "kid-friendly-adventures": '<circle cx="9" cy="7" r="3"/><circle cx="17" cy="9" r="2.2"/><path d="M3 20c.8-3.5 3.2-5.5 6-5.5s5.2 2 6 5.5M15 15c2.6 0 4.6 1.6 5.4 4.5"/>',
}
VIBE_DEFAULT = '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>'


VIBES_SHOWN = 4   # more vibe cards than this and they become a row that slides, with < and > buttons (site/js/main.js)


def vibes_html(collections):
    """The home page's "browse by vibe" cards: one per collection page, with its tagline. Up to VIBES_SHOWN fill
    the row; past that the cards get a little narrower, the next one peeks in, and < > move the row along
    (a swipe on phones)."""
    out = []
    for i, c in enumerate(collections):
        art = VIBE_ICONS.get(c["id"], VIBE_DEFAULT)
        tag = c.get("tagline") or f'{len(c["missions"])} ideas'
        out.append(f'<a class="vibe{" honey" if i % 2 else ""}" href="{c["path"]}"><span class="vibe-icon">'
                   f'<svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
                   f'stroke-linecap="round" stroke-linejoin="round">{art}</svg></span><b>{esc(c["label"])}</b><span>{esc(tag)}</span></a>')
    if len(out) <= VIBES_SHOWN:
        return f'<div class="vibe-grid">{"".join(out)}</div>'
    arrow = lambda d, label, path: (f'<button type="button" class="vibe-nav {d}" aria-label="{label}" aria-controls="vibe-row">'
                                    f'<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                                    f'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="{path}"/></svg></button>')
    return (f'<div class="vibe-slider">{arrow("prev", "Previous vibes", "M15 5l-7 7 7 7")}'
            f'<div class="vibe-grid vibe-row" id="vibe-row" tabindex="0" aria-label="Vibes, {len(out)} of them">{"".join(out)}</div>'
            f'{arrow("next", "More vibes", "M9 5l7 7-7 7")}</div>')


# the Search page (/search/) and the vibe pages: a pack page's filters and sorting, plus search (site/js/search.js)
ALL_SCRIPTS = PACK_FILTER_SCRIPTS.replace('<script src="/js/packfilter.js"', '<script src="/js/search.js" defer></script>\n<script src="/js/packfilter.js"')


def ideas_html(collections, cls="ideas"):
    """The "Browse by vibe" row of links to the collection pages."""
    if not collections:
        return ""
    links = "".join(f'<a href="{c["path"]}">{esc(c["label"])}</a>' for c in collections)
    return f'<nav class="{cls}" aria-label="Browse by vibe"><span>Browse by vibe</span>{links}</nav>'


def vibe_card(collections):
    """The home page's third way to browse, a short wide card under Every mission (the Search page) and the map: Or by vibe, with a
    chip for each collection page."""
    if not collections:
        return ""
    links = "".join(f'<a href="{c["path"]}">{esc(c["label"])}</a>' for c in collections)
    return (f'<nav class="browse-card vibe-card" aria-label="Browse by vibe"><b>Or by vibe</b>'
            f'<span class="ideas browse-vibes">{links}</span></nav>')


def build_pages(out):
    catalog = build(ROOT / "missions")
    icons, problems = load_icons()
    if problems:
        raise SystemExit("Not building pages, fix the icons first:\n  - " + "\n  - ".join(problems))
    brand = re.search(r'<a class="brand".*?</a>', (ROOT / "site" / "index.html").read_text(encoding="utf-8"), re.S).group(0)
    brand = brand.replace('href="./"', 'href="/"').replace('src="logo.webp"', 'src="/logo.webp"')
    today = datetime.date.today().isoformat()
    _, raw_packs, raw_missions = load_catalog(ROOT / "missions")   # the "about" texts are left out of catalog.json, so read them here
    pack_about = {pid: str(pk.get("about") or "").strip() for pid, pk in raw_packs.items()}
    mission_about = {rm["id"]: str(rm.get("about") or "").strip() for rm in raw_missions}
    mission_names = {rm["id"]: rm.get("name") or rm["id"] for rm in raw_missions}
    programs = load_programs(ROOT / "missions")   # programs/<id>.md: the pages, with their text (catalog.json has the cards)
    dates = git_dates()
    lastmod = {}   # page path -> date, for the sitemap
    until_script = '<script src="/until.js" defer></script>\n'
    done_script = ('<script src="/js/done.js" defer></script>\n'      # the "Mark done" box under each mission (site/js/done.js)
                   '<script src="/js/profile.js" defer></script>\n'   # and the free profile that keeps it safe (site/js/profile.js)
                   '<script src="/js/stamps.js" defer></script>\n'    # and the stamp that lands when one is earned (site/js/stamps.js)
                   '<script src="/js/plans.js" defer></script>\n'     # Add to calendar and "Did you go?" (site/js/plans.js)
                   '<script src="/js/photocard.js" defer></script>\n')  # Make a photo card, on each time it was done (site/js/photocard.js)

    updated = (catalog.get("source") or {}).get("updated")
    try:
        when = datetime.date.fromisoformat(updated).strftime("%B %-d, %Y")
    except (TypeError, ValueError):
        when = ""
    FOOT["line"] = f' · {catalog["stats"]["live"]} live missions' + (f", updated {when}" if when else "")
    missions = catalog["missions"]
    live_ids = {m["id"] for m in missions}   # drafts aren't in the catalog, so a [[link]] to one stays plain text
    packs = sorted(catalog["packs"], key=lambda p: (p["id"] != "anywhere", p.get("name") or p["id"]))
    by_id = {p["id"]: p for p in packs}
    stats = catalog["stats"]
    collections = load_collections(missions)
    in_collections = {}   # mission id -> the collections it's in, for "Also in" on its page
    for c in collections:
        for m in c["missions"]:
            in_collections.setdefault(m["id"], []).append(c)
    urls = ["/", "/roadmap.html"]
    to_draw = []   # what each share card says, for tools/build_cards.py
    look = look_version()

    def share_card(name, alt, **spec):
        """Lists a card to draw and returns its address. The ?v= changes whenever the words or the look do."""
        spec["name"] = name
        to_draw.append(spec)
        v = hashlib.sha1((json.dumps(spec, sort_keys=True) + look).encode("utf-8")).hexdigest()[:8]
        return {"url": f"{BASE}/cards/{name}.png?v={v}", "alt": alt}

    def write(path, text):
        f = Path(out) / path.strip("/") / "index.html"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        urls.append(path)

    def mission_card(m, level=2, with_pack=False):
        area = (m.get("place") or {}).get("area")
        top = f"{by_id[m['pack']].get('name')} · Mission {m['number']}" if with_pack else f"Mission {m['number']}" + (f" · {area}" if area else "")
        return card(f"/missions/{m['id']}/", top, m["name"], m["short"],
                    [MODE[m["mode"]], DURATION[m["duration"]], COST[m["cost"]]], level)

    for m in missions:
        pack = by_id[m["pack"]]
        path, pack_path = f"/missions/{m['id']}/", f"/packs/{pack['id']}/"
        place = m.get("place") or {}
        about = {}
        if place:
            about = {"@type": "Place", "name": place.get("name"), "address": place.get("address")}
            if place.get("coords"):
                about["geo"] = {"@type": "GeoCoordinates", "latitude": place["coords"][0], "longitude": place["coords"][1]}
            if place.get("website"):
                about["url"] = place["website"]
            about = {"about": {k: v for k, v in about.items() if v}}
        ld = {"@context": "https://schema.org", "@graph": [
            {"@type": "WebPage", "@id": BASE + path, "url": BASE + path, "name": m["name"], "description": m["short"],
             "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": BASE + "/"}, **about},
            crumbs_ld([("Search", "/search/"), (pack.get("name"), pack_path), (m["name"], path)])]}
        app_link = "/#mission=" + quote(m["full_id"], safe="") + "&from=page"
        others, others_title = nearby_missions(m, missions)
        nearby_html = (f'<section class="nearby" aria-labelledby="nearby-title"><h2 id="nearby-title">{others_title}</h2>'
                       f'<div class="cards">{"".join(mission_card(o, 3, with_pack=True) for o in others)}</div></section>'
                       if others else "")
        also = in_collections.get(m["id"], [])
        also_links = " · ".join(f'<a href="{c["path"]}">{esc(c["title"])}</a>' for c in also)
        also_html = f'<p class="also-in">Also in: {also_links}</p>' if also else ""
        main = f"""<div class="page">
<p class="crumbs"><a href="/search/">Search</a> › <a href="{esc(pack_path)}">{esc(pack.get("name"))}</a></p>
{NEAR_NOTE if pack["id"] == "anywhere" else ""}
{mission_html(m, pack, icons, today)}
{build_programs.badge_html(m, programs)}
<div class="ticket-actions">
  <a class="btn primary" href="{esc(app_link)}&amp;do=card">{icon(UI_ICON["share"], 20)}Share this mission</a>
  <a class="btn" href="{esc(app_link)}&amp;do=save">{icon(UI_ICON["download"], 20)}Save as image</a>
  <a class="btn" href="/">Open a different mission</a>
</div>
<div class="done-slot" data-mission="{esc(done_info(m))}"></div>
{about_html(m, mission_about.get(m["id"]), mission_names, live_ids)}
{also_html}
{welcome_html(pack, pack_path, stats["live"], collections)}
{nearby_html}
</div>"""
        # "Multnomah Falls, Columbia River Gorge, Oregon": the place and the state are what people search for
        state = state_of(pack)
        where = ", ".join(x for x in (place.get("area"), state) if x and x != m["name"])
        title = f"{m['name']}, {where} · {SITE_NAME}" if where else f"{m['name']} · {SITE_NAME}"
        facts = " · ".join(x for x in (age_label(m), MODE[m["mode"]], DURATION[m["duration"]], COST[m["cost"]], where) if x)
        short = str(m["short"]).strip()
        short = short if short[-1:] in ".!?" else short + "."
        desc = f"{short} {facts}."
        if len(desc) > META_MAX:   # too long for the search snippet: drop the place, then all the facts
            desc = f"{short} " + " · ".join(x for x in (age_label(m), MODE[m["mode"]], DURATION[m["duration"]], COST[m["cost"]]) if x) + "."
        if len(desc) > META_MAX:
            desc = short
        image = share_card(f"mission-{m['id']}", f"{m['name']}: {short}", badge=icons["packs"].get(pack.get("icon"), ""),
                           eyebrow=pack.get("name"), sub=re.sub(r"\s*\([^)]*\)", "", where) if place else "Do it anywhere",
                           corner=f"Mission {m['number']}", title=m["name"], text=short,
                           chips=[MODE[m["mode"]], DURATION[m["duration"]], COST[m["cost"]]], **({"age": age_label(m)} if age_label(m) else {}))
        scripts = (until_script if 'data-until="' in main else "") + done_script
        write(path, page(title, desc, path, main, ld, brand, scripts, image=image))
        f = dates.get(f"missions/{m['pack']}/{m['id']}.yaml")
        if f:
            lastmod[path] = f

    for p in packs:
        path = f"/packs/{p['id']}/"
        rows = sorted((m for m in missions if m["pack"] == p["id"]), key=lambda m: m["number"])
        cards = "".join(mission_card(m) for m in rows)
        desc = str(p.get("description") or f"Date and adventure missions in {p.get('region') or p.get('name')}.")
        # the long description (pack.yaml "about", written with "about: >"): a blank line there starts a new paragraph
        long_html = "".join(f"<p>{esc(' '.join(par.split()))}</p>" for par in pack_about.get(p["id"], "").split("\n") if par.strip())
        state = state_of(p)
        count_line = (f"{len(rows)} date and adventure {'idea' if len(rows) == 1 else 'ideas'} in {state}" if state
                      else f"{len(rows)} date and adventure {'idea' if len(rows) == 1 else 'ideas'} you can do anywhere")
        main = f"""<div class="page page-wide">
<p class="crumbs"><a href="/search/">Search</a></p>
<div class="pack-head"><span class="badge badge-lg">{icon(icons["packs"].get(p.get("icon"), ""), 34)}</span>
<div><h1>{esc(p.get("name"))}</h1><p>{esc(desc)}</p></div></div>
{f'<div class="pack-about">{long_html}</div>' if long_html else ""}
{tier_card(p, len(rows)) or f'<p class="hand">{esc(count_line)}</p>'}
<div class="pack-filters" data-pack="{esc(p["id"])}"></div>
<div class="cards pack-cards">{cards}</div>
{suggest_nudge(p["id"], state, len(rows))}
</div>"""
        ld = {"@context": "https://schema.org", "@graph": [
            {"@type": "CollectionPage", "@id": BASE + path, "url": BASE + path, "name": p.get("name"), "description": desc},
            crumbs_ld([("Search", "/search/"), (p.get("name"), path)])]}
        meta = next((d for d in (f"{desc} {count_line}, picked and checked by AmbleBee.", f"{desc} {count_line}.")
                     if len(d) <= META_MAX), desc)
        image = share_card(f"pack-{p['id']}", f"{p.get('name')}: {desc}", badge=icons["packs"].get(p.get("icon"), ""),
                           eyebrow="Date & adventure ideas", title=p.get("name"), text=desc,
                           note=f"{len(rows)} ideas" + (f" in {state}" if state else " you can do anywhere"))
        write(path, page(f"{pack_heading(p)} · {p.get('name')}", meta, path, main, ld, brand, image=image,
                         extra_script=PACK_FILTER_SCRIPTS))
        days = [lastmod[f"/missions/{m['id']}/"] for m in rows if f"/missions/{m['id']}/" in lastmod]
        days += [d for d in [dates.get(f"missions/{p['id']}/pack.yaml")] if d]
        if days:
            lastmod[path] = max(days)

    # programs (tools/build_programs.py): /programs/ and a page for each, with its missions from every pack
    prog_list = sorted(programs.values(), key=lambda p: str(p.get("name") or p["id"]).lower())
    in_prog = {pid: [m for m in missions if pid in (m.get("programs") or [])] for pid in programs}
    build_programs.copy_images(ROOT, out)
    fn_for = fieldnotes.load(ROOT)[0]
    for p in prog_list:
        path = f"/programs/{p['id']}/"
        img = f"/programs/images/{p['image']}" if p.get("image") else ""
        posts_html = "".join(fieldnotes.card(x) for x in fn_for if p["id"] in (x.get("programs") or []))
        main = build_programs.program_main(p, in_prog[p["id"]], by_id, lambda m: mission_card(m, 3, with_pack=True), img, posts_html)
        about = " ".join(str(p.get("about") or "").split())
        desc = about if len(about) <= META_MAX else about[:META_MAX - 1].rsplit(" ", 1)[0] + "…"
        ld = {"@context": "https://schema.org", "@graph": [
            {"@type": "CollectionPage", "@id": BASE + path, "url": BASE + path, "name": f"AmbleBee: {p.get('name')}", "description": about},
            crumbs_ld([("Programs", "/programs/"), (p.get("name"), path)])]}
        image = share_card(f"program-{p['id']}", f"AmbleBee: {p.get('name')}: {p.get('tagline')}", badge="hive",
                           eyebrow="AmbleBee Program", title=p.get("name"), text=p.get("tagline") or about,
                           note=f"{len(in_prog[p['id']])} missions")
        write(path, page(f"AmbleBee: {p.get('name')} · {p.get('tagline')}", desc, path, main, ld, brand, image=image,
                         extra_script='<script src="/js/program.js" defer></script>\n'))
        if dates.get(f"programs/{p['id']}.md"):
            lastmod[path] = dates[f"programs/{p['id']}.md"]
    if prog_list:
        path = "/programs/"
        intro = "AmbleBee programs gather missions around one bigger idea."
        write(path, page("Programs · AmbleBee", intro, path, build_programs.index_main(prog_list, {k: len(v) for k, v in in_prog.items()}),
                         {"@context": "https://schema.org", "@type": "CollectionPage", "@id": BASE + path, "url": BASE + path,
                          "name": "AmbleBee programs", "description": intro}, brand))

    for c in collections:   # missions gathered by idea, grouped by pack (Amble Anywhere first)
        rows = c["missions"]
        groups = []
        for p in packs:
            ms = sorted((m for m in rows if m["pack"] == p["id"]), key=lambda m: m["number"])
            if ms:
                groups.append(
                    f'<section class="pack" aria-label="{esc(p.get("name"))}"><div class="pack-head">'
                    f'<span class="badge">{icon(icons["packs"].get(p.get("icon"), ""), 26)}</span>'
                    f'<div><h2><a href="/packs/{p["id"]}/">{esc(p.get("name"))}</a></h2>'
                    f'<p>{len(ms)} {"idea" if len(ms) == 1 else "ideas"}</p></div></div>'
                    f'<div class="cards pack-cards">{"".join(mission_card(m, 3) for m in ms)}</div></section>')
        intro_html = "".join(f"<p>{esc(' '.join(par.split()))}</p>" for par in str(c["intro"]).split("\n") if par.strip())
        states = sum(1 for p in packs if p["id"] not in ("anywhere", "general") and any(m["pack"] == p["id"] for m in rows))
        count_line = f"{len(rows)} ideas" + (f" in {states} {'state' if states == 1 else 'states'}" if states else " you can do anywhere") + \
            (" and anywhere" if any(m["pack"] == "anywhere" for m in rows) and states else "")
        others = [o for o in collections if o is not c]
        main = f"""<div class="page page-wide">
<p class="crumbs"><a href="/search/">Search</a></p>
<div class="page-intro"><h1>{esc(c["title"])}</h1></div>
<div class="pack-about">{intro_html}</div>
<p class="hand ideas-count">{esc(count_line)}</p>
<div class="pack-filters" data-pack="all" data-search></div>
{"".join(groups)}
{ideas_html(others, "ideas ideas-more")}
</div>"""
        # the search snippet: the collection's own description, with the count when there's room
        meta = " ".join(str(c["description"]).split())
        if len(f"{meta} {count_line}.") <= META_MAX:
            meta = f"{meta} {count_line}."
        ld = {"@context": "https://schema.org", "@graph": [
            {"@type": "CollectionPage", "@id": BASE + c["path"], "url": BASE + c["path"], "name": c["title"], "description": meta},
            crumbs_ld([("Search", "/search/"), (c["title"], c["path"])])]}
        image = share_card(f"idea-{c['id']}", f"{c['title']}: {' '.join(str(c['description']).split())}", badge="hive",
                           eyebrow="Ideas from AmbleBee", title=c["title"], text=" ".join(str(c["description"]).split()),
                           note=count_line)
        write(c["path"], page(f"{c['title']} · {len(rows)} Ideas · AmbleBee", meta, c["path"], main, ld, brand, image=image,
                              extra_script=ALL_SCRIPTS))
        days = [lastmod[f"/missions/{m['id']}/"] for m in rows if f"/missions/{m['id']}/" in lastmod]
        if dates.get("collections.yaml"):
            days.append(dates["collections.yaml"])
        if days:
            lastmod[c["path"]] = max(days)

    # Field notes posts, as the intake last sent them (tools/build_fieldnotes.py): each its own page, and cards on /fieldnotes/
    fn_posts, fn_default = fieldnotes.load(ROOT)
    fieldnotes.copy_files(ROOT, out, fn_default)
    pack_names = {p["id"]: p.get("name") for p in packs}
    for post in fn_posts:
        path = f"/fieldnotes/{post['slug']}/"
        desc = fieldnotes.description(post, META_MAX)
        n = post.get("number")
        image = share_card(f"fieldnote-{post['slug']}", f"{post['title']}: {desc}", badge="hive",
                           eyebrow=f"Field Note No. {n:02d}" if n else "Field notes", title=post["title"],
                           text=post.get("summary") or desc, note="amblebee.com/fieldnotes")
        ld = fieldnotes.post_jsonld(post, BASE, BASE + path, image["url"], desc)
        ld = {"@context": "https://schema.org", "@graph": [{k: v for k, v in ld.items() if k != "@context"},
              crumbs_ld([("Field notes", "/fieldnotes/"), (post["title"], path)])]}
        text = page(f"{post['title']} · Field notes · {SITE_NAME}", desc, path, fieldnotes.post_main(post, missions, pack_names),
                    ld, brand, current="fieldnotes", image=image)
        write(path, text.replace('<meta property="og:type" content="website">', '<meta property="og:type" content="article">', 1))
        day = fieldnotes.ymd(post.get("edited_at") or post.get("posted_at"))
        if day:
            lastmod[path] = day

    # Search (/search/), the one page for finding things (docs/systems/mission-discovery.md): the tray (site/js/packfilter.js)
    # with All | Missions | Field notes, then "Start with a place" (site/js/every.js: your home state or a way to set one,
    # Amble Anywhere, and the Every state card that follows the tray's Distance from), then every live mission in one list
    # (Amble Anywhere, then each state A to Z). All and Field notes search the posts and FAQ answers built into this page
    # (site/js/sitesearch.js), so nothing typed leaves the page. Without JavaScript it's the place cards and the plain list.
    if state_borders.problems():
        raise SystemExit("Not building Search, fix tools/state_borders.py:\n  - " + "\n  - ".join(state_borders.problems()))
    live_count = {p["id"]: sum(1 for m in missions if m["pack"] == p["id"]) for p in packs}
    tiers = {t[2]: t for t in PACK_TIERS}
    places = sorted((p for p in packs if p["id"] != "anywhere" and live_count[p["id"]]),
                    key=lambda p: (-live_count[p["id"]], (state_of(p) or p.get("name") or "").lower()))
    horizon = sorted((p for p in packs if p["id"] != "anywhere" and not live_count[p["id"]]), key=lambda p: (state_of(p) or p.get("name") or "").lower())
    anywhere = next((p for p in packs if p["id"] == "anywhere"), None)
    any_card = ""
    if anywhere and live_count["anywhere"]:
        any_card = (f'<a class="any-card" href="/packs/anywhere/"><span class="badge">{icon(icons["packs"].get(anywhere.get("icon"), ""), 28)}</span>'
                    f'<span class="state-text"><small>Wherever you are</small><b>{esc(anywhere.get("name") or "Amble Anywhere")}</b>'
                    f'<span class="state-n">{live_count["anywhere"]} missions</span><span>{esc(anywhere.get("description") or "")}</span></span></a>')

    def state_chip(p):
        """One state on the Every state card. The data is what site/js/every.js needs to order the chips (the state's code,
        its neighbors, where its missions are) and to draw the home state card (name, count, tier, description)."""
        n, tid = live_count[p["id"]], pack_tier(live_count[p["id"]])
        t = tiers.get(tid)
        name = state_of(p) or p.get("name") or ""
        code = state_borders.CODES.get(name, "")
        pts = ";".join(f"{c[0]:.2f},{c[1]:.2f}" for m in missions if m["pack"] == p["id"]
                       for c in [(m.get("place") or {}).get("coords")] if isinstance(c, list) and len(c) == 2)
        pill = (f'<span class="tier-pill" style="background:{t[4]};color:{t[6]}">{esc(t[3])}</span>' if t else "")
        return (f'<a class="st-chip" href="/packs/{p["id"]}/" data-pack="{esc(p["id"])}" data-st="{code}" data-count="{n}" data-name="{esc(name)}" '
                f'data-desc="{esc(p.get("description") or "")}" data-pts="{pts}">'
                f'<span class="badge">{icon(icons["packs"].get(p.get("icon"), ""), 20)}</span><b>{esc(name)}</b> '
                f'<span class="st-n">{n}</span><span class="st-mi"></span><template>{pill}</template></a>')
    chips = {p["id"]: state_chip(p) for p in places}
    a_to_z = sorted(places, key=lambda p: (state_of(p) or p.get("name") or "").lower())
    horizon_line = (f'<p class="st-horizon"><b>No missions yet:</b> {", ".join(esc(state_of(p) or p.get("name") or "") for p in horizon)}. '
                    '<a href="/contribute/#suggest">Know a spot? Send it in.</a></p>') if horizon else ""
    borders = esc(json.dumps({k: " ".join(v) for k, v in state_borders.BORDERS.items()}, separators=(",", ":")))
    every_state = f"""<section class="st-card" id="st-card" aria-labelledby="st-title" data-borders="{borders}">
<small>Every state</small>
<h3 id="st-title">The biggest states</h3>
<p class="st-sub" id="st-sub">The six with the most missions. Set a ZIP or your home state to see what's near you.</p>
<div class="st-chips" id="st-chips">{"".join(chips[p["id"]] for p in places[:6])}</div>
<div class="st-foot"><details class="st-all"><summary>All {len(places)} states…</summary>
<div class="st-all-list">{"".join(f'<a href="/packs/{p["id"]}/">{esc(state_of(p) or p.get("name") or "")} <span>{live_count[p["id"]]}</span></a>' for p in a_to_z)}</div>
{horizon_line}</details><a class="st-map" href="/map/">Map →</a></div>
<template id="st-all-chips">{"".join(chips.values())}</template>
</section>"""
    in_order = [m for p in packs for m in sorted((m for m in missions if m["pack"] == p["id"]), key=lambda m: m["number"])]
    n_states = len({state_of(p) for p in packs if state_of(p) and live_count[p["id"]]})
    count_line = f"{len(in_order)} missions in {n_states} states and anywhere"
    intro = (f"{len(in_order)} missions in {n_states} states and anywhere, plus Field notes and the FAQ. "
             "Start with a place, or search for anything.")
    # what All and Field notes search: each post's title, summary, topics and series, and each FAQ answer, as text
    faq_body = (ROOT / "pages" / "faq.html").read_text(encoding="utf-8")
    plain = lambda t: re.sub(r"\s+([.,:;!?])", r"\1", " ".join(html.unescape(re.sub(r"<[^>]+>", " ", t)).split()))  # noqa: E731
    faq = [{"id": fid, "q": plain(q), "a": plain(a), "also": also}
           for fid, also, q, a in re.findall(r'<details class="faq-item" id="([^"]+)"(?: data-also="([^"]*)")?[^>]*>\s*<summary>(.*?)</summary>\s*'
                                             r'<div class="faq-a">(.*?)</div>\s*</details>', faq_body, re.S)]
    posts = [{"slug": p["slug"], "title": p.get("title") or "", "summary": p.get("summary") or "", "topics": p.get("topics") or [],
              "series": (p.get("series") or {}).get("name") or "", "at": p.get("posted_at") or ""} for p in fn_posts]
    index = json.dumps({"posts": posts, "faq": faq}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    main = f"""<div class="page page-wide every-page search-page">
<div class="page-intro"><h1>Search</h1><p>{esc(intro)}</p></div>
<div class="pack-filters" data-pack="all" data-search data-scopes></div>
<div class="search-results" id="search-results" aria-live="polite" hidden></div>
<section class="search-places" aria-labelledby="places-title">
<h2 id="places-title">Start with a place</h2>
<div class="every-top"><div class="home-slot" id="home-slot" aria-live="polite"></div>{any_card}{every_state}</div>
</section>
<section class="search-list" aria-labelledby="list-title">
<div class="search-list-head"><h2 id="list-title">All missions</h2><p class="hand">{esc(count_line)}</p></div>
<div class="cards pack-cards">{"".join(mission_card(m, with_pack=True) for m in in_order)}</div>
</section>
{ideas_html(collections)}
<template id="fn-cards">{"".join(fieldnotes.card(p) for p in fn_posts)}</template>
<script type="application/json" id="search-index">{index}</script>
</div>"""
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "url": f"{BASE}/search/", "name": "Search", "description": intro}
    write("/search/", page(f"Search · {SITE_NAME}", intro, "/search/", main, ld, brand, current="search",
                           extra_script=ALL_SCRIPTS + '<script src="/js/done.js" defer></script>\n<script src="/js/profile.js" defer></script>\n'
                                        '<script src="/js/every.js" defer></script>\n<script src="/js/sitesearch.js" defer></script>\n',
                           image=share_card("page-search", f"Search: {intro}", badge="hive", eyebrow="Date & adventure ideas",
                                            title="Search", text=intro, note="amblebee.com/search")))

    # The old addresses: Every mission (/missions/) and All missions (/missions/all/) became Search. GitHub Pages can't
    # redirect, so each is a small page that sends you on with your ?q=, ?pack= and #search (site/js/moved.js), a meta
    # refresh without JavaScript, and a canonical link to /search/. They're left out of the sitemap.
    for old in ("/missions/", "/missions/all/"):
        f = Path(out) / old.strip("/") / "index.html"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Search · {SITE_NAME}</title>
<link rel="canonical" href="{BASE}/search/">
<script src="/js/moved.js"></script>
<meta http-equiv="refresh" content="0; url=/search/">
</head>
<body>
<p>This page moved to <a href="/search/">Search</a>.</p>
</body>
</html>
""", encoding="utf-8")

    for name, (title, desc) in INFO_PAGES.items():
        path = PAGE_PATHS.get(name, f"/{name}/")
        body = (ROOT / "pages" / f"{name}.html").read_text(encoding="utf-8")
        if name == "fieldnotes":
            body = fieldnotes.list_fill(body, fn_posts)
        if name in ME_PAGES:
            body = profile_page(name, body) + '<script src="/js/metabs.js" defer></script>\n'
        main = f'<div class="page {WIDE_PAGES.get(name, "info")}">\n{body}</div>'
        ld = {"@context": "https://schema.org", "@type": "WebPage", "url": BASE + path, "name": title, "description": desc}
        if name == "faq":
            ld = faq_jsonld(body, path)
        if name in VOTE_PREVIEWS:   # drawn once from tools/vote-preview*.html (tools/draw_vote_previews.py)
            pic, alt = VOTE_PREVIEWS[name]
            v = hashlib.sha1((ROOT / "site" / pic).read_bytes()).hexdigest()[:8]
            image = {"url": f"{BASE}/{pic}?v={v}", "alt": alt}
        else:
            image = share_card(f"page-{name}", f"{title}: {desc}", badge="hive", eyebrow=CARD_EYEBROW.get(name, "AmbleBee"),
                               title=title, text=desc, note="amblebee.com" + path.rstrip("/"))
        text = page(f"{title} · {SITE_NAME}", desc, path, main, ld, brand, current=name, image=image)
        if name in NOINDEX_PAGES:
            f = Path(out) / path.strip("/") / "index.html"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text.replace("<title>", '<meta name="robots" content="noindex">\n<title>', 1), encoding="utf-8")
            continue
        write(path, text)
        if dates.get(f"pages/{name}.html"):
            lastmod[path] = dates[f"pages/{name}.html"]
        if name == "fieldnotes":   # the list changes whenever a post does
            days = [lastmod[u] for u in [path] + [f"/fieldnotes/{p['slug']}/" for p in fn_posts] if u in lastmod]
            if days:
                lastmod[path] = max(days)

    body = (ROOT / "pages" / "404.html").read_text(encoding="utf-8")
    # no canonical: every missing address serves this page, and it's noindex with a real 404 status anyway
    text = page(f"Page not found · {SITE_NAME}", "This page doesn't exist on AmbleBee.", "/404.html",
                f'<div class="page info">\n{body}{fieldnotes.local_marker()}</div>', {"@context": "https://schema.org", "@type": "WebPage", "name": "Page not found"}, brand,
                canonical=False)
    # A Field notes post published in the last few minutes, before its own page is built, is shown by this page too
    # (site/js/fieldnotes.js), so a shared post's link preview reads as
    # AmbleBee rather than "Page not found". The tab's own title still says what happened.
    for old, new in ((f"Page not found · {SITE_NAME}", SITE_NAME), ("This page doesn't exist on AmbleBee.", "A little nudge to get out the door together.")):
        text = text.replace(f'content="{esc(old)}"', f'content="{esc(new)}"')
    (Path(out) / "404.html").write_text(text.replace("<title>", '<meta name="robots" content="noindex">\n<title>', 1), encoding="utf-8")

    newest = max(lastmod.values(), default=None)
    for u in ("/", "/search/"):
        if newest:
            lastmod[u] = newest
    if dates.get("roadmap.yaml"):
        lastmod["/roadmap.html"] = dates["roadmap.yaml"]
    sitemap = "".join(f"<url><loc>{esc(BASE + u)}</loc>" + (f"<lastmod>{lastmod[u]}</lastmod>" if u in lastmod else "") + "</url>"
                      for u in urls)
    (Path(out) / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sitemap}</urlset>\n',
        encoding="utf-8")
    trail = "What's new on AmbleBee, and what's coming next."   # the same as og:description in site/roadmap.html
    trail_card = share_card("page-roadmap", f"The Bee Trail: {trail}", badge="hive", eyebrow="Roadmap & changelog",
                            title="The Bee Trail", text=trail, note="amblebee.com/roadmap")
    (Path(out) / "cards").mkdir(parents=True, exist_ok=True)
    (Path(out) / "cards" / "cards.json").write_text(json.dumps(to_draw, ensure_ascii=False), encoding="utf-8")
    (Path(out) / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    mini_map(out, missions, catalog["packs"])
    for name, current in (("index.html", "index"), ("roadmap.html", "roadmap")):
        f = Path(out) / name
        text = f.read_text(encoding="utf-8")
        assert "<!--shared-head-->" in text, f"site/{name} lost its <!--shared-head--> line"
        text = text.replace("<!--shared-head-->", SHARED_HEAD).replace("<!--site-nav-->", nav_html(current)).replace("<!--site-footer-->", footer_html()).replace("<!--ideas-->", ideas_html(collections))
        text = text.replace("<!--vibes-->", vibes_html(collections)).replace("<!--live-count-->", str(stats["live"]))
        text = text.replace("<!--vibe-links-->", vibe_card(collections)).replace("<!--programs-->", build_programs.home_html(prog_list))
        if name == "roadmap.html":   # the Bee trail gets its own share card; the home page keeps the envelope
            old = re.search(r'<meta property="og:image" content="[^"]*">', text)
            assert old, "site/roadmap.html lost its og:image line"
            text = text.replace(old.group(0), f'<meta property="og:image" content="{esc(trail_card["url"])}">\n'
                                '<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">\n'
                                f'<meta property="og:image:alt" content="{esc(trail_card["alt"])}">\n'
                                f'<meta name="twitter:image" content="{esc(trail_card["url"])}">')
        f.write_text(text, encoding="utf-8")
    version_files(Path(out))
    return len(missions), len(packs), len(urls)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "_site"))
    ap.add_argument("--intake", help="local previews only: off, or a local Intake like http://127.0.0.1:8000 "
                                     "(left out, the pages use the live Intake, as on GitHub)")
    args = ap.parse_args()
    if args.intake:
        use_intake(args.intake)
    n, p, u = build_pages(args.out)
    print(f"Built {n} mission pages, {p} pack pages and a sitemap of {u} addresses -> {args.out}")


if __name__ == "__main__":
    main()
