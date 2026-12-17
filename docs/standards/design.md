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
- Compare static templates and dynamically created cards: updates to shared visual components should feel consistent across routes.

## When changing this system

Preview narrow and wide layouts, both themes, long text and empty/error states. Run contrast checks and affected browser tests. If adding a text-on-background pair, review the contrast checker coverage.

## Related knowledge

- [Product values](../principles.md)
- [Accessibility](accessibility.md)

---
Return to the [documentation index](../INDEX.md).
