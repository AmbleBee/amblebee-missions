# Website data and privacy

The public privacy page and actual caller behavior must agree. This document is a routing aid, not a legal determination.

## Source map

- [pages/privacy.html](../../pages/privacy.html)
- [site/js/count.js](../../site/js/count.js)
- [site/js/stats.js](../../site/js/stats.js)
- [site/js/main.js](../../site/js/main.js)
- [site/js/profile.js](../../site/js/profile.js)
- [site/js/done.js](../../site/js/done.js)
- [site/js/intake.js](../../site/js/intake.js)
- [site/js/packfilter.js](../../site/js/packfilter.js)
- [tools/build_pages.py](../../tools/build_pages.py)
- [site/js/photocard.js](../../site/js/photocard.js)

## How it works and what to preserve

- Most mission interaction and local history stays in the browser by default. Optional profile synchronization and intentionally submitted forms use Intake.
- `count.js` sends first-party page/action counts. The four mission marks (Save for later, planned for a day, done, Not for us) go as `want` / `dated` / `done` / `nope` with the mission slug only, as daily totals; taking a mark off isn't sent. The privacy page and FAQ say so. The Search page's All and Field notes scopes search an index built into the page, so search words stay in the browser; Distance from stays in the page too (never in the address). Place lookup counting uses state-level information; explicit search/no-match requests can contain selected text or place details when the visitor asks for help.
- The repository also contains consent-gated Google Analytics code (`stats.js`) and loads it from generated page head definitions. Do not assume all third-party analytics are already removed. Verify the current deployment/consent path before making claims.
- Photo cards ([photo-cards.md](../systems/photo-cards.md)) never send, store or sync the visitor's photo; it is drawn on a canvas in the browser and dropped when the dialog closes. The card has no address or coordinates, the optional line is never filled from the private note, and card use isn't counted.
- Profile links, recovery information and status links are private; avoid sending them in telemetry, logging or external referrers.
- Do not add collection silently. Review payload, purpose, retention, opt-in/opt-out, downstream storage and public wording together. Future regional requirements are not implemented solely by adding a pack.

## When changing this system

Check both browser network requests and Intake handlers with local synthetic input. Update the public privacy explanation when behavior actually changes, check GPC/consent behavior, and ask for explicit approval before introducing new tracking or data destinations.

## Related knowledge

- [API boundary](../systems/intake-integration.md)
- [Product principles](../principles.md)

---
Return to the [documentation index](../INDEX.md).
