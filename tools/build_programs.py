"""Program pages (docs/systems/programs.md): amblebee.com/programs/ and /programs/<id>/, from programs/<id>.md.

build_pages.py calls write_programs() on every deploy. AmbleBee Intake's Preview button calls program_main() too
(from its approved copy of tools/), so the preview is drawn by exactly the code the site uses.

A program page: the "AmbleBee Program" label, its name, tagline and motto (over its header image, if it has one), the
About paragraph, then three tabs, each with its own link: Program (#program, the page itself, with a section list built
from its # headings), Missions (#missions, A to Z, closest first once a ZIP is set) and Read More (#read-more, Field
Notes posts tagged with the program in the intake's Blog editor, from data/fieldnotes/posts.json).

The page's Markdown is a small, safe subset: # / ## / ### headings, paragraphs, **bold**, *italic*, [links](https://…),
- and 1. lists, and > quotes. Everything else is shown as plain text; raw HTML never gets through.
"""
import html
import re
import shutil
from pathlib import Path

esc = html.escape
TAB_LINE = "Read about the program, find a mission near you, or dig into the Field Notes."
PANELS = (("program", "Program"), ("missions", "Missions"), ("read-more", "Read More"))


def slug(text, taken):
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "section"
    s, n = base, 2
    while s in taken or s in {p for p, _ in PANELS}:
        s, n = f"{base}-{n}", n + 1
    taken.add(s)
    return s


def inline(text):
    """**bold**, *italic* and [links](url) in one line of already-plain text. Links: http(s), mailto or site paths."""
    out, pos = [], 0
    for m in re.finditer(r"\[([^\]\n]+)\]\(([^)\s]+)\)", text):
        out.append(_emph(esc(text[pos:m.start()])))
        url = m.group(2)
        if re.match(r"^(https?://|mailto:|/[^/])", url):
            ext = url.startswith("http") and not url.startswith("https://amblebee.com")
            attrs = ' rel="noopener" target="_blank"' if ext else ""
            out.append(f'<a href="{esc(url)}"{attrs}>{_emph(esc(m.group(1)))}</a>')
        else:
            out.append(_emph(esc(m.group(0))))
        pos = m.end()
    out.append(_emph(esc(text[pos:])))
    return "".join(out)


def _emph(t):
    t = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"(?<![*\w])\*(?=\S)(.+?)(?<=\S)\*(?![*\w])", r"<em>\1</em>", t)


def markdown(text):
    """(html, sections): the page as HTML, and [(level, id, title)] for every # and ## heading (the section list)."""
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    out, toc, taken, para, i = [], [], set(), [], 0

    def flush():
        if para:
            out.append(f"<p>{inline(' '.join(x.strip() for x in para))}</p>")
            para.clear()
    while i < len(lines):
        ln = lines[i]
        h = re.match(r"^(#{1,3})\s+(.+?)\s*#*\s*$", ln)
        if h:
            flush()
            level = len(h.group(1))
            title = h.group(2).strip()
            sid = slug(title, taken)
            tag = f"h{level + 1}"   # the page's own title is the h1
            out.append(f'<{tag} id="{sid}">{inline(title)}</{tag}>')
            if level <= 2:
                toc.append((level, sid, re.sub(r"[*_`]", "", title)))
        elif re.match(r"^\s*([-*]|\d+[.)])\s+", ln):
            flush()
            ordered = bool(re.match(r"^\s*\d", ln))
            items = []
            while i < len(lines) and re.match(r"^\s*([-*]|\d+[.)])\s+", lines[i]):
                items.append(re.sub(r"^\s*([-*]|\d+[.)])\s+", "", lines[i]))
                i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>")
            continue
        elif ln.startswith(">"):
            flush()
            quote = []
            while i < len(lines) and lines[i].startswith(">"):
                quote.append(lines[i][1:].strip())
                i += 1
            out.append(f"<blockquote><p>{inline(' '.join(quote))}</p></blockquote>")
            continue
        elif not ln.strip():
            flush()
        else:
            para.append(ln)
        i += 1
    flush()
    return "\n".join(out), toc




