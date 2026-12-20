# Mission packs and collections

Packs organize mission files and contain metadata; curated collections are a separate grouping input. Intake controls unpublished regional work before it reaches this public repository.

## Source map

- [missions/SCHEMA.md](../../missions/SCHEMA.md)
- [collections.yaml](../../collections.yaml)
- [tools/check_packs.py](../../tools/check_packs.py)
- [tools/mission_management/amble_checks.py](../../tools/mission_management/amble_checks.py)
- [tools/build_pages.py](../../tools/build_pages.py)
- [site/js/every.js](../../site/js/every.js)
- [tools/state_borders.py](../../tools/state_borders.py)
- [site/js/packfilter.js](../../site/js/packfilter.js)
- [site/js/map.js](../../site/js/map.js)
- CSS: [site/style.css](../../site/style.css), sections "the built pages:", "a pack's own page", "Browse by idea", "filters and sorting on a pack page", "pack maturity card" (grep for the quoted banner text; the contents comment at the top lists every subject)
- Tests: [packs.py](../../tools/smoke/packs.py) (tiers), pack page filters and distance in [toolbars_packs.py](../../tools/smoke/toolbars_packs.py), idea pages in [places_nav_pages.py](../../tools/smoke/places_nav_pages.py); `python tools/check_packs.py --strict`

## How it works and what to preserve

- Pack definitions and mission membership come from files in the catalog. Use the schema for metadata and hierarchy.
- `collections.yaml` groups missions into curated experiences; the page builder generates navigable views.
- Shared checker helpers `pack_tier`, `tier_table` and `live_stats` summarize live catalog coverage; the visible map and listing status depend on counts rather than a guess about readiness.
- `every.js` draws Search's "Start with a place" (the home state card, reading profile settings where available, and the Every state card that follows Distance from; see [discovery](mission-discovery.md)). The old Every mission page (`/missions/`) with a card per state is gone: it redirects to Search, and states are reached from the Every state card, its All states list, the map and the toolbar's state menu. Amble Anywhere differs from a regional pack and must remain useful without a location.
- Intake's own regional/hidden state governs what is eligible for publishing; public pack files alone cannot represent unpublished Intake work.

## When changing this system

Review the canonical pack schema, tier helpers and generated pages before changing rank thresholds or country behavior. Run pack validation, catalog build and smoke tests; check zero-count packs and anywhere behavior. Coordinate country/publish permissions with Intake.

## Related knowledge

- [Map and tier display](maps.md)
- [Mission source](mission-catalog.md)

---
Return to the [documentation index](../INDEX.md).
