# Intake integration boundary

Website features call a separately deployed public API. The private staff interface is not a website dependency.

## Source map

- [site/js/util.js](../../site/js/util.js)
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

## How it works and what to preserve

- `AmbleUtil.API` is the shared API entry point; `intake.js` handles idea/report/contact/status flows and checks service availability before showing forms.
- `builder.js` fetches the schema from Intake so the interactive mission builder uses current catalog constraints. Keep the server responsible for acceptance checks.
- Profiles, messages, votes, field notes and visit counting have their own API callers. Preserve request/response compatibility, authentication boundaries, retry IDs and user-visible failure states.
- A status capability and profile credentials are private; do not expose these in generated public documents, external telemetry or shared links except as expressly intended.
- Changes to the mission, roadmap or program content flow back through an authorized Intake publish operation and the static CI build; accepting a form is not a public deploy.

## When changing this system

Find the exact route in Intake's public router before altering a payload. Test both caller and handler, including errors, unavailable service, duplicate sends, no credentials and private vs public fields. Use local fixtures and a disposable development configuration.

## Related knowledge

- [Profile synchronization](profiles.md)
- [Public/private boundaries](../standards/privacy.md)
- [Content publishing](../workflows/publishing.md)

---
Return to the [documentation index](../INDEX.md).
