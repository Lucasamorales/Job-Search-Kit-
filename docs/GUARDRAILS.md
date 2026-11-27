# Guardrails

Corrections from the human, one line each: date, mistake, correction. A second strike on the same
mistake becomes a deterministic check (lint rule, type, test or API change), not more prose here.

| Date | Mistake | Correction |
|---|---|---|
| 2026-11-27 | The kit opened in a browser tab; the user expected an app. | It opens in its own app window (`app/window.py`) and closing the window closes the kit. |
| 2026-11-27 | Background commands (daily-task check, the health check's programs) flashed terminal windows when the kit ran from its icon. | Every program the app starts passes `creationflags` (`app.system.NO_WINDOW`); enforced by `app/tests/test_no_console.py`. |
