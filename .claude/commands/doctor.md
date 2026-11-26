# /doctor - Check that everything is ready

Checks that the Job Search Kit is installed, set up and safe to run every day, and explains how to fix anything that isn't.

`$ARGUMENTS`: empty for the quick check, or `live` to also start a tiny test session that confirms which email tools the daily run can see (takes about a minute and a little Claude usage).

1. Run `python tools/doctor.py` (with `--live` if `$ARGUMENTS` is `live`). On Windows always `python`, not `python3`.
2. Read its checklist. Lines marked `[FIX]` must be fixed before the daily run; `[!]` are warnings; `[i]` are for information.
3. Reply in plain words, in this order:
   - One line: ready for the daily run, or how many things need fixing.
   - For each `[FIX]` and `[!]` line: what it means and the exact next step from its `->` line. Offer to do the steps you can do here (for example running `/setup`, `/preferences`, or `python tools/pipeline.py init-tracker`). Never offer to change `.claude/settings.json`; if the email-safety check fails, tell the user to download a fresh copy of that file.
   - If everything passes and practice mode is on, suggest a practice run: `/daily-run --dry-run`.
4. Do not change any file or setting yourself unless the user says yes to a step you offered.
