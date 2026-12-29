# Open Multi-ATS Discovery Script, n8n Workflow & Honest 500-Company Sample

Free, reproducible artifacts behind **Career Site & ATS Jobs API — Workday, Greenhouse, Lever + 10** (`https://apify.com/atsintel/b2b-hiring-intent-engine` — disclosure: my Apify Actor).

## What's Inside

1. **`discover_ats_slugs_public.py`** — Standalone Python script showing how to discover public company career board slugs (Greenhouse, Lever US/EU, Ashby, Workable, SmartRecruiters) directly from CommonCrawl's CloudFront CDN (`data.commoncrawl.org`) using binary search on `cluster.idx` + `HTTP 206` byte-range reads of `cdx-*.gz` blocks. Zero proxies, zero headless browsers, bypasses `index.commoncrawl.org` rate limits.
   ```bash
   pip install httpx
   python discover_ats_slugs_public.py --blocks-per-ats 120 --out ats_slugs.json
   ```
   *(Pass `--blocks-per-ats 0` to scan all blocks instead of stride-sampling; EU Greenhouse hosts such as `boards.eu.greenhouse.io` and Workday/Rippling/YC/Personio/Recruitee/BreezyHR/Teamtailor/Pinpoint sites are not covered by the public example script, and the private production board registry isn't published.)*

2. **`n8n_workflow_b2b_hiring_intent.json`** — Importable n8n workflow (`Schedule -> HTTP Request -> High/Medium Domain Filter -> Set`) using `Authorization: Bearer {{ $env.APIFY_TOKEN }}` headers (no tokens in URLs).
   - Uses stateless **`firstSeenWithinHours: 24`**, **`minDomainConfidence: "high"`**, and **`excludeZombieBoards: true`** server-side before billing (no unused `stateName`, no paying for low-confidence/stale rows).
   - Exports **`core_tech_stack_csv`** alongside **`detected_tech_stack_csv`**, `latest_job_posted_at`, `indexed_at`, `new_first_seen_24h`, and `sample_titles[0]` / `sample_job_urls[0]`.
   - *Note on deduplication:* Under Apify's `Limited permissions`, `onlyNewSinceLastRun: true` **fails loudly** because the Actor cannot access a persistent named Key-Value Store across runs. Keep `onlyNewSinceLastRun: false` and rely on `firstSeenWithinHours` / `firstSeenAfterIso` / `postedAfterIso` (or deduplicate by `company_slug` downstream).

3. **`sample_500_companies_hiring.csv` & `sample_500_companies_hiring.parquet`** — Stratified 500-company sample across all **15 feeds** (incl. Workday, Rippling ATS, YC Hiring, Teamtailor, and Pinpoint).
   - **Target regenerated schema (aligned verbatim to the live `v2.2` Actor `company_signal` output):** `record_type`, `company_domain`, `domain_confidence`, `company_name`, `ats`, `company_slug`, `open_roles_count`, `matched_roles_count`, `other_boards_count`, `total_domain_open_roles`, `hiring_velocity_7d`, `hiring_velocity_30d`, `new_first_seen_24h`, `new_first_seen_7d`, `remote_roles_count`, `departments_hiring`, `core_tech_stack`, `detected_tech_stack`, `salary_usd_min`, `salary_usd_max`, `latest_job_posted_at`, `indexed_at`, `sample_titles`, `sample_job_urls`.
   - **CSV list encoding:** In the regenerated CSV, array columns (`departments_hiring`, `core_tech_stack`, `detected_tech_stack`, `sample_titles`, `sample_job_urls`) are **JSON-encoded arrays** (e.g. `["Title A, Remote", "Title B"]`) so commas inside job titles never break 1:1 `sample_titles` ↔ `sample_job_urls` alignment; Parquet preserves native list arrays.

## Live Production Baseline (`v2.2`, Measured `2026-12-28`)

- **44,156** scanned boards across **13 ATS sources (15 feeds: Workday, Greenhouse, Lever US/EU, Ashby, Rippling ATS, YC Hiring `yc_waas`, Teamtailor, Workable, Personio `.de`/`.com`, SmartRecruiters, Recruitee, BreezyHR, Pinpoint)** → **22,750** active hiring companies / **678,320** dedup jobs (`0` 4-key duplicates; `0` Personio cross-feed dupes; `32` core/ext overlap boards superseded cleanly)
- **Root domains (`v2.2.6` post-leak cleanup):** **`78.5%` merged** (`17,865 / 22,750` — `high`: **`11,059` [48.6%]**, `medium`: `6,721` [29.5%], `low`: `85` [0.4%], `none`: `4,885` [21.5%]) — Ashby **`99.5%`** (`98.5%` high), Lever **`98.1%`** (`91.0%` high), YC **`99.9%`** (`99.5%` high)
- **Out-of-sample Clay recall:**
  - **100-company SaaS/YC/EU/US benchmark (`v2.1 → v2.2`):** **`33.0% → 57.0%` exact (`+73%` relative lift)** at **`98.3%` true precision** (`YC 4%→56%`, `Series A-B 24%→40%`, `EU 56%→72%`, `US 48%→60%`).
  - **50-domain messy non-tech + EU + SMB live test (Build `2.2.6`):** **`27/47` (`57.4%`) true exact**, `27/27` (`100%`) `high`-confidence precision (`SaaS 83.3%`, `Fintech 80.0%`, `EU mid-market 75.0%`, `Logistics 71.4%`, `Agencies/Healthcare 57.1%`, `SMB 25.0%`, `Manufacturing 14.3%`); `7.67s`, `198.9 MB` RAM, `$0.00` billed on all misses.
- **Query-time `country_code`:** **`87.2%`** coverage across `678,320` dedup rows (ISO codes + `EU`/`DACH`/`Nordics`/`APAC`/`LATAM`/`EMEA` aliases)
- **Tech stack:** **`53.1%`** (`12,072 / 22,750`; **105 rules**, ranked by JD frequency + multi-JD `core_tech_stack`)
- **Normalized USD salaries:** **`11.4%`** (`77,460 / 678,320`; **`0`** rows outside `[$10k, $1.5M]`)
- **Remote jobs:** **`88,278` (`13.0%`)**

## Honest Limitations

- **Scheduled dual-layer snapshots, not real-time scraping:** `core` (`17,090` companies across 10 feeds) refreshes on a **`Mon / Thu 02:00 UTC` (`full`)** schedule; `ext` (**Workday**, **Teamtailor**, **Pinpoint**, expanded **Workable**) refreshes independently — check `indexed_at` on each row for exact layer freshness.
- **No Oracle Taleo, LinkedIn, or contact emails:** Only 13 public ATS sources (15 feeds) are indexed; no personal emails or phone numbers are included. Designed as **Clay Waterfall Step 1** (`$0.00` unbilled `not_found_in_index` / `invalid_domain` / `already_seen` / `filtered_out` rows can be routed to live crawlers/Claygent).
- **Zombie / evergreen ATS boards:** Some employers leave postings open from `2017–2023`; enable `excludeZombieBoards: true` (`>180d`) or `maxBoardAgeDays` (works in `companies_hiring`, `jobs`, and `domain_lookup`, incl. `yc_waas` relative-age strings while preserving undated Pinpoint boards).
- **Per-ATS gaps & caps:**
  - **Workday:** Caps at **100 newest postings** per site (records true `board_total_open`), samples up to 3 detail JDs per site for company tech/domain (`core_tech_stack` falls back to `>=1` JD when `<5` tech-tagged roles exist); live cloud JD hydration may hit AWS `429` on some clusters.
  - **SmartRecruiters & Rippling:** Cap at **500 newest postings** + true `board_total_open`; detail JD sampling for tech/dates; SmartRecruiters has `0.0%` structured USD salary.
  - **BreezyHR & YC Hiring (`yc_waas`):** `includeDescription` unsupported (`job-result` still bills metadata row); BreezyHR has title-only tech stack and `0.0%` USD salary.
  - **Pinpoint:** Omits `posted_at` — use `firstSeenWithinHours` / `firstSeenAfterIso`.
