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
- On generated pack and collection pages, `packfilter.js` applies filters and sort to already rendered cards. It also builds their toolbar, drawn as soon as the script runs so the list doesn't jump when `catalog.json` (about 1 MB) arrives: only the pack menu's choices, the filter panel and the wiring wait for it, a Set made meanwhile is applied then, and if the catalog fails the toolbar is removed and the plain list stays. The toolbar is a two-line "tidy tray" whose look is described in [interface design](../standards/design.md); tests find its parts by class (`.pf-search`, `.pf-modes`, `.pf-place`, `.pf-from button`, `.pf-pack`, `.pf-sort`, `.pf-more`, `.pf-count`, `.pf-place-msg`), so keep those names. Its Filters panel (`#pf-panel`) has two tabs with real tab keys (`role="tablist"`, arrow keys, Home and End, `aria-controls` to each `tabpanel`): "The basics" (who, how long, effort, cost, inside or out, time of day, right now) and "Kinds of mission" (the themes, in families, with a "Find a kind" search that only narrows which chips show). Each tab, row and family shows its picked count, and the footer has Clear all (which also empties Find a kind) and "Show N missions", which closes the panel. Every chip is still a `<label><input>` in its `[data-pf]` box, so `read()`, URLs and tests are unaffected; tests also use `#pf-tab-basics`, `#pf-tab-kinds`, `.pf-find-in`, `.pf-show`, `.pf-x` and `.pf-nokind`. The tab keys and Find a kind are `filterTabs()` and `findKinds()` in `core.js`, shared with the homepage sheet. Theme families come from `catalog.json` (`theme_families` and each theme's `family`, set in `THEME_FAMILIES` in `tools/mission_management/amble_checks.py`, see the schema's Theme Families) and are grouped by `themeFamilyGroups()` in `core.js`, which the homepage sheet uses too; within a family, themes with matches come first. Families are display only: filtering, counts and query parameters use theme ids as before. Active filter chips (Plane WEB-42) belong under the toolbar in `.pf-under`, not in the panel. `search.js` tokenizes and scores mission text, including whole-word matching, prefix matches and ranking.
- The homepage's "Where are you?" sheet (`#pick-sheet` in `site/index.html`) keeps its location part on top (ZIP or city with Set, Use my location, the privacy line, Within and mi / km once a place is set, Pick from). Its filters use the Filters panel's two tabs (`#ft-basics` / `#ft-kinds`, panels `#fp-basics` / `#fp-kinds`), which stay at the top of the sheet as it scrolls and count their own picks (`browse.js`). The basics are every basic filter as labelled rows, with the Who's coming and "Go right now" help under their rows; "Hide ones we've done" (`#new-field`) sits in the Right now row and still only shows once something is done. Kinds of mission has Find a kind (`#find-kind`, `#no-kind`) and the families (`#themes-field`). There is no More filters fold any more. Without any themes the tabs stay hidden and The basics is all there is. The footer is unchanged (count, Clear filters, which also empties Find a kind, Done, "Open a mission · N"). Every chip is still in its `[data-filter]` box, so `readFilters()`, `?cost=` / `&themes=` links and the URL sync are unchanged, and the place never goes in the address. Tests use `more_filters(page, tab)` to reach a tab.
- Segmented toggles slide: the moods (homepage `.mood-track` and the list toolbar's `.pf-modes`), both filter tab sets and mi / km share `AmbleUtil.slidePill()` in `util.js`, which puts one `.seg-thumb` pill under the picked segment and returns a function to call after a change made in code (a `?mode=` link, Clear all). The homepage calls those through `slideAll()` in `main.js` on every refresh. The look is in [interface design](../standards/design.md).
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
