# Code signing policy

Free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org).

The Windows installer (`JobSearchKit-Setup-<version>.exe`) on this repository's
[Releases](https://github.com/Lucasamorales/Job-Search-Kit-/releases) page is built by GitHub Actions from
the tagged source in this repository (`.github/workflows/release.yml`), after the full test suite passes,
and is then signed through SignPath. Nothing is built or signed on a personal computer. Releases published
before signing was set up are unsigned.

## Team and roles

| Role | Who |
|---|---|
| Committers and reviewers | [Lucas Morales](https://github.com/Lucasamorales) |
| Approvers (approve each signing request) | [Lucas Morales](https://github.com/Lucasamorales) |

Every member uses multi-factor authentication on GitHub and on SignPath.

## What is signed

Only the installer built from this repository. It contains this project's code and the
[AI Job Search](https://github.com/ai-job-search-dev/ai-job-search) framework it is built on (MIT; see
[NOTICE](../NOTICE)). It downloads the programs the kit needs from their own publishers during installation
(below); those are not signed by this project.

## Privacy

This program does not send any information to other networked systems unless the person installing or
using it asks it to, with these exceptions, which are part of what it is for:

- **During installation** it downloads Git, Python, Bun and MiKTeX through Windows' own package manager
  (winget), Python packages from PyPI, and Claude Code from Anthropic (claude.ai). The job-site tools
  install their packages through Bun.
- **Claude.** The app's work (reading the CV, searching, scoring postings, writing CVs and cover letters)
  is done by Claude Code with the user's own Claude account, so that content goes to Anthropic, under the
  user's agreement with them.
- **Job sites.** The daily search reads public job listings from the sites the user turns on, and from web
  search.
- **Email (off unless turned on).** If the user turns on the email check, Claude reads, never sends,
  application-confirmation emails in the user's Gmail through their Claude account.
- **Update check.** Once a day an installed copy asks GitHub's public API for this project's latest
  release, to tell the user when a new version is out. That request carries no personal data.

Everything else (the CV, profile, settings, applications and run logs) stays on the user's computer. The
app never applies, submits forms, sends messages or posts anything for the user.

## Setting it up (maintainers)

1. SignPath Foundation approves the project and creates the SignPath organization and project.
2. In SignPath, create the artifact configuration from `.signpath/artifact-configuration.xml` and a
   release-signing policy that requires approval, then create an API token for a CI user.
3. In this GitHub repository, Settings, Secrets and variables, Actions:
   - secret `SIGNPATH_API_TOKEN`: the API token;
   - variables `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG` and `SIGNPATH_SIGNING_POLICY_SLUG`.
4. Push a version tag. The release run sends the installer to SignPath and waits up to an hour for the
   approver to approve the request in SignPath, then publishes the signed installer.
