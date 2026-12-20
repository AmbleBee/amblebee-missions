# Achievements and stamp book

The stamp book is rendered from mission completions, profile settings and optional server-granted stamps.

## Source map

- [site/js/stamps.js](../../site/js/stamps.js)
- [site/js/book.js](../../site/js/book.js)
- [site/js/done.js](../../site/js/done.js)
- [site/js/me.js](../../site/js/me.js)
- [site/js/plans.js](../../site/js/plans.js) (Did you go? on Plans lands what marking it done earned)
- [site/js/contribute.js](../../site/js/contribute.js) (Had My Say lands after a poll vote)
- [site/js/home-notes.js](../../site/js/home-notes.js)
- [site/js/profile.js](../../site/js/profile.js)
- CSS: [site/style.css](../../site/style.css), sections "---- stamps: the new-stamp moment", "the profile page (/me/)" (grep for the quoted banner text; the contents comment at the top lists every subject)
- Tests: [stamps.py](../../tools/smoke/stamps.py) (also Had my say and Thank you in [contribute.py](../../tools/smoke/contribute.py), the vote stamp in [votes.py](../../tools/smoke/votes.py)); `SMOKE_ONLY=stamp` runs all 12 with stamp in the name

## How it works and what to preserve

- `stamps.js` calculates earned stamps; `book.js` orders and renders them, and `home-notes.js` handles newly arrived notices.
- What lands after an action (Mark done, Did you go?, a backup brought in, a stamp setting saved) is only what that action added: take `AmbleStamps.held()` right before it and pass it to `gained(before)` right after. Never use `fresh()` for this. Its "seen" list (`amble.stamps.seen`) goes stale whenever stamps arrive without being looked at, such as a profile sync bringing completions from another device, Had My Say or a thank-you stamp, and old stamps then landed as new (fixed Dec 2026; regression test `t_mark_done_lands_only_the_stamps_it_earned`). `fresh()` still means "since this browser last looked" for the stamp book, and `freshGifts()` lands thank-you stamps on the homepage.
- Mission snapshots on completion records are deliberate: later mission catalog edits should not rewrite the historical facts used by a milestone.
- Planned Ahead needs a plan with a day, made at least a day before the mission was done. A mission saved for later (no day) doesn't count (Max, Dec 2026); completions already marked keep what they earned.
- Some stamps depend on settings (for example home state and anniversary), plans or explicit grants. Use the real computation rather than reconstructing the criteria from SVG names.
- Current behavior is derived, not a separate immutable ledger: `wouldLose` and the deletion flow in `done.js` warn when a removed completion would affect stamps. Changing that behavior requires a deliberate product decision.
- Founder principle: no engagement streaks or manufactured loss. A historical completion correction is not the same as a punishment for inactivity.

## When changing this system

Check `compute`, `earned`, `wouldLose` and the rendered book before updating stamp criteria. Test boundary counts, date/calendar edge cases, history correction, mission edits, sync and gifts. If implementing permanent awards independent of edited or deleted history, specify storage/migration and privacy behavior first.

## Related knowledge

- [Product intent](../principles.md)
- [Completion source](profiles.md)
- [Plans](planning.md)

---
Return to the [documentation index](../INDEX.md).
