# Guided tour: hooks for the front end

The tour is `app/static/tour.js` (the wizard; its steps are in `TOURS`). These are the fixed points it is
built on, so it never needs the Python side.

## Loading it

- Put the tour in `app/static/tour.js`. `base.html` loads it (with `defer`) on every page only when
  that file exists, so nothing changes until it's there. Restart the dashboard after adding it.
- Every page ends with `<div id="tour-root" data-state-url="/api/state" data-page="...">`: mount the
  tour UI there.
- `<body data-page="...">` and `#tour-root[data-page]` name the page: `setup`, `overview`,
  `to-apply`, `applications`, `runs`, `settings`.
- Remember what the user has already seen in `localStorage` (the dashboard keeps no tour state).

## State: `GET /api/state`

```json
{
  "complete": false,
  "current": "cv",
  "demo": false,
  "busy": null,
  "steps": [
    {"key": "claude", "title": "Connect your Claude account", "state": "done", "done": true, "task": null},
    {"key": "cv", "title": "Add your CV", "state": "current", "done": false, "task": null}
  ]
}
```

- Step keys, in order: `claude`, `cv`, `profile`, `questions`, `settings`, `check`, `test`, `daily`.
- `state` is `done`, `current` (the first unfinished step) or `todo`.
- `task` is the last background run for that step: `running`, `ok`, `failed`, `interrupted` or null.
- `busy` is the kind of task running right now (`profile-build`, `profile-finish`, `check`,
  `test-search`, `schedule`, `unschedule`), or null. While something runs, `/setup` reloads itself
  every 5 seconds.

## Anchors: `[data-tour="..."]`

| Page | Anchors |
|---|---|
| Every page | `nav-setup`, `nav-overview`, `nav-to-apply`, `nav-applications`, `nav-runs`, `nav-settings`, `close-app` (footer) |
| Set up | `setup-<step key>` (each step's box), `setup-complete`, `setup-claude-open`, `setup-claude-reopen`, `setup-cv-file`, `setup-cv-upload`, `setup-profile-build`, `setup-questions-form`, `setup-settings-open`, `setup-check-run`, `setup-test-run`, `setup-daily-start`, `setup-daily-pause` |
| Overview | `overview-counts`, `overview-best-matches`, `overview-sync` |
| To Apply | `to-apply-filters`, `to-apply-pages` (only with more than one page), `to-apply-list`, and in each row `job-what-to-do`, `job-open-posting`, `job-cv`, `job-cover-letter`, `job-form-answers`, `job-contacts`, `job-mark-applied`, `job-mark-skip` |
| Applications | `applications-filters`, `applications-pages`, `applications-list`, and in each row `application-status`, `application-status-save` |
| Runs | `runs-list`, and in each row `runs-open-log` |
| Settings | `settings-form`, `settings-<group>` (`about`, `search`, `sites`, `filters`, `writing`, `tracker`, `email`, `schedule`), `settings-save`, `settings-spreadsheet-sync` |

Row anchors repeat on every row: `document.querySelector` picks the first job, which is the best match.
Some anchors only exist in some states (for example `setup-claude-open` before Claude is connected,
`setup-daily-pause` once the daily search is on), so check before pointing at one.

Keep these names stable: tests and the tour both rely on them.

## Set up comes first

Before setup, Overview, To Apply, Applications and Runs send the user to `/setup?first=<page>`
(`overview`, `to-apply`, `applications`, `runs`). The tour then opens straight away with a "Set up comes first"
step pointing at the current step, whether or not the Set up tour was seen before.
