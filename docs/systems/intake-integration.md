# Intake integration boundary

Website features call a separately deployed public API. The private staff interface is not a website dependency.

## Source map

- [site/js/util.js](../../site/js/util.js)
- [tools/fake_intake_routes.json](../../tools/fake_intake_routes.json) (the routes that fake answers, checked by Intake's CI)
- [site/js/intake.js](../../site/js/intake.js)
- [site/js/builder.js](../../site/js/builder.js)
- [site/js/profile.js](../../site/js/profile.js)
- [site/js/messages.js](../../site/js/messages.js)
- [site/js/votes.js](../../site/js/votes.js)
- [site/js/count.js](../../site/js/count.js)
- [site/js/fieldnotes.js](../../site/js/fieldnotes.js)
- [pages/report.html](../../pages/report.html)
- [pages/status.html](../../pages/status.html)
- [pages/contact.html](../../pages/contact.html)
- CSS: [site/style.css](../../site/style.css), sections "Suggest, Report, Contact and Status pages", "What's happened so far", "the mission builder", "site notice: planned maintenance" (grep for the quoted banner text; the contents comment at the top lists every subject)
- Tests: the stand-in Intake is [tools/smoke/fake_intake.py](../../tools/smoke/fake_intake.py) with its route list `tools/fake_intake_routes.json`; forms in [forms.py](../../tools/smoke/forms.py), failures and retries in [errors.py](../../tools/smoke/errors.py), which pages may call Intake in [privacy_reach.py](../../tools/smoke/privacy_reach.py), the site notice in [notice.py](../../tools/smoke/notice.py)

## How it works and what to preserve

- `AmbleUtil.API` is the shared API entry point. It's the live Intake unless the page has `<meta name="amble-intake">`, which only local previews get (`build_pages.py --intake`: `off` keeps every call on the preview server, or a local Intake's address); `intake.js` handles idea/report/contact/status flows and checks service availability before showing forms.
- `builder.js` fetches the schema from Intake so the interactive mission builder uses current catalog constraints. Keep the server responsible for acceptance checks.
- In the builder, each row of choices (`choices()`) is a named group: `field()` gives the label an id and the group `aria-labelledby` (and `aria-describedby` for its error), since a `<label for>` can't name a group. Choices that redraw the step (Date or adventure, gear) put focus back on the box just changed.
- Profiles, messages, votes, field notes and visit counting have their own API callers. Preserve request/response compatibility, authentication boundaries, retry IDs and user-visible failure states.
- Visit counting (`count.js` → `/hit`) always gets a 204, and Intake drops an action it doesn't know, so a new action (like the mission marks `want`, `dated`, `done`, `nope`, Dec 2026) can ship before Intake learns it; it just isn't counted until then. Intake lists the accepted ones in `app/visits.py`.
- Request IDs (WEB-35, WEB-39): the forms, mission feedback (`done.js`), status-page replies (`intake.js`) and Messages replies (`profile.js`) send a `request_id` from `AmbleUtil.requestId(kind, data)`. The same words sent again from the same tab reuse the ID, so Intake keeps one copy of a retry after a lost answer; `AmbleUtil.sent(kind)` lets it go once the send goes through. A repeat comes back as 201 with `"repeat": true`: feedback with the first `ref` while Intake still holds it (otherwise the box skips the permission question and just says thanks), a reply with the current conversation. An older Intake ignores the field.
- A status capability and profile credentials are private; do not expose these in generated public documents, external telemetry or shared links except as expressly intended.
- Changes to the mission, roadmap or program content flow back through an authorized Intake publish operation and the static CI build; accepting a form is not a public deploy.

## When changing this system

Find the exact route in Intake's public router before altering a payload. Test both caller and handler, including errors, unavailable service, duplicate sends, no credentials and private vs public fields. Use local fixtures and a disposable development configuration.

## Changing an API call

Intake owns the API contract. Its change policy (ADR-0002 in `amblebee-intake`, accepted) comes down to this for the website:

- **Merging here is going live.** If a change needs a new Intake route or field, Intake is deployed first, not just merged. This PR merges after that.
- **Cope with an older Intake.** A new feature treats a `404` or a missing response field as "not available yet" and hides itself or shows the usual trouble message. Then a late Intake deploy or an Intake rollback can't break a page.
- **Old code keeps running.** Open tabs keep the scripts they loaded, so Intake keeps an old route or field for at least 30 days after this site stops using it. Status (`/status/#…`) and vote (`/vote/#…`) pages keep working for as long as their links can be valid.
- **Keep the fake in step.** `tools/smoke/fake_intake.py` (`FakeIntake`, used by every browser test through `tools/smoke_test.py`) stands in for Intake with a hand-written fake. Update it in the same PR so it answers like the new Intake, and test the "not available" path too. The fake answers only the routes listed in `tools/fake_intake_routes.json`; Intake's CI checks every listed route and method against its real public API (its `tests/fake_api_test.py`), so a route the fake has and Intake doesn't fails there. That check covers routes and methods, not answer shapes: the reviewer still compares what each route returns.

## Related knowledge

- [Profile synchronization](profiles.md)
- [Public/private boundaries](../standards/privacy.md)
- [Content publishing](../workflows/publishing.md)

---
Return to the [documentation index](../INDEX.md).
