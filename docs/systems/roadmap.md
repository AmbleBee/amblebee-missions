# Public roadmap and status

The public roadmap displays project entries from authored YAML. Site notices provide a planned-maintenance signal independent of Intake uptime.

## Source map

- [roadmap.yaml](../../roadmap.yaml)
- [tools/build_roadmap.py](../../tools/build_roadmap.py)
- [site/roadmap.html](../../site/roadmap.html)
- [site/roadmap.js](../../site/roadmap.js)
- [site/roadmap.css](../../site/roadmap.css)
- [site/notice.json](../../site/notice.json)
- [site/js/util.js](../../site/js/util.js)
- Tests: `python tools/build_roadmap.py` (the CI check); the Bee trail page loads in [places_nav_pages.py](../../tools/smoke/places_nav_pages.py) (`t_built_pages_load`)

## How it works and what to preserve

- Edit `roadmap.yaml` rather than generated `roadmap.json`; `build_roadmap.py` validates and translates the data.
- Entry text supports `**bold**`, `` `code` ``, `[links](url)` and, in `site/roadmap.js`, line breaks (`\n` becomes `<br>`). Intake's Roadmap editor writes a multi-line summary as one quoted line with `\n`, and its preview mirrors the same rendering.
- The dedicated roadmap files render the public Bee Trail, distinct from an internal plan or the documentation index.
- `site/notice.json` is a static public notice; shared helpers render it independently of a live backend. Intake also has a dedicated authorized notice publishing flow.
- Do not expose private incident notes, internal identities, operational secrets or unapproved dates in public roadmap text.

## When changing this system

Run the roadmap builder and test the rendered page. Coordinate with Intake's roadmap and notice editors for format changes. Confirm the site looks sensible with a notice absent, present, or expired.

## Related knowledge

- [Build outputs](../workflows/build.md)
- [Public changes](../workflows/publishing.md)

---
Return to the [documentation index](../INDEX.md).
