# Interface design conventions

Extend the existing AmbleBee site vocabulary rather than inventing a new look for each feature.

## Source map

- [site/style.css](../../site/style.css)
- [site/index.html](../../site/index.html)
- [site/fonts/fonts.css](../../site/fonts/fonts.css)
- [site/js/ticket.js](../../site/js/ticket.js)
- [site/js/reveal.js](../../site/js/reveal.js)
- [tools/build_pages.py](../../tools/build_pages.py)
- [tools/check_contrast.py](../../tools/check_contrast.py)

## How it works and what to preserve

- Preserve global typography, theme tokens and the site's existing buttons, cards, sheets and navigation patterns. Fonts/assets have their own licensing.
- Prefer reusable styling over repeated inline declarations. Consider both light/dark colors, mobile and desktop breakpoints, long names and narrow panels.
- Preserve meaning without color alone; a status label and usable contrast matter more than ornamental treatment.
- Do not add intrusive or gamified retention elements that conflict with the product principles. Keep clear action copy and useful empty/error states.
- A feature being tested carries the `.beta-tag` pill (honey, small capitals) beside its title and button, first used by [photo cards](../systems/photo-cards.md). Drop the tag rather than restyle it when a feature graduates.
- The site footer (`footer_html` in `tools/build_pages.py`, `.foot` rules in `site/style.css`) is kept short: the bee mark alone (`site/favicon.svg`) in a honey-rimmed hexagon, each link column as a 3 x 2 grid, and Follow along as honey hexagons. Each hexagon holds its platform's official mark (paths from Simple Icons, CC0) unaltered and in one color, because the platforms' brand rules forbid redrawing or reshaping them; the link's `aria-label` carries the name and the icon is `aria-hidden`. Each hexagon also shows its platform's name in a white tooltip (`.foot-tip`, CSS only) on hover and on keyboard focus (`:focus-visible`), for people who don't know the logo; the tip is `aria-hidden` so screen readers hear the name once, the end tips line up with their hexagon's outer edge so they never run past the footer, the phone layout keeps room under the row so a tip never covers the safety strip, and reduced motion shows it at once, with no fade or slide. Touch screens have no hover, so on a phone the name is not shown before the tap (screen readers still announce it). Adding an account means adding its official path to `SOCIAL`, not drawing one; the tooltip uses the same name.
- The site header (`.top`: the brand in `site/index.html`, `site/roadmap.html` and the page template in `tools/build_pages.py`, links from `nav_html`, header rules in `site/style.css`) is a "tidy tray": the painted logo with "Missions" as a small label after a thin divider (logo only on small phones), then every link, Profile and More together in one paper tray. Inside it there is one button language: plain rounded links, the current page in a sage pill, Contribute solid honey, Profile a plain icon (solid sage once this browser has a profile), More on linen. Every header and More link marks its own page with `aria-current` (the `HERE` map in `nav_html`, matched to the `current=` each page passes; Search lights up on All missions), shown as the sage pill in the tray and in More or Menu. Links that don't fit fold into More (`site/nav.js`), so the tray stays on the logo's line; on phones it holds just Profile and Menu.
- The same tidy tray is used for the list toolbar on pack, vibe and All missions pages (`site/js/packfilter.js`, the "toolbar: a tidy tray" rules in `site/style.css`) and for the profile tabs (`.me-tabs`). In the toolbar, line 1 is the search (with a search icon) and the moods as one segmented pill, and line 2 is Distance from (pin icon), the pack menu, sort and Filters. A pack page has no search, so its moods share line 1 with sort and Filters. The current mood or tab is a sage-tint pill with a sage ring (the moods are three equal segments and that pill slides between them), the menus are plain pills with the shared select chevron, and Filters is the tray's one honey button (a honey ring in dark mode, like Contribute). The count and the "as the bee flies" note sit under the tray, where a row of active filters can go later.
- The list pages' Filters panel uses the same tray (the "Filters panel" rules after the toolbar in `site/style.css`): a paper tray whose header is a segmented pill of two tabs, "The basics" and "Kinds of mission", each with a sage count badge, plus "Find a kind" (Kinds tab only; under the tabs on phones) and a close X. The basics are labelled rows of segmented pills in two columns (one full-width column on phones); the kinds are the theme families in a linen band, family name on the left (above on phones), paper chips on the right. Families stay open on phones. A sticky footer holds Clear all and "Show N missions" (solid sage). Every filter chip (here and in the homepage sheet) is 44px tall, a picked chip gets a check mark as well as its color, and theme counts are a quiet number, not a pill.
- Segmented toggles slide. A choice of one among a few segments in a track (the homepage moods, the toolbar moods, the Filters tabs in the panel and in the homepage sheet, mi / km) uses `AmbleUtil.slidePill()` (`site/js/util.js`) and the "sliding toggles" rules in `site/style.css`: one pill glides under the picked segment in .22s, whatever the segments' widths, and the text color follows. Each toggle keeps its own pill color (sage tint on the list toolbar and tabs, solid sage on the homepage moods and mi / km). Without the script the picked segment wears its own pill, and with reduced motion the pill moves without a glide. A new segmented toggle should use the same helper rather than its own animation. Page links that only look like tabs (the profile tabs) don't slide, since each tab is its own page.
- The homepage's "Where are you?" sheet follows the Filters panel: location on top, then "Narrow it down" with the same two tabs (sticky at the top of the sheet while it scrolls), The basics as one column of labelled segmented rows (legend above on phones) with their help text under them, and Kinds of mission as Find a kind over the families. The sheet itself is linen, so its tracks and the themes band are paper with a line ring, the reverse of the panel. On a phone, The basics scrolls about 1,200px instead of the old 2,600px.
- The mission Mark done box, once done, uses the same tray language (`.done-*` in `site/style.css`, markup in `site/js/done.js`, see [profiles](../systems/profiles.md)): one paper tray with no box inside it, "Done on [day]" with the day as a linen pill, Make a photo card as the tray's one honey button (a honey ring on dark honey in dark mode, like Contribute), a linen band with the thumbs as a segmented pill and "as a date" as a toggle pill (chosen = sage tint with a sage ring; the toggle stays a real checkbox covering the pill), then the note, a thin rule and quiet actions (Mark done again ringed, not solid; Remove small at the far right). Earlier times are collapsed linen rows under the tray. Every target stays 44px.
- Compare static templates and dynamically created cards: updates to shared visual components should feel consistent across routes.

## When changing this system

Preview narrow and wide layouts, both themes, long text and empty/error states. Run contrast checks and affected browser tests. If adding a text-on-background pair, review the contrast checker coverage.

## Related knowledge

- [Product values](../principles.md)
- [Accessibility](accessibility.md)

---
Return to the [documentation index](../INDEX.md).
