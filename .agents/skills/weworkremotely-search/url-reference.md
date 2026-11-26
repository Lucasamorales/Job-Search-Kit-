# We Work Remotely URL Reference

Endpoints and parsing anchors used by `weworkremotely-search`, from reconnaissance
on 2026-11-10.

## Access

- No authentication. `robots.txt` (`User-agent: *`): `Allow: /`; disallows only
  `/admin/`, `/account/`, `/job-seekers/account/`, `/job-seekers/profile/`,
  `/manage-company/` and tokenised edit/cancel links. Feeds and `/remote-jobs/<slug>`
  pages are allowed.
- Terms: <https://weworkremotely.com/terms-and-conditions> — no automated-access
  clause found; general IP clause on site material. Personal use, low volume.
- User-Agent sent: `Mozilla/5.0 (compatible; weworkremotely-cli/1.0)` — accepted (200).
- The site has no search API and no query parameter on the feeds.

## RSS feeds (search)

All feeds are RSS 2.0, `Content-Type: application/rss+xml`, `<ttl>60</ttl>`.

| `--category` | Feed | Items seen |
|--------------|------|-----------|
| `all` | `https://weworkremotely.com/remote-jobs.rss` | 100 (latest, all categories) |
| `programming` | `/categories/remote-programming-jobs.rss` | 25 (older subset; not linked from the homepage) |
| `full-stack` | `/categories/remote-full-stack-programming-jobs.rss` | 103 |
| `back-end` | `/categories/remote-back-end-programming-jobs.rss` | 13 |
| `front-end` | `/categories/remote-front-end-programming-jobs.rss` | 10 |
| `devops` | `/categories/remote-devops-sysadmin-jobs.rss` | 33 |
| `design` | `/categories/remote-design-jobs.rss` | – |
| `product` | `/categories/remote-product-jobs.rss` | – |
| `customer-support` | `/categories/remote-customer-support-jobs.rss` | – |
| `sales-marketing` | `/categories/remote-sales-and-marketing-jobs.rss` | – |
| `management-finance` | `/categories/remote-management-and-finance-jobs.rss` | – |
| `other` | `/categories/all-other-remote-jobs.rss` | – |

`dev` (the default) = programming, full-stack, back-end, front-end, devops, fetched
sequentially. The feed list is linked from the homepage (`href="...rss"`).

### Item structure

```xml
<item>
  <title>Company: Role</title>                 <!-- XML-escaped (&amp;) -->
  <region>Anywhere in the World</region>
  <country></country>                          <!-- absent from the programming feed -->
  <state></state>                              <!-- absent from the programming feed -->
  <skills>Python, SQL, …</skills>              <!-- often empty -->
  <category>Full-Stack Programming</category>
  <type>Full-Time</type>                       <!-- absent from the programming feed -->
  <description>&lt;p&gt;…&lt;/p&gt;</description>  <!-- XML-escaped HTML, no CDATA -->
  <pubDate>Tue, 10 Nov 2026 17:00:38 +0000</pubDate>
  <expires_at>Thu, 10 Dec 2026 17:00:25 +0000</expires_at>  <!-- absent from the programming feed -->
  <guid>https://weworkremotely.com/remote-jobs/{slug}</guid>
  <link>https://weworkremotely.com/remote-jobs/{slug}</link>
  <media:content url="…logo.gif" type="image/png"/>  <!-- sometimes -->
</item>
```

Parsing: split on `<item>…</item>` and parse each independently. Field text is
XML-unescaped once (CDATA taken verbatim, though none was seen); the description
then holds HTML (with its own entities, e.g. `&nbsp;`, `&amp;`), which goes through
`visibleHtml` → tag strip → entity decode. **Order matters:** running `visibleHtml`
before the XML unescape would see no tags and let hidden markup through.

Description bodies start with a `Headquarters:` / `URL:` block and usually end with
`To apply: <a href="https://weworkremotely.com/remote-jobs/{slug}">`.

Observed `<region>` values (all feeds, 2026-11-10): Anywhere in the World (198),
USA Only (70), North America Only (6), Latin America Only (3), Europe Only (2),
EMEA Only (1), plus city/state names (California, Heredia).

`id` = `{slug}` from `<link>` (fallback `<guid>`).

## Job page (detail)

```
https://weworkremotely.com/remote-jobs/{slug}
```

A removed posting answers `301 → https://weworkremotely.com/` (not 404); the CLI
treats a landing outside `/remote-jobs/` as `NOT_FOUND`.

| Field | Anchor |
|-------|--------|
| Title | `<h1 class="lis-container__header__hero__company-info__title">` |
| Description | `<div class="lis-container__job__content__description">` (depth-aware `extractDivContent`) |
| Company | JSON-LD `"hiringOrganization": { … "name": "…" }`; fallback `<div class="lis-container__job__sidebar__companyDetails__info__title"><h3>` |
| Region | `<span class="box box--multi box--region">` inside `lis-container__job__sidebar__job-about__list` |
| Posted / expires | JSON-LD `"datePosted"`, `"validThrough"` (`2026-11-10 22:32:18 UTC`) |
| Employment type / category | JSON-LD `"employmentType"`, `"occupationalCategory"` |
| Apply | `apply-btn--locked` → job-seeker account required; not extracted |

The `<script type="application/ld+json">` block is **not valid JSON** (its
`description` string contains raw newlines), so single values are read by regex
and never `JSON.parse`d. It also lists `applicantLocationRequirements` as ISO
country codes (a full list for "Anywhere in the World") — not used.
