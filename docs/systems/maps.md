# Maps and location

The map and distance filters use catalog coordinates plus committed lookup data. Current location choices are primarily processed in the browser.

## Source map

- [pages/map.html](../../pages/map.html)
- [site/js/map.js](../../site/js/map.js)
- [site/js/main.js](../../site/js/main.js)
- [site/js/core.js](../../site/js/core.js)
- [site/js/util.js](../../site/js/util.js)
- [site/usmap.json](../../site/usmap.json)
- [tools/build_usmap.py](../../tools/build_usmap.py)
- [tools/build_cities.py](../../tools/build_cities.py)
- [tools/build_zips.py](../../tools/build_zips.py)
- [tools/check_pins.py](../../tools/check_pins.py)
- [data/zips.json](../../data/zips.json)
- [data/cities.json](../../data/cities.json)
- CSS: the map page's own `<style>` in [pages/map.html](../../pages/map.html); in [site/style.css](../../site/style.css), "Every mission and Browse by map" (the home page's map card) and "pack maturity card" (tier colors)
- Tests: [maps.py](../../tools/smoke/maps.py) (map shapes, keyboard), tier colors in [packs.py](../../tools/smoke/packs.py), ZIP and city lookups in [reveal_share.py](../../tools/smoke/reveal_share.py), [places_nav_pages.py](../../tools/smoke/places_nav_pages.py); `python tools/check_pins.py`

## How it works and what to preserve

- `map.js` renders country/state/mission detail views and coverage indicators; `site/usmap.json` contains the generated US honeycomb geometry.
- Keyboard and screen readers: the US map's state links are in A to Z order (Amble Anywhere last), and the "Jump to a state" menu above the map shows on every screen size. In a state, Tab goes through areas with missions in reading order; empty land stays clickable but is out of the Tab order (`tabindex="-1"`). When a move starts from inside the map page, focus goes to the new heading (`#map-hand`) after the redraw. Smoke test: "map works from the keyboard".
- `main.js` handles entered ZIPs/cities, distance preferences, geolocation and local place selection; `core.js` provides distance helpers.
- ZIP and city files are lookup inputs, regenerated with their builders rather than edited casually. Map pin correctness is the mission-specific coordinate field, not the center of its state.
- State-tier badges follow live mission totals. `check_pins.py` checks state consistency offline, but does not certify the visitor arrival point.
- Preserve privacy: counting a selected place by state is different from sending an exact ZIP/city with an explicitly requested no-match report.

## When changing this system

Test map navigation, sparse/no coverage, unit conversions, known coordinates, no place selection, and nearby filter consistency. Run `python tools/check_pins.py` and validate affected mission YAML. For coordinate edits, verify the actual practical arrival point from authoritative sources.

## Related knowledge

- [Coverage](mission-packs.md)
- [Distance filtering](mission-discovery.md)
- [Location handling](../standards/privacy.md)

---
Return to the [documentation index](../INDEX.md).
