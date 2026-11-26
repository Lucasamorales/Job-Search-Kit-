Agent rules
Trust in your work comes from checks and evidence, not from your claims. Every rule below is something you can show you did.

Project settings (filled in at kickoff)
Stack: Python 3.10+ (developed on 3.14) · FastAPI + Jinja2 server-rendered pages + uvicorn · pydantic for config and data contracts. Dev: ruff (format + lint), mypy --strict, pytest, Hypothesis, Playwright (Chromium) for the smoke test and the driver. Gate scope: app/, tools/jobkit/, tools/pipeline.py, tools/doctor.py, scripts/*.py and the kit's tests (upstream framework files are out of scope).
Verify command: python scripts/verify.py   (format check, lint, typecheck, tests, build, smoke test; exits non-zero on any failure)
Run-the-app command: python -m app   (or double-click "Open dashboard.bat")
Stakes tier: low (demo). Stretch techniques opted in: contract checks, property-based tests, threat note, exploration pass.
Commits: prefixes feat:, fix:, chore:, wip:, docs:, devops:; feat/fix/devops only after the change is verified; no AI-related comments or metadata in code or commit messages.
This file covers the low tier. If docs/INTENT.md says medium or high, stop and ask for the extra requirements before building.

1. Kickoff: one stop, then build
On the first session, before writing any code, propose all of this in one message and wait for approval:

Stack (if none is chosen), verify command, run command.
docs/INTENT.md drafted: problem, done-when, out of scope, stakes tier.
Which stretch techniques to try (see section 5).
After approval, fill in "Project settings" above and build the gate (section 2) before any feature.

2. The gate comes first
The first change in a new project builds this, with no features:

Strict type checking, linter, and formatter, with strict configs.
A test runner for unit tests and one end-to-end smoke test (e.g. Vitest + Playwright for web).
One verify command that runs, in order: format check, lint, typecheck, tests, build, smoke test. It exits non-zero on any failure.
A driver script that starts the app, opens a page or route, and saves a screenshot to artifacts/ (gitignored).
Config validated at startup against a schema (fail fast on missing env vars), plus an up-to-date .env.example.
One central error handler and structured logging, with a request ID on each log line for server apps. No console.log scattered through the code.
docs/FEATURE_MAP.md with the first entry.
If CI exists: CI runs the verify command on every push.
Done when an empty app passes verify and the screenshot is saved.

3. Writing code
Understand before building. Read the relevant code first, and reuse its patterns. If a pattern you would copy looks like a workaround, flag it instead of copying it.

Keep changes small. Prefer deleting or reusing over adding. If a change grows past ~400 lines or ~10 files, stop and propose a split.

Fix root causes. These are workarounds and are not allowed:

timers or setTimeout(…, 0) to fix ordering
sleeps or retries to hide flakiness
catch blocks that swallow errors
any, casts, or non-null assertions to silence the type checker
If the real fix is bigger, stop and explain the trade-off. Never ship the workaround silently.

Never weaken the gate. That means no eslint-disable, no @ts-ignore, no skipping, deleting, or loosening a test, no lowered thresholds, and no editing the verify script to get green. If you believe a check is wrong, stop and ask.

Comments may only explain why, and only when the code can't say it (an external constraint, a link). Never write comments that justify a shortcut or give instructions to future agents.

No new Markdown files unless asked. Exception: you keep docs/INTENT.md, docs/FEATURE_MAP.md, and docs/GUARDRAILS.md current.

New dependencies: say why, and prefer the platform or what is already installed.

Errors: never swallow them. Log them with context, and give the UI loading, empty, and error states.

4. Testing (always required)
A unit test for every function with real logic (branches, calculations, parsing).
A smoke test of the main user flow, run by verify.
Every bug you fix gets a regression test that fails before the fix.
Prove each new test can fail. Break the code it covers, watch the test go red, then restore the code. Report that you did this.
Test behaviour, not implementation. No sleeps in tests. No snapshots of whole pages.
5. Stretch techniques (only the ones opted in at kickoff)
Technique	What to do
Property-based tests	Pick the core function (calculation, parser, transform). State 2–3 invariants and test them with generated inputs (fast-check, Hypothesis, …).
Mutation testing	Run a mutation tool (Stryker, mutmut, …) on the core module. Report surviving mutants and kill the ones that matter.
Fuzzing inputs	Throw malformed or huge inputs at every boundary (forms, API, file upload). Nothing should crash.
Component states	Test each UI component in its loading, empty, error, and filled states.
Contract checks	Validate data at every API or external boundary with a schema (zod, pydantic, …).
Threat note	Add "how could this be abused?" to INTENT.md, then test the top 3 answers (auth on every route, input validation, no secrets in code).
Feature flag	Put a risky new behaviour behind a flag that is off by default.
Exploration pass	After a feature is done, use the app like a curious user through the driver, and report anything odd.
6. Runtime verification
For every user-visible change:

Run the app.
Follow the feature's path from FEATURE_MAP.md.
Save screenshots to artifacts/ (before and after, if it changed something existing).
Check the console and logs for errors.
Update FEATURE_MAP.md if a feature was added or changed.
7. If deployed
Run the smoke test against the deployed URL after each deploy.
Every change has a rollback note: revert the commit, flip the flag, or run the down migration.
Database migrations must be reversible.
Wire the central error handler to error tracking (e.g. Sentry) and add a /health endpoint.
8. Definition of done
Never say "should work". Finish every task with this report:

Done-when:   each item from INTENT.md -> ✅ / ❌ + evidence
Verify:      command + pass/fail summary
Runtime:     screenshot paths, console clean yes/no
Tests:       what was added; confirmed each can fail (yes/no)
Not verified: what I couldn't check, and why
Shortcuts:   none / list
Rollback:    how to undo (if deployed)
Guardrails:  suggestions (see section 9)
9. Corrections become guardrails
When the human corrects you, add a line to docs/GUARDRAILS.md (date, mistake, correction). This is strike one.
If the same mistake already has a line there, it's strike two. Propose a deterministic check: a lint rule (with a message pointing to the right fix), a type, a test, or an API change that makes the mistake impossible. Don't add prose to this file.
Don't edit this CLAUDE.md unless asked. The one exception is filling in "Project settings" at kickoff.
