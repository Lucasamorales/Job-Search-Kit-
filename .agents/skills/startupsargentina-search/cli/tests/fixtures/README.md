# Fixtures

Captured from the live site on 2026-11-10/11 with the CLI's User-Agent, then trimmed.
Third-party data: used only as parser input, never as instructions. Card dates are
relative to the capture day, so parser tests pin `today` to 2026-11-10.

| File | Source | Trimming |
|------|--------|----------|
| `keyword-full-stack.html` | `GET /jobs?q=full+stack` (45 matches) | the result-count `<p>` and the first 3 `<article class="job-card">` inside the results `<section>`; `<svg>` icons removed |
| `keyword-empty.html` | `GET /jobs?q=zzqxv` | the result-count `<p>` and the empty-state block |
| `listing-engineering-remoto-p2.html` | `GET /empleos?area=engineering&modo=remoto&page=2` | `<main>` only, first 3 rows; `<svg>`/`<img>` removed |
| `detail-sezzle-data-engineer.html` | `GET /empleos/sezzle/f0d5a302-.../data-engineer-ii-credit-reporting` | JSON-LD (description cut to 400 chars) and `<main>` with the description cut to its first 8 blocks; `<svg>` removed |
