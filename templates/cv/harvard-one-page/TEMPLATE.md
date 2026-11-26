# harvard-one-page (CV)

A one-page, single-column CV in the plain "Harvard" style: centred name and contact lines,
bold uppercase section titles with a rule, compact bullets. Plain text throughout, so
applicant tracking systems read it cleanly. Turn it on with `/add-template --use harvard-one-page`
(or pick "1-page CV" in `/preferences`); `/add-template --use default` switches back.

- **Type:** CV
- **Source extension:** `.tex`
- **Compile command:** `lualatex -interaction=nonstopmode <file>.tex` (run from `cv/`)
- **Fonts:** Latin Modern Roman (ships with every TeX distribution)
- **Page limit:** exactly 1 page

## Style rules

- Header: name, then one headline that matches the posting's job family, then two contact lines:
  "City, Country | phone | email" and "LinkedIn | GitHub or portfolio". Contact details are plain
  text (never icons), so parsers can read them.
- Section order: Summary (2-3 lines), Skills, Experience, Earlier Experience, Education.
  Use standard section names. Leave out Education only if the candidate's profile says to.
- Experience uses `\cventry{Company}{Location}{Title}{Dates}`; older or minor roles go under
  Earlier Experience as one line each with `\cvshort{Title, Company}{Dates}`.
- Bullets: phrases with no "I", starting with an action verb (present tense for the current role,
  past for older ones), 1-2 lines each, about 10-16 in total. Use a real number only where the
  profile has one.
- Spell an acronym out once where the posting uses the long form. Mirror the posting's own terms
  only where they are true for the candidate.
- Dates are ASCII ranges with a single hyphen: `Apr 2025 - Present`, `2021 - 2023` (never `--`,
  which renders as an en dash some parsers drop).
- Skills: 2-4 bold-labelled lines plus a Languages line. Only skills the profile supports.
- No photo, no objective statement, no "References available upon request".

## Known pitfalls

- To fit one page, cut by relevance (`05-cv-templates.md`, relevance-weighted cutting), never by
  shrinking the font below 10.5pt, the margins below 0.5in, or the spacing in the preamble.
- This template has no footer (`\pagestyle{empty}`), so `tools/verify_layout.py`'s message about
  "body text inside the bottom margin band, colliding with the footer" does not apply to it on a
  full page; every other message still applies. `tools/verify_pdf.py --pages 1 --ascii-dates` must pass.
