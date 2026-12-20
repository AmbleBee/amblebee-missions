# Mission Manager

Mission Manager is the local browser-based editor and quality dashboard. Intake runs the same application inside its private admin environment.

## Source map

- [tools/mission_management/__main__.py](../../tools/mission_management/__main__.py)
- [tools/mission_management/app.html](../../tools/mission_management/app.html)
- [tools/mission_management/writer.py](../../tools/mission_management/writer.py)
- [tools/mission_management/amble_checks.py](../../tools/mission_management/amble_checks.py)
- [tools/mission_management/coverage.py](../../tools/mission_management/coverage.py)
- [tools/mission_management/scoring.py](../../tools/mission_management/scoring.py)
- [tools/mission_management/linkcheck.py](../../tools/mission_management/linkcheck.py)
- [tools/mission_management/history.py](../../tools/mission_management/history.py)
- [tools/mission_management/setup_repo.py](../../tools/mission_management/setup_repo.py)
- [tools/mission_management/safety_test.py](../../tools/mission_management/safety_test.py)
- [tools/mission_management/history_test.py](../../tools/mission_management/history_test.py)
- [tools/mission_management/search_test.py](../../tools/mission_management/search_test.py)
- [tools/mission_management/linkcheck_test.py](../../tools/mission_management/linkcheck_test.py)
- [tools/check_copies.py](../../tools/check_copies.py)
- CSS: its own, inside [tools/mission_management/app.html](../../tools/mission_management/app.html) (not `site/style.css`); grep it rather than reading it whole
- Tests: `tools/mission_management/safety_test.py`, `history_test.py`, `search_test.py`, `linkcheck_test.py`

## How it works and what to preserve

- Launch with `python tools/mission_management` or point it at a separate catalog with `--repo`. Setup adds only missing starter resources; it must not overwrite existing work.
- `main()` line-buffers stdout, so whatever starts the manager (its tests, Intake, a log or a container) sees the start-up lines, including "Stop it with ...", as they print, even through a pipe. The safety and history tests wait for that line; don't remove the line buffering or rely on `PYTHONUNBUFFERED`.
- The manager's HTTP service uses `app.html` for editing. Its writer preserves untouched YAML lines/comments; saves preview deltas and reject invalid or stale edits.
- The link checker only contacts public websites. It refuses local, private-network and other non-public addresses (including `localhost`, `.local`/`.lan` names and names that resolve to private addresses), checks every redirect the same way, and reports a refused link as broken (or unknown when a redirect was refused) without requesting it. `linkcheck_test.py` covers this; keep it passing when changing `linkcheck.py`.
- Coverage, scoring, search, history and link checking serve different quality-management tasks. Treat reports as signals, not automatic approval of a destination.
- Publishing metadata is prepared by the editor; the actual site changes after a repository commit and successful deployment.
- Preserve the loopback-by-default, per-session authorization, explicit remote binding, stale-save refusal and configured hosted-mode behavior. Do not expose the editor as a public unauthenticated service.
- The shared checker is used by the build, so editor schema changes have a wider effect than an isolated UI edit.

## When changing this system

Run the relevant manager tests and shared catalog tests. Exercise an edit on a temporary copy: untouched fields should remain untouched and invalid/stale changes must be refused. Discuss changed manager endpoints or hosted behavior with Intake maintainers.

## Related knowledge

- [Schema and checker](mission-catalog.md)
- [Validation](../workflows/validation.md)

---
Return to the [documentation index](../INDEX.md).
