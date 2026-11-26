# Remotive API reference

The endpoints, parameters and response shapes this skill depends on - the file to
update if Remotive changes its API. Verified against the live service on 2026-11-10.

## Access and terms

| Item | Finding |
|------|---------|
| Authentication | None. Public, unauthenticated JSON. |
| `robots.txt` | `User-agent: *` → `Disallow: /api/*` (also `/*search=`, `/*category=`, `/jobs/*`, ...). Job pages under `/remote-jobs/<category>/<slug>-<id>` are **not** disallowed. The skill carries a personal-use-only warning because of the `/api/*` rule. |
| API terms | In every response as `0-legal-notice` (summary in `SKILL.md`): link back to the Remotive job URL and name Remotive as the source; no resubmission to third-party job sites; no sign-up/email collection; jobs delayed 24h; "no need to request Remotive job data too frequently", advised max ~4 requests/day, excessive requests blocked. Full terms: `https://remotive.com/api-documentation`. A paid private API exists. |
| `00-warning` | Legacy note: the API moved from remotive.io to remotive.com. |

## `GET https://remotive.com/api/remote-jobs`

The only endpoint the skill calls for search. Response:

```jsonc
{
  "00-warning": "…",
  "0-legal-notice": "…",            // API terms (see above)
  "job-count": 13,
  "total-job-count": 13,
  "jobs": [ { /* job */ } ]
}
```

### Documented parameters - ignored in practice

| Param | Documented meaning | Observed 2026-11-10 |
|-------|--------------------|---------------------|
| `search` | full-text filter | **ignored** |
| `category` | category slug (e.g. `software-dev`) | **ignored** |
| `limit` | max results | **ignored** |
| `company_name` | company filter | not tested; the CLI does not send it |

`?search=python&limit=3`, `?category=software-dev&limit=5` and
`?search=zzqqxxnonexistent` returned **byte-identical** 234,440-byte bodies with the
same 13 jobs. The CLI therefore requests the bare URL (one cache entry) and
implements `--query`, `--category`, `--region`, `--jobage`, `--page` and `--limit`
client-side. If Remotive starts honouring the parameters again, the client-side
filters remain correct (they would only narrow an already-narrowed feed).

### Job object (fields the skill reads)

| API field | Result field | Notes |
|-----------|--------------|-------|
| `id` (number) | `id` (string) | Stable posting id; `detail` takes it. |
| `title` | `title` | |
| `company_name` | `company` | |
| `candidate_required_location` | `location` | Free text: `Worldwide`, `USA`, `Europe, USA, Canada, Australia, Singapore, Mexico, Saudi Arabia`, `USA, Canada, USA timezones`. |
| `publication_date` | `date` | `2026-10-29T18:22:41` - no zone (treated as UTC); emitted as `YYYY-MM-DD`. |
| `url` | `url` | `https://remotive.com/remote-jobs/<category-slug>/<title-slug>-<id>`. Only remotive.com URLs are kept. |
| `category` | `category` | Display name, e.g. `Software Development`. |
| `job_type` | `job_type` | `full_time`, `contract`, … |
| `salary` | `salary` | Free text, often empty. |
| `tags` | `tags` | String array. |
| `description` | (`detail` only) | HTML with inline styles; rendered via `visibleHtml` → text. |
| `company_logo`, `company_logo_url` | - | Never emitted. |

## Detail

There is no per-job API endpoint. `detail <id>`:

1. Reads the job from the cached feed (or fetches the feed once, then caches it).
2. If the id is not in the feed, fetches the job page. When only an id is known, the
   CLI requests `https://remotive.com/remote-jobs/software-development/job-<id>`:
   Remotive serves `/remote-jobs/<any-category>/<any-slug>-<id>` as that posting
   (verified with a wrong category and slug: 200, canonical link to the real URL).
   The page embeds a schema.org `JobPosting` in
   `<script type="application/ld+json">` with `title` (`[Hiring] <title> @<company>`),
   `hiringOrganization.name`, `datePosted`, `validThrough`, `occupationalCategory`,
   `employmentType`, `applicantLocationRequirements` (array of `{ "@type": "Country", "name": "AR" }`)
   and `description` (HTML with paragraphs).

## Parsing notes

- JSON, so no HTML card splitting for search; each feed record is mapped in its own
  `try` so one malformed record cannot drop the rest.
- Text fields pass through `fixMojibake` (repairs UTF-8 decoded as Latin-1, only when
  the repair is valid UTF-8) and entity decoding; descriptions through `visibleHtml`
  (comments, `<script>/<style>/<template>`, `hidden`/`display:none` elements dropped)
  before tag stripping; every result through `stripInvisible` before output.
- Fetch: `User-Agent: Mozilla/5.0 (compatible; remotive-cli/1.0)`, 20s timeout,
  exponential backoff with jitter on 429/5xx (max 6 retries), `""` on 404.
- Cache: one JSON file per URL under `REMOTIVE_CACHE_DIR` (default
  `<tmpdir>/remotive-cli-cache`), TTL `REMOTIVE_CACHE_TTL_MINUTES` (default 360), with
  a lock file so parallel cold-cache calls make one request.
