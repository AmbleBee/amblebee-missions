# Mission planning and calendars

Plans let visitors schedule an experience and optionally add it to an external calendar. Current-mission progress is separate from a future plan.

## Source map

- [site/js/plans.js](../../site/js/plans.js)
- [site/js/current.js](../../site/js/current.js)
- [site/js/done.js](../../site/js/done.js)
- [site/js/profile.js](../../site/js/profile.js)
- [pages/me-plans.html](../../pages/me-plans.html)
- [site/js/stamps.js](../../site/js/stamps.js)
- [tools/smoke_test.py](../../tools/smoke_test.py)

## How it works and what to preserve

- `plans.js` creates calendar event details and offers Google Calendar, Outlook and ICS exports. Calendar links are user-triggered actions involving an external service, not automatic delivery.
- `done.js` stores plans, settings and current-mission state; optional profiles sync them. `current.js` handles start/stop and active completion prompts.
- Planning metadata can influence Planned Ahead and completion history. Preserve date semantics and original completion context.
- Local day, start time, duration and timezone conversion require attention. A day-only plan must not become an unintended timed event.
- Plan removal and completion should reconcile cleanly between devices and views.

## When changing this system

Test day-only and timed plans, all calendar formats, local time and daylight saving boundaries, editing/removing plans, completion and sync. Do not send actual events to a user's calendar during tests.

## Related knowledge

- [Local and synced state](profiles.md)
- [Planned stamps](achievements.md)

---
Return to the [documentation index](../INDEX.md).
