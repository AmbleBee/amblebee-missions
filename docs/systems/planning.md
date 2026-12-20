# Mission planning and calendars

Plans let visitors schedule an experience and optionally add it to an external calendar. Current-mission progress is separate from a future plan.

## Source map

- [site/js/plans.js](../../site/js/plans.js)
- [site/js/current.js](../../site/js/current.js)
- [site/js/done.js](../../site/js/done.js)
- [site/js/profile.js](../../site/js/profile.js)
- [pages/me-plans.html](../../pages/me-plans.html) and [pages/me-saved.html](../../pages/me-saved.html)
- [site/js/stamps.js](../../site/js/stamps.js)
- CSS: [site/style.css](../../site/style.css), sections "---- plans: Add to calendar", "Did you go?", "Coming up, on Your profile", "Add to plan: Someday", "On a mission (site/js/current.js)" (grep for the quoted banner text; the contents comment at the top lists every subject)
- Tests: [plans.py](../../tools/smoke/plans.py) (also the Planned chip in [mark_done.py](../../tools/smoke/mark_done.py), Add to calendar in the pop-up in [profile_page.py](../../tools/smoke/profile_page.py)); `SMOKE_ONLY=plan`

## How it works and what to preserve

- `plans.js` creates calendar event details and offers Google Calendar, Outlook and ICS exports. Calendar links are user-triggered actions involving an external service, not automatic delivery.
- `done.js` stores plans, settings and current-mission state; optional profiles sync them. `current.js` handles start/stop and active completion prompts.
- Planning metadata can influence Planned Ahead and completion history. Preserve date semantics and original completion context.
- Local day, start time, duration and timezone conversion require attention. A day-only plan must not become an unintended timed event.
- Plan removal and completion should reconcile cleanly between devices and views.
- A plan with no day is **Saved for later** (it was called Someday, then Want to do): saved with the star (`AmbleDone.want`) or "No day yet" in Plan this mission. It never expires, gets no calendar, reminder or "Did you go?", and is listed on the Saved for later profile tab (`/me/saved/`, `mountSavedPage` in `plans.js`). My plans only has dated plans, with a line pointing to Saved for later when something's there. Picking a day moves it rather than adding a second plan. Marking the mission done clears it, but only a dated plan makes the completion `via: "plan"` (Planned Ahead).
- Counts (`count.js`): `mission_saved` for a Save for later and `plan_dated` for a plan given a day, kept apart from `calendar_added`. A vote's automatic plan isn't counted.

## When changing this system

Test day-only and timed plans, all calendar formats, local time and daylight saving boundaries, editing/removing plans, completion and sync. Test that a mission saved for later shows only on Saved for later, and moves to My plans (not copied) when it gets a day; the tab counts in `metabs.js` follow the same split. Do not send actual events to a user's calendar during tests.

## Related knowledge

- [Local and synced state](profiles.md)
- [Planned stamps](achievements.md)
- [Mission marks counted for Stats](../standards/privacy.md)

---
Return to the [documentation index](../INDEX.md).