def program_main(p, missions, packs, card, image_url="", posts_html=""):
    """The <main> of a program page: the title card (label, name, tagline and motto, over the header image when there
    is one), the About paragraph under it, and the tabs along the bottom edge of that part, then the linen band with the open tab: Program (the "On this page" card
    beside the text), Missions or Read More. p: the program (its fields and "body"); missions: the live missions in it;
    card(mission): a mission's card HTML; image_url: its header image's address; posts_html: its Field Notes cards."""
    body, toc = markdown(p.get("body") or "")
    rows = sorted(missions, key=lambda m: str(m["name"]).lower())
    def located(m):   # each card says where it is, for "closest first" (site/js/program.js)
        c = (m.get("place") or {}).get("coords")
        html_ = card(m)
        if isinstance(c, (list, tuple)) and len(c) == 2:
            html_ = html_.replace('<a class="card"', f'<a class="card" data-coords="{c[0]},{c[1]}"', 1)
        return html_
    cards = "".join(located(m) for m in rows)   # build_pages' mission cards, with the pack on top, A to Z
    toc_links = "".join(f'<a class="l{lv}" href="#{sid}">{esc(t)}</a>' for lv, sid, t in toc)
    jump = (f'<details class="prog-jump"><summary>Jump to a section</summary>{toc_links}</details>' if toc else "")
    prose = f'<div class="pg-prose prog-text">{jump}{body}</div>'
    program_tab = (f'<div class="pg-cols pg-cols-toc"><nav class="pg-toc" aria-label="On this page"><h2>On this page</h2>{toc_links}</nav>'
                   f'{prose}</div>' if toc else prose)
    seasons = p.get("season") if isinstance(p.get("season"), list) else []
    try:
        ix = min(1.0, max(0.0, float(p.get("image_x", 0.5))))
    except (TypeError, ValueError):
        ix = 0.5
    head_style = f' style="--prog-img:url(\'{esc(image_url)}\');--prog-x:{ix * 100:.1f}%"' if image_url else ""
    count = f' <span class="n">{len(rows)}</span>'
    tabs = "".join(f'<a role="tab" id="tab-{k}" href="#{k}" aria-controls="{k}" aria-selected="{"true" if k == "program" else "false"}"'
                   + ("" if k == "program" else ' tabindex="-1"') + f'>{label}{count if k == "missions" else ""}</a>'
                   for k, label in PANELS)
    return f"""<div class="page page-wide pg program-page" data-program="{esc(p['id'])}"{f' data-season="{esc(" ".join(seasons))}"' if seasons else ""}>
<section class="pg-hero prog-hero">
  <header class="prog-head{' has-img' if image_url else ''}"{head_style}>
    <p class="eyebrow"><a href="/programs/">AmbleBee Program</a></p>
    <h1>{esc(p.get('name') or p['id'])}</h1>
    <p class="hand">{esc(p.get('tagline') or '')}</p>
    {f'<p class="prog-motto">{esc(p["motto"])}</p>' if p.get("motto") else ""}
  </header>
  <p class="pg-lede">{esc(' '.join(str(p.get('about') or '').split()))}</p>
  <p class="prog-season" data-season-note hidden>This program is out of season right now. Everything is still here, so you can plan ahead.</p>
  <p class="prog-tabline">{esc(TAB_LINE)}</p>
  <div class="prog-tabs" role="tablist" aria-label="{esc(p.get('name') or '')}">{tabs}</div>
</section>
<section class="pg-band prog-band">
  <div class="prog-panel" id="program" role="tabpanel" aria-labelledby="tab-program">{program_tab}</div>
  <div class="prog-panel" id="missions" role="tabpanel" aria-labelledby="tab-missions" hidden>
  {('<div class="prog-near"><p class="hand">Experience the program for yourself: add your ZIP to find the closest mission.</p>'
    '<form class="prog-zip" data-zip><input type="text" autocomplete="postal-code" maxlength="40" '
    'placeholder="ZIP or city (US)" aria-label="ZIP code or city"><button type="submit" class="btn">Find</button></form></div>'
    '<p class="prog-zipmsg" role="status" data-zipmsg></p>'
    f'<div class="cards prog-cards">{cards}</div>') if rows else '<p class="empty">Missions for this program are on the way.</p>'}
  </div>
  <div class="prog-panel" id="read-more" role="tabpanel" aria-labelledby="tab-read-more" hidden>
  <h2 class="prog-rm-title">Field Notes about this program</h2>
  {f'<div class="fn-grid prog-posts">{posts_html}</div>' if posts_html else f'<p class="empty">Field Notes for {esc(p.get("name") or "this program")} are on the way.</p>'}
  </div>
</section>
</div>"""


def index_main(programs, counts):
    cards = "".join(
        f'<a class="card prog-card" href="/programs/{esc(p["id"])}/"><span class="card-top"><span class="no">AmbleBee Program</span></span>'
        f'<h2>{esc(p.get("name") or p["id"])}</h2><p class="s">{esc(p.get("tagline") or "")}</p>'
        f'<span class="meta"><span>{counts.get(p["id"], 0)} mission{"s" if counts.get(p["id"], 0) != 1 else ""}</span></span></a>'
        for p in programs)
    return f"""<div class="page page-wide">
<h1>Programs</h1>
<p class="hand">AmbleBee programs gather missions around one bigger idea, with a page on what it's about and why it matters.</p>
<div class="cards">{cards}</div>
</div>"""


def home_html(programs, shown=3):
    """The home page's "Explore programs" section, near the bottom: a few programs and a link to the rest."""
    if not programs:
        return ""
    cards = "".join(f'<a class="browse-card prog-home" href="/programs/{esc(p["id"])}/"><b>AmbleBee: {esc(p.get("name") or p["id"])}</b>'
                    f'<span>{esc(p.get("tagline") or "")}</span></a>' for p in programs[:shown])
    more = f'<p class="prog-more"><a href="/programs/">Every program</a></p>' if len(programs) > shown else ""
    return (f'<section class="programs-home" aria-labelledby="programs-title"><h2 id="programs-title">Explore programs</h2>'
            f'<div class="prog-home-cards">{cards}</div>{more}</section>')


def badge_html(m, programs):
    """ "Part of AmbleBee: After Dark" on a mission's page, for each published program it's in."""
    ps = [programs[x] for x in (m.get("programs") or []) if x in programs]
    if not ps:
        return ""
    return '<p class="prog-badge">' + " · ".join(
        f'Part of <a href="/programs/{esc(p["id"])}/">AmbleBee: {esc(p.get("name") or p["id"])}</a>' for p in ps) + "</p>"


def copy_images(root, out):
    src = Path(root) / "programs" / "images"
    if src.is_dir():
        shutil.copytree(src, Path(out) / "programs" / "images", dirs_exist_ok=True)
