
# AmbleBee Missions

**Less wondering what to do. More memories worth keeping.**

[Explore AmbleBee](https://amblebee.com) | [Suggest a Mission](https://amblebee.com/suggest/) | [Contribute](CONTRIBUTING.md)

AmbleBee is a free collection of date ideas, adventures, and little experiences designed to help people get out, try something new, and make memories.

Whether you're planning a date night, exploring a new city, looking for something to do with friends, or just trying to get out of the house, AmbleBee helps take the guesswork out of deciding what to do.

No subscriptions, no complicated planning, and no need to spend a fortune. Just pick a mission and go.

## How It Works

Every AmbleBee mission is a little invitation to experience something.

Missions can take you to a scenic overlook, an unusual museum, a quiet garden, or somewhere you've never thought to visit. Others can be completed right at home.

Each mission includes useful details to help you decide whether it's right for you:

- **Date or Adventure:** Something to enjoy together or on your own.
- **Time & Effort:** From easy outings to full-day adventures.
- **Cost:** Free experiences, affordable activities, and occasional splurges.
- **Setting & Season:** Indoor, outdoor, seasonal, and anytime activities.
- **The Mission:** A small challenge, experience, or photo prompt that makes the outing memorable.

You can explore individual missions, browse curated packs, or let AmbleBee choose your next adventure.

[Find your next mission](https://amblebee.com)

## Mission Packs

Missions are organized into collections called *Amble Packs*.

AmbleBee's official collection includes state-based packs and **Amble Anywhere**, a collection of experiences you can enjoy almost anywhere.

Packs can also be built around specific themes, locations, or interests.

The goal isn't to visit every destination or complete every mission. It's to find experiences that fit your life, your interests, and your sense of adventure.

## Help the Collection Grow

Some of the best adventures are the places and experiences people share with one another.

Know a hidden gem? Have an unusual date idea? Found an experience you think others would love?

**We'd love to hear about it.**

You don't need programming experience, a GitHub account, or a complete mission written out.

You can help by:

- **[Suggesting a mission](https://amblebee.com/suggest/)** — Share an idea and let us handle the research and writing.
- **Reporting an issue** — Use the report link on any mission to flag outdated or incorrect information.
- **Contributing directly** — Add or improve missions through a GitHub pull request.
- **Creating your own packs** — Use the included Mission Manager to organize a collection of adventures.

See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

## AmbleBee Mission Manager

**Build adventures without writing YAML by hand.**

This repository includes the AmbleBee Mission Manager, a local browser-based tool for creating, editing, checking, and organizing mission collections.

It's designed to make building packs easier, whether you're maintaining a few missions or managing an entire collection.

### What It Can Do

- **Create and edit missions** using a guided form.
- **Create new packs** without manually setting up their folders.
- **Track pack balance** across cost, difficulty, setting, and mission type.
- **Find missing categories** using the coverage dashboard and gap finder.
- **Check mission quality** and identify information needing attention.
- **Detect potential problems**, including duplicate locations, outdated reviews, and missing information.
- **Manage drafts** and publish missions after verification.
- **Preview changes** before they're saved to the mission files.

The Mission Manager edits local files in your repository. It does not require an online account.

### Launch the Mission Manager

Clone or download this repository, then run:

```bash
python tools/mission_management
```

The application starts a local web interface and prints the link to open in your browser. The link carries a key that changes every time you start it, so keep it to yourself. By default only your own computer can open it; to use it from a phone or laptop, start it with `AMBLE_BIND=0.0.0.0 python tools/mission_management` and open the printed Same Wi-Fi or Tailscale link there. `python tools/mission_management/safety_test.py` checks these rules.

It needs Python 3 and PyYAML (`pip install pyyaml==6.0.1`).

For the mission format and pack structure, see [SCHEMA.md](missions/SCHEMA.md).

## Repository Structure

| Location | Purpose |
|---|---|
| `missions/` | Mission files organized into packs |
| `tools/mission_management/` | Local Mission Manager and editing tools |
| `tools/` | Build scripts, checks, and utilities |
| `site/` | Website interface, styles, and JavaScript |
| `pages/` | About, Contact, Safety, Privacy, and other pages |
| `icons/` | Pack icons and website graphics |
| `data/` | City and ZIP code lookup data, and the Field Notes posts the site is built with |
| `collections.yaml` | Curated mission collections and themed pages |
| `roadmap.yaml` | Public project roadmap and updates |
| `.github/workflows/` | Automated testing and GitHub Pages deployment |
| `docs/` | Developer documentation: how each part of the site works (start at `docs/INDEX.md`) |

Each mission is stored as an individual YAML file, making it possible to maintain, validate, and organize the collection without requiring a database.

### Privacy and Visit Counting

Most of the site runs in the visitor's browser: ZIP codes, locations, and mission history stay there unless someone starts an optional profile. Visits are counted by AmbleBee's own server (`site/js/count.js`), with no cookies. IP addresses are never stored as they are: only a scrambled form, deleted after two days, and what's kept for good is daily totals. Browsers that send Global Privacy Control or Do Not Track aren't counted at all. That includes whether a visitor acted like a person, whether an opened mission was actually looked at, and the state (never the ZIP code or city) of a place someone typed in. Two buttons send a little more, only when tapped: "Look into it" after a search that found nothing (the words, plus the ZIP code or city if one is set), and after filters that left nothing (the ZIP code, distance and filters). Google Analytics (`site/js/stats.js`) is optional and loads only after a visitor says yes on the site's banner. `pages/privacy.html` explains all of it in plain language. If you change what the site counts, update that page in the same pull request.

## Development

AmbleBee is built as a static website using Python build scripts, HTML, CSS, and JavaScript.

The public website is hosted through GitHub Pages and automatically rebuilt when changes are pushed to `main`.

### Preview Locally

Install the required build dependency:

```bash
pip install pyyaml==6.0.1
```

Then run:

```bash
bash tools/preview.sh
```

This checks the mission collection, builds the website, and starts a local preview at:

`http://localhost:8811`

The preview never sends anything to the live AmbleBee Intake: forms, profiles and votes show that the intake isn't
answering. To try them against an Intake running on your computer, run
`INTAKE=http://127.0.0.1:8000 bash tools/preview.sh` (start that Intake with `ALLOWED_ORIGINS=http://localhost:8811`).

### Validate Missions

```bash
python tools/check_missions.py
```

GitHub runs more checks on every push and pull request: the checker's own tests, Mission Management's tests, the
roadmap, packs, map pins, mission numbers, icons, color contrast and Mission Management's copies. See
[docs/workflows/validation.md](docs/workflows/validation.md) and [docs/workflows/testing.md](docs/workflows/testing.md).

### Browser Testing

```bash
pip install playwright==1.64.1
python -m playwright install chromium
```

The tests open the site in `_site/` the way GitHub builds it, with a stand-in for the Intake. A `_site/` left by
`tools/preview.sh` has the Intake switched off, so the form, profile and vote tests fail there. Build it the way GitHub
does first (the "Build site" step in `.github/workflows/pages.yml`, plus the share cards), then run the tests:

```bash
rm -rf _site && cp -r site _site
python tools/build_catalog.py --out _site/catalog.json
python tools/build_roadmap.py --out _site/roadmap.json
python tools/build_icons.py --out _site/icons.json
python tools/build_pages.py --out _site
cp data/zips.json data/cities.json _site/
python tools/build_cards.py --out _site
python tools/smoke_test.py
```

The tests are in `tools/smoke/`, one module per part of the site. While working on one part, `SMOKE_FILE=votes python tools/smoke_test.py` runs just that module (see `docs/workflows/testing.md`).

The GitHub Actions workflow runs these tests in Chromium, Firefox, and WebKit on every pull request, and before a
deployment whenever code or pages changed (pushes that only change missions, the roadmap, Field Notes or the site
notice skip them).

New missions remain drafts until their details have been checked.

## The Bigger Picture

AmbleBee started with a simple problem: wanting to go on more dates and adventures, but never quite knowing what to do.

The missions are the first part of a larger idea.

The long-term vision brings together discovering adventures, capturing photographs, and keeping those memories through AmbleCam, a little camera, and the Hive, its companion photo frame.

AmbleCam and the Hive are still in development. The missions are available to explore today.

You can follow the project's progress on the [Bee Trail](https://amblebee.com/roadmap.html).

## Licensing

Mission content in `missions/` is shared under [Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)](LICENSE).

The mission content license does not automatically cover the website code, icons, or other assets.

Fonts have separate licenses included in `site/fonts/`. ZIP code and city lookup data originate from the U.S. Census Bureau and are public domain.

## A Little Adventure Goes a Long Way

You don't have to travel far, spend a lot, or plan something extraordinary to make a memory worth keeping.

Sometimes all it takes is a little curiosity and a reason to get out the door.

**Pick a mission. Go somewhere. Make a memory.**

[Start exploring at AmbleBee.com](https://amblebee.com)
