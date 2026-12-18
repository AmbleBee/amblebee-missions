# Discovery, filtering and mission reveal

Mission discovery combines the compiled catalog, current visitor choices, search and location lookup. Home reveal and generated list pages have different wiring.

## Source map

- [site/js/core.js](../../site/js/core.js)
- [site/js/main.js](../../site/js/main.js)
- [site/js/filters.js](../../site/js/filters.js)
- [site/js/browse.js](../../site/js/browse.js)
- [site/js/reveal.js](../../site/js/reveal.js)
- [site/js/packfilter.js](../../site/js/packfilter.js)
- [site/js/search.js](../../site/js/search.js)
- [site/js/ticket.js](../../site/js/ticket.js)
- [site/js/gift.js](../../site/js/gift.js)
- [site/js/image.js](../../site/js/image.js)
- [site/js/util.js](../../site/js/util.js)
- [tools/smoke_test.py](../../tools/smoke_test.py)

## How it works and what to preserve

- `core.js` maintains shared catalog/state/helpers; `main.js` wires startup, place lookup, queries, pack pills, refresh and home routing. `filters.js` owns reading and testing selected filters.
- `browse.js` shows result/theme counts based on the other active picks. Zero-match reporting is an explicit visitor action, not a passive collection event.
- `reveal.js` chooses and presents missions, manages its local deck/repeats and handles reveal routing. `ticket.js` renders the chosen mission and its actions; gift and image modules handle sharing and browser-generated art.
- On generated pack and collection pages, `packfilter.js` applies filters and sort to already rendered cards. It also builds their toolbar, drawn as soon as the script runs so the list doesn't jump when `catalog.json` (about 1 MB) arrives: only the pack menu's choices, the filter panel and the wiring wait for it, a Set made meanwhile is applied then, and if the catalog fails the toolbar is removed and the plain list stays. The toolbar is a two-line "tidy tray" whose look is described in [interface design](../standards/design.md); tests find its parts by class (`.pf-search`, `.pf-modes`, `.pf-place`, `.pf-from button`, `.pf-pack`, `.pf-sort`, `.pf-more`, `.pf-count`, `.pf-place-msg`), so keep those names. `search.js` tokenizes and scores mission text, including whole-word matching, prefix matches and ranking.
- Changes to filters may affect counts, zero-results suggestions, query URLs, mission eligibility and theme chips. Keep distance handling and the distinction between place-dependent and anywhere missions consistent.

## When changing this system

Check both the home/reveal flow and a generated pack/list page. Test combinations of filters, no matches, home location unset/set, history exclusions, share URLs and rendering without exposing precise location by accident. Read map and privacy docs if the change touches location.

## Related knowledge

- [Location and map](maps.md)
- [History and exclusions](profiles.md)
- [Data collection](../standards/privacy.md)

---
Return to the [documentation index](../INDEX.md).
