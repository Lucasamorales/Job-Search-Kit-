# /preferences - Daily search settings

Sets up (or changes) how the daily search works: what to look for, which job sites to use, which jobs get a tailored CV and cover letter, where the tracker spreadsheet lives, whether to check email, and when to run. It writes everything to one file, `profile/config.yaml`, which stays on this computer (the `profile/` folder is never committed to git).

`$ARGUMENTS`: empty (go through everything, or show the current settings if they exist), or a topic to change just that: `sites`, `filters`, `tracker`, `email`, `writing`, `contacts`, `schedule`, `mode`.

## How to talk to the user

- Plain, friendly language. No jargon: say "job sites" not "portals", "spreadsheet" not "backend", "practice run" not "dry run".
- Ask **one small group of questions at a time** (3-4 at most), with the suggested answer filled in, so the user can just say "yes" or correct one thing.
- Suggested answers come from what `/setup` already wrote: `CLAUDE.md`, `.claude/skills/job-application-assistant/01-candidate-profile.md`, `04-job-evaluation.md` and `.claude/skills/job-scraper/search-queries.md`. Never make up personal details: leave a field empty if nothing supports it.
- Everything can be changed later with `/preferences <topic>`. Say so once.

## Step 0 - Start from the current file

- If `profile/config.yaml` exists, read it, show a short summary (one line per group below) and ask what to change; with a topic in `$ARGUMENTS`, go straight to that group. Change only what the user changes.
- If it does not exist, start from `config/config.example.yaml` (copy its structure and comments; keep `version: 1`).

## Step 1 - About you (for application forms)

Confirm: full name, email, phone, city and country, LinkedIn / GitHub / portfolio links, work authorization (which countries they can work in without sponsorship), notice period, English level, and pay expectation (min/max, currency, per month or year). Explain: these are only used to pre-fill form answers; anything left empty is marked "answer it yourself" in the drafts, never guessed.

## Step 2 - What to look for

- Job titles to search for (from `search-queries.md`; 3-8 titles).
- Languages they can work in.
- Home city and country; remote jobs OK?; which regions a remote job may be limited to and still fit (e.g. "worldwide", "Europe", "Latin America"); cities where on-site or hybrid is fine.
- On-site or hybrid in another city of their country: skip, flag for review, or OK? Jobs that need moving abroad: skip, flag, or OK?

If the titles or locations differ from `search-queries.md`, offer to update it with `/setup --section search` afterwards.

## Step 3 - Job sites

List every job site under `.agents/skills/` (read each `SKILL.md`'s `name`, one line of its description and its `enabled:` value) in a short table: site, what it covers (country / remote / tech-only), on or off. Recommend on/off from their country and job titles:
- **LinkedIn** (`linkedin-search`) and **freehire** (`freehire-search`): any country. Note plainly that LinkedIn's terms don't allow automated access; the tool keeps volume low and reads only public listings, and it can be turned off.
- **Himalayas, We Work Remotely, Remote OK** (remote jobs, any country), **Remotive** (off by default: its site asks automated tools not to use its feed).
- **Get on Board, Startups Argentina**: Latin America. **Jobindex, Jobnet, Jobbank, Jobdanmark**: Denmark.
- No job site for their country? Searches still run through web search, and `/add-portal` can build one for a site they name.

To change one, edit the `enabled:` line in that site's `.agents/skills/<name>/SKILL.md` frontmatter (`true` or `false`, keep the comment). Say that Claude will ask permission for each of these edits; that's expected.

## Step 4 - Which jobs get a CV and cover letter

- Minimum score (default 60 out of 100; 70+ means fewer, closer matches).
- Lowest acceptable pay, if any (a job is skipped only when its stated **maximum** is below this).
- How many new drafts per day (default 5) and the most drafts waiting at once before it pauses (default 15). Explain: each draft takes Claude time and usage, and drafts that wait too long go stale.
- Wait between applications to the same company (default 5 days); skip companies that said no recently (default 90 days).

## Step 5 - Writing

- CV style: the framework's 2-page CV, or a 1-page CV. If they pick 1-page, run `/add-template --use harvard-one-page` after saving (it switches every future CV to `templates/cv/harvard-one-page/`), then check its contact line shows their details.
- Requirements the user doesn't meet ("gap policy"), explained neutrally:
  - **honest_bridge** (default): the letter acknowledges a missing requirement in one honest sentence and links it to related experience.
  - **omit**: missing requirements are simply not mentioned (never claimed); they are listed in the tracker to prepare for the interview.
- Draft answers for application-form questions too? (default yes)

## Step 6 - Contacts and outreach

Find 1-2 people per job the user could write to (recruiter, hiring manager, or a founder at a small company), from public professional sources only, plus a short LinkedIn note and email draft for each job? (default yes). Nothing is ever sent. Keep guessed email addresses (always labelled "guessed, verify")? (default yes)

## Step 7 - The tracker spreadsheet

Ask which they prefer:
- **Excel** (default): a file on this computer, default `~/Documents/Job Search/Job Tracker.xlsx`.
- **Google Sheets**: the same file kept inside their Google Drive folder. They need **Google Drive for desktop** installed (it adds a "Google Drive" drive, usually `G:\My Drive`). Set the path to e.g. `G:/My Drive/Job Search/Job Tracker.xlsx`, then they open it from drive.google.com with Google Sheets: Sheets edits the file in place and Drive syncs it back. Tip: marks made in Sheets reach the next run once Drive has synced (a minute or so).
- **CSV**: a plain file any program opens; marks are made by asking Claude ("mark <company> as applied").

## Step 8 - Email check (optional)

Explain: once a day, Claude can look in their Gmail for "thank you for applying" emails and match them to the drafts, so they don't have to mark them by hand. It **only reads**: the project blocks every Gmail tool that could send, reply, draft, delete or label. It reads only messages matching those phrases since the last run. Options: off (default), **propose** (lists matches in the daily report; they mark them), or **mark_applied** (marks clear matches automatically).

If they turn it on: Gmail must be connected to their Claude account (claude.ai > Settings > Connectors > Gmail). `/doctor` checks it.

## Step 9 - When to run, and practice mode

- Daily start time (default 09:30). The computer must be on and they must be signed in at that time; if it was off, the run starts as soon as they next sign in.
- Start in **practice mode** (`run.mode: dry_run`, default): the first runs only search and score, so they can see what it finds before it writes any drafts. Switch to `draft` with `/preferences mode`.

## Step 10 - Save and check

1. Write `profile/config.yaml` (keep the comments from the example file so it stays readable).
2. Run `python tools/pipeline.py config check`. If it reports problems, fix them together and save again.
3. Run `python tools/pipeline.py init-tracker` (Excel only) and say where the spreadsheet is.
4. Summarise the settings in 6-8 short lines and finish with the next steps:
   > Next: run `/doctor` to check everything is ready. Then try a practice run with `/daily-run --dry-run`. When you like what it finds, double-click **Schedule daily run** in the project folder to run it every day.
