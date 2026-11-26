# Remote OK API reference

The endpoints, parameters and response shapes this skill depends on - the file to
update if Remote OK changes its API. Verified against the live service on 2026-11-10.

## Access and terms

| Item | Finding |
|------|---------|
| Authentication | None. Public, unauthenticated JSON. |
| `robots.txt` | `User-agent: *` → `Allow: /` with `Content-Signal: search=yes,ai-train=no,use=reference`; `Disallow: /` only for named crawlers (Amazonbot, Applebot-Extended, Bytespider, CCBot, ClaudeBot, Diffbot, Google-Extended, GPTBot, omgili, ...). The CLI uses its own honest UA, `Mozilla/5.0 (compatible; remoteok-cli/1.0)`. |
| API terms | First array element: `{ "last_updated": <epoch>, "legal": "API Terms of Service: …" }` - link back (followed, not `nofollow`) to the job URL on Remote OK and mention Remote OK as the source, or API access is suspended; do not use the Remote OK logo (registered trademark) without written permission; using the name is fine. |

## `GET https://remoteok.com/api`

The latest-jobs feed: a JSON array of the legal element followed by ~100 newest jobs
(99 on 2026-11-10; the `?tag=python` response alone was ~557 KB). No paging parameter.

## `GET https://remoteok.com/api?tag=<tag>`

The same array shape filtered server-side to one tag, newest first, up to ~100 jobs
going back several months (`python`: 100 jobs, the oldest months old).

| Request | Observed |
|---------|----------|
| `?tag=python` | 100 jobs |
| `?tag=full-stack` | 50 jobs (tags are slugged with hyphens; the job's tag text is `full stack`) |
| `?tag=python,react` | legal element only - **no multi-tag** |
| `?tag=zzqqxx` | legal element only (unknown tag → empty, not an error) |

The CLI turns `--query` into a tag slug (`tagSlug`: quotes dropped, accents folded,
lower-cased, non-alphanumerics → `-`), reads that tag feed, and falls back to the
latest feed when the tag is empty. `--tag` reads one tag feed with no fallback.
There is no full-text parameter, so the keyword match is always client-side.

### Job object (fields the skill reads)

| API field | Result field | Notes |
|-----------|--------------|-------|
| `id` (string) | `id` | Numeric string; `detail` takes it. |
| `slug` | - | `remote-<title>-<company>-<id>`. |
| `position` | `title` | |
| `company` | `company` | |
| `location` | `location` | Free text, often `""` (→ `null`); trailing `", "` trimmed. |
| `date` | `date` | `2026-11-09T16:00:13+00:00` → `YYYY-MM-DD`. |
| `epoch` | (for `--jobage`) | Seconds. |
| `url` | `url` | `https://remoteOK.com/remote-jobs/<slug>` (mixed-case host) → normalised to `https://remoteok.com/...`. Only Remote OK URLs are kept. |
| `apply_url` | - | Observed pointing at the same Remote OK page; not emitted. |
| `tags` | `tags` | String array. |
| `salary_min`, `salary_max` | `salary` | USD/year numbers, `0` when absent → `$100,000–$140,000/year`. |
| `description` | (`detail` only) | HTML with `<p>`/`<br>`; may contain Latin-1 mojibake (`Ãº` for `ú`). |
| `logo`, `company_logo` | - | Never emitted (logo terms). |

## Detail

There is no per-job API endpoint. `detail <id>` looks in every fresh cached feed,
then the latest feed, then fetches `https://remoteok.com/remote-jobs/<id>` (redirects
to the canonical `/remote-jobs/<slug>-<id>`; verified) and reads its schema.org
`JobPosting` JSON-LD: `title`, `hiringOrganization.name`, `datePosted`,
`employmentType`, `baseSalary.value.{minValue,maxValue}`,
`applicantLocationRequirements[].name` (e.g. `Anywhere`) and `description` - a
**flattened** text copy without paragraph breaks (the page's visible description
container is flattened the same way), which is why the feed is preferred.

## Parsing notes

- JSON, so no HTML card splitting for search; the legal element (has `legal`, no
  `id`/`position`) is filtered out, and each record is mapped in its own `try`.
- Text fields pass through `fixMojibake` and entity decoding; descriptions through
  `visibleHtml` before tag stripping; every result through `stripInvisible`.
- Fetch: 20s timeout, exponential backoff with jitter on 429/5xx (max 6 retries),
  `""` on 404.
- Cache: one JSON file per feed URL under `REMOTEOK_CACHE_DIR` (default
  `<tmpdir>/remoteok-cli-cache`), TTL `REMOTEOK_CACHE_TTL_MINUTES` (default 60).
