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
- `browse.js` shows result/theme counts based on the other active picks, and keeps each theme chip inside its family as it reorders them. Zero-match reporting is an explicit visitor action, not a passive collection event.
- `reveal.js` chooses and presents missions, manages its local deck/repeats and handles reveal routing. `ticket.js` renders the chosen mission and its actions; gift and image modules handle sharing and browser-generated art.
- On generated pack and collection pages, `packfilter.js` applies filters and sort to already rendered cards. It also builds their toolbar, drawn as soon as the script runs so the list doesn't jump when `catalog.json` (about 1 MB) arrives: only the pack menu's choices, the filter panel and the wiring wait for it, a Set made meanwhile is applied then, and if the catalog fails the toolbar is removed and the plain list stays. The toolbar is a two-line "tidy tray" whose look is described in [interface design](../standards/design.md); tests find its parts by class (`.pf-search`, `.pf-modes`, `.pf-place`, `.pf-from button`, `.pf-pack`, `.pf-sort`, `.pf-more`, `.pf-count`, `.pf-place-msg`), so keep those names. Its Filters panel (`#pf-panel`) has two tabs with real tab keys (`role="tablist"`, arrow keys, Home and End, `aria-controls` to each `tabpanel`): "The basics" (who, how long, effort, cost, inside or out, time of day, right now) and "Kinds of mission" (the themes, in families, with a "Find a kind" search that only narrows which chips show). Each tab, row and family shows its picked count, and the footer has Clear all (which also empties Find a kind) and "Show N missions", which closes the panel. Every chip is still a `<label><input>` in its `[data-pf]` box, so `read()`, URLs and tests are unaffected; tests also use `#pf-tab-basics`, `#pf-tab-kinds`, `.pf-find-in`, `.pf-show`, `.pf-x` and `.pf-nokind`. Theme families come from `catalog.json` (`theme_families` and each theme's `family`, set in `THEME_FAMILIES` in `tools/mission_management/amble_checks.py`, see the schema's Theme Families) and are grouped by `themeFamilyGroups()` in `core.js`, which the homepage's More filters uses too; within a family, themes with matches come first. Families are display only: filtering, counts and query parameters use theme ids as before. Active filter chips (Plane WEB-42) belong under the toolbar in `.pf-under`, not in the panel. `search.js` tokenizes and scores mission text, including whole-word matching, prefix matches and ranking.
- The header's Search link is `/missions/all/#search` (old `/#search` and `/?q=` links redirect there through `main.js`). `#search` is only a signal for `packfilter.js` to put the cursor in the search box (`#pf-q`) without scrolling, so the page opens at the top with the header and heading in view; it scrolls only if the box would be out of sight. Don't give any element on these pages `id="search"`: the browser would jump to it and hide the header.
- Changes to filters may affect counts, zero-results suggestions, query URLs, mission eligibility and theme chips. Keep distance handling and the distinction between place-dependent and anywhere missions consistent.

## When changing this system

Check both the home/reveal flow and a generated pack/list page. Test combinations of filters, no matches, home location unset/set, history exclusions, share URLs and rendering without exposing precise location by accident. Read map and privacy docs if the change touches location.

## Related knowledge

- [Location and map](maps.md)
- [History and exclusions](profiles.md)
- [Data collection](../standards/privacy.md)

---
Return to the [documentation index](../INDEX.md).
