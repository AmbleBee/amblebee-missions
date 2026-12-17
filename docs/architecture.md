# Website architecture

The public website and mission catalog live in the same repository. It is a static build with browser-side JavaScript and an optional external Intake service, not a single server-rendered application.

## Source map

- [README.md](../README.md)
- [site/index.html](../site/index.html)
- [site/js/util.js](../site/js/util.js)
- [site/js/core.js](../site/js/core.js)
- [tools/build_catalog.py](../tools/build_catalog.py)
- [tools/build_pages.py](../tools/build_pages.py)
- [.github/workflows/pages.yml](../.github/workflows/pages.yml)

## How it works and what to preserve

- The authored inputs are YAML under `missions/`, `collections.yaml`, `roadmap.yaml`, static assets under `site/`, page templates under `pages/` and location/Field Notes data under `data/`.
- Python validators and builders turn those inputs into `catalog.json`, mission and pack pages, other generated pages and share assets. CI copies the site into a generated `_site/` and publishes that output.
- The home page loads deferred JavaScript in a deliberate order. Shared helpers and profile/completion state precede features; `core.js`, filters, ticket rendering, reveal and main wiring are separate responsibilities.
- Browser functions use shared globals and exported namespaces rather than a bundler; changing a symbol or order can affect multiple pages.
- Intake handles optional profile sync, feedback, submissions, messages, polls, visit counts and content administration. Some functions continue locally when Intake is unavailable. The mission catalog itself remains available as static output.
- The Hive is a consumer of the generated catalog according to the catalog builder's documentation; schema changes can therefore cross device and website boundaries. Hardware implementation is not included in this repository.

## When changing this system

Trace a change from authored source through the builder, browser and any external API contract. Do not edit generated `_site/` artifacts as source. For a site behavior change, run the affected validators, local preview and browser tests; for API changes, coordinate with Intake and test both ends.

## Related knowledge

- [Catalog](systems/mission-catalog.md)
- [External service boundary](systems/intake-integration.md)
- [Build workflow](workflows/build.md)
- [Browser conventions](standards/coding.md)

---
Return to the [documentation index](INDEX.md).
