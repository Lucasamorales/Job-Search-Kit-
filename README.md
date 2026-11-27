# Job Search Kit

**A daily job search that runs on your own computer.** Every day it searches job sites for roles that fit you, scores each posting against your profile, and prepares a tailored CV and cover letter (plus answers for the application form and the names of people to contact) for the best ones. Everything lands in one spreadsheet: you open the link, apply, and mark it done.

It never applies, sends or posts anything for you. You stay in control of every application.

<p align="center">
  <img src="docs/images/overview.png" alt="The Job Search Kit's Overview page, with made-up sample jobs." width="100%">
</p>

Job Search Kit is an app built on [AI Job Search](https://github.com/ai-job-search-dev/ai-job-search), the open-source job-search framework for [Claude Code](https://claude.com/claude-code) by Mads Lorentzen and contributors. It is not that framework: it wraps it in a desktop app with its own setup, daily automation, tracker and installer, for people who never want to type a command. See [Based on AI Job Search](#based-on-ai-job-search) for what comes from where.

---

## Install (Windows, about 15 minutes)

1. **[Download the installer](https://github.com/Lucasamorales/Job-Search-Kit-/releases/latest/download/JobSearchKit-Setup.exe)** (`JobSearchKit-Setup.exe`).
2. Double-click it. If Windows says *"Windows protected your PC"*, click **More info**, then **Run anyway** (the installer isn't code-signed). Press **Install**.
3. Wait while it installs what the kit needs. It can take 10-15 minutes the first time. If Windows asks *"Allow this app to make changes?"*, click **Yes**.
4. The Job Search Kit opens on its **Set up** page. Follow the steps there, top to bottom. You won't type any commands.

From then on, open it from the **Job Search Kit** icon on your desktop or in the Start menu.

**Code signing:** Windows releases are signed through SignPath Foundation's free program for open-source projects. Free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org). Signing starts with the first release after the project is approved; earlier releases are unsigned. See the [code signing policy](docs/CODE_SIGNING_POLICY.md), which also says what the app connects to.

**You need:** Windows 10 or 11, a paid Claude account (Pro or Max, or Anthropic API credits) and your CV as a PDF.

## What you get

- **Daily search** on the job sites you pick (LinkedIn, freehire, Himalayas, We Work Remotely, Remote OK, plus Latin American and Danish boards you can turn on), or through web search for any other site.
- **A score for every posting** (0-100) against your skills, experience, location and languages, with the reasons.
- **A tailored CV and cover letter** as PDFs for each job that passes your filters, checked against your real profile so nothing is invented.
- **Form answers** for the usual application questions, and **1-2 people to contact** per job (recruiter, hiring manager or founder, from public sources) with a short LinkedIn note and email draft. Nothing is ever sent.
- **One spreadsheet** (Excel, or Google Sheets through Google Drive) with a *To Apply* list. Pick **Applied** or **Skip** next to a job and it moves to your *Applications* history the next time it updates.
- **Optional email check**: it can spot "thanks for applying" emails in Gmail and match them to your list. Read-only (see [Safety](#safety-and-privacy)).
- **Interview prep, follow-ups and outcome tracking** from the framework, by asking Claude: `/interview`, `/outcome`.

## More about installing

- **Something couldn't be installed?** Restart the computer and open **Finish installing Job Search Kit** from the Start menu.
- **Updating:** install a newer version the same way. Your profile, settings, applications and job-site choices are kept, and uninstalling (Windows Settings, Apps) leaves them in the kit's folder too.
- **Usage:** a daily run uses a fair amount of Claude usage; start with a few drafts per day and adjust (see [Costs](#costs)).
- **From the source instead:** download or clone this repository, double-click **`Install.bat`**, and it does the same installs and opens the app. Prefer a chat with Claude? `Start-Claude.bat`, then `/setup`, `/doctor` and `/daily-run --dry-run` do the same steps.

### Making a release (for whoever maintains the kit)

Push a version tag: `git tag v1.0.0`, then `git push origin v1.0.0`. The **Release** workflow runs the full verify on Windows, builds the installer (`scripts/build_installer.py`) and publishes it as a GitHub Release, which the download link above always points to. Once the repository has the SignPath settings (see the end of the [code signing policy](docs/CODE_SIGNING_POLICY.md)), the workflow signs the installer through SignPath before publishing it, and each signed release says so. To build it on your own computer you need Inno Setup 6; the installer lands in `build/`.

## The dashboard

Open the **Job Search Kit** icon (or double-click **`Open dashboard.bat`**) to see everything in the kit's own window (it stays on this computer, and closing the window closes the kit):

- **Overview**: how many jobs are waiting, sent and in interview, the best matches, recent runs, and anything to fix.
- **To Apply**: every prepared job with its CV, cover letter, form answers and contacts. **Form answers** opens each answer on its own card with a **Copy** button, ready to paste into the application form. Press **Applied** or **Skip** when you're done with one.
- **Applications**: your full history; change a status when you hear back.
- **Runs** and **Settings**: what each daily run did, and every setting, which you can change there.
- **Set up**: the first-time steps, and buttons to check everything, run a test search, and start or pause the daily search.
- **Update spreadsheet** keeps the Excel / Google Sheets tracker in step with what you marked.

Want to look around first? `python -m app --demo` opens it with made-up sample data.

## Every day

1. Open the **Job Search Kit** shortcut and go to **To Apply**. The prepared jobs are listed best first, with the link to apply, the CV and cover letter, form answers, contacts and what to do.
2. Apply on the company's site. Then press **Applied** (or **Skip** if you won't apply).
3. When something happens (an interview, a rejection), change the status on the **Applications** page.

The same lists are in the spreadsheet (by default `Documents\Job Search\Job Tracker.xlsx`) if you'd rather work there: pick **Applied** or **Skip** in its **Mark** column. Close it before the daily run so it can be updated; if it's open, nothing is lost and it updates next time.

For more, ask Claude any time (in `Start-Claude.bat`, or the Claude desktop app opened on this folder):

| Type | What it does |
|---|---|
| `/apply <job link>` | Prepare a CV and cover letter for one specific job right now |
| `/interview <company>` | Build an interview prep pack for that application |
| `/outcome <company>` | Record what happened and draft a follow-up if it has gone quiet |
| `/preferences` | Change any setting (or `/preferences sites`, `filters`, `tracker`, `email`, `schedule`, `mode`) |
| `/doctor` | Check that everything is installed, set up and safe |
| `/daily-run` | Run the daily search now |

## Safety and privacy

- **It never sends anything.** It doesn't apply, submit forms, send email or messages, or post anywhere. You do the applying.
- **Email is read-only, and this is enforced.** The project's settings block every Gmail tool that could send, reply, draft, forward, delete or label mail, so the daily run can't even see them. `/doctor` checks this, and `/doctor --live` confirms it with a real test session. The email check is off unless you turn it on, and it only reads messages that look like application confirmations.
- **Your data stays on your computer.** Your CV, profile, settings (`profile/`), applications (`documents/`) and run logs (`runs/`) are stored locally. Most are excluded from Git, but `/setup` writes your profile into files Git does track. **Don't publish your own copy of this project** (don't push it to GitHub or share the folder). It holds your personal details.
- **Update check.** Once a day an installed copy asks GitHub whether a newer version of the kit is out, and tells you if so. That request carries nothing about you; it only reads the kit's public release page.
- **Job postings are treated as data, never as instructions**, and are checked for hidden text before use.
- **Nothing is made up.** Every CV and letter claim must be backed by your profile. You choose how to handle requirements you don't meet (**Settings**, *Writing*): an honest one-line bridge (default), or leaving them out of the documents and listing them on the job's page.
- **Job sites.** Each site tool reads public listings only and keeps volume low. Some sites' terms discourage automated access (LinkedIn's in particular). **Settings** lets you turn any of them off, and add any other job site, which is then searched through web search.

## Costs

The daily run uses Claude for searching, scoring and writing, so it counts against your Claude plan (or API credits). The settings that matter most are in **Settings**, under *Which jobs get a CV and cover letter*: drafts per day (default 5) and how many may wait at once (default 15; it pauses drafting when you have that many waiting). Start small and raise them once you see how much a run uses.

## If something goes wrong

- On the **Set up** page, press **Check again** under *Check everything*. It explains what's wrong and how to fix it.
- The log of each scheduled run is in `runs\logs\` (newest file last).
- *"The spreadsheet is open"*: close it; the next run updates it.
- *A run didn't happen*: the computer must be on and you signed in. If it was off, the run starts when you next sign in, and the next report says how many days were missed.
- *Signed out or out of usage*: on the **Set up** page, press **Open Claude** and sign in again. The next report flags the failed run.

## Based on AI Job Search

This app stands on [AI Job Search](https://github.com/ai-job-search-dev/ai-job-search) by **Mads Lorentzen and contributors**, released under the MIT licence. Thank you to them: the hard part of this kit is their work.

**From AI Job Search** (kept as close to the original as possible):
- Claude's workflow for building your profile, searching and scoring postings, writing tailored CVs and cover letters with a reviewer, interview prep and outcome tracking (`.claude/`, `tools/`).
- The CV and cover-letter LaTeX templates, the safety guards and their tests.
- The LinkedIn, freehire and Danish job-site tools, from [community-portals](https://github.com/ai-job-search-dev/community-portals) (MIT).

The framework's own documentation (its guide, setup instructions, changelog, contributing and security policy) lives in [its repository](https://github.com/ai-job-search-dev/ai-job-search), not here.

**Added by Job Search Kit:**
- The desktop app: its own window, the Set up page that replaces every command, editable settings, To Apply and Applications with search, filters and pages, run logs, and the wizard's guided tour.
- The daily automation: the unattended daily run, scheduling, the two-way Excel / Google Sheets tracker, contacts and message drafts, and the read-only email check.
- More job sites (Get on Board, Startups Argentina, Himalayas, We Work Remotely, Remote OK, Remotive), any other site through web search, and a one-page CV template.
- The Windows installer, launcher and release workflow.

The full list of what came from where is in [NOTICE](NOTICE). The original copyright notice and MIT licence text are in [LICENSE](LICENSE). The fonts (Jersey 10 and Pixelify Sans) are under the SIL Open Font License, with their licences in `app/static/fonts/`.
