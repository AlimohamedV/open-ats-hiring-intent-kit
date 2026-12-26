# Open Multi-ATS Discovery Script, n8n Workflow & Honest 500-Company Sample

Free, reproducible artifacts behind **Career Site & ATS Jobs API — Greenhouse, Lever, Ashby + 5** (`https://apify.com/atsintel/b2b-hiring-intent-engine` — disclosure: my Apify Actor).

## What's Inside

1. **`discover_ats_slugs_public.py`** — Standalone Python script showing how to discover public company career board slugs (Greenhouse, Lever US/EU, Ashby, Workable, SmartRecruiters) directly from CommonCrawl's CloudFront CDN (`data.commoncrawl.org`) using binary search on `cluster.idx` + `HTTP 206` byte-range reads of `cdx-*.gz` blocks. Zero proxies, zero headless browsers, bypasses `index.commoncrawl.org` rate limits.
   ```bash
   pip install httpx
   python discover_ats_slugs_public.py --blocks-per-ats 120 --out ats_slugs.json
   ```
   *(Pass `--blocks-per-ats 0` to scan all blocks instead of stride-sampling; EU Greenhouse hosts such as `boards.eu.greenhouse.io` are not covered by the public example script, and my private production board registry isn't published.)*

2. **`n8n_workflow_b2b_hiring_intent.json`** — Importable n8n workflow (`Schedule -> HTTP Request -> Domain Filter -> Set`) using `Authorization: Bearer {{ $env.APIFY_TOKEN }}` headers (no tokens in URLs).
   *Note on deduplication:* Under Apify's `Limited permissions`, `onlyNewSinceLastRun: true` **fails loudly** because the Actor cannot access a persistent named Key-Value Store across runs. Keep `onlyNewSinceLastRun: false` and deduplicate by `company_slug` in Google Sheets / Postgres / n8n static data, pass stateless **`firstSeenWithinHours`** / **`firstSeenAfterIso`** *(post-`v1.1` re-poll)* or **`postedAfterIso`**, or enable `Full permissions`.

3. **`sample_500_companies_hiring.csv` & `sample_500_companies_hiring.parquet`** — An **un-cherry-picked stratified random sample** (`seed=42`, proportional to ATS counts) of 500 active hiring companies taken from the **earlier `2026-12-26 03:08 UTC` pre-`1.0.9` snapshot** (`8,315` active companies / `243,252` jobs across `28,346` scanned boards).
   - Sample resolved domain rate: **`79.6%`** (that earlier snapshot: `78.9%`)
   - Sample tech-stack detection rate: **`58.4%`** (that earlier snapshot: `56.8%`)
   - Unresolved blank domains and `medium`/`low` confidence rows are intentionally left in the sample so you can inspect real data quality before building on top of it.

## Latest Live Production Baseline (`v1.1`, Measured)

The production Actor snapshot has since been upgraded and re-polled on **`v1.1`** (the bundled `sample_500` files above have not yet been regenerated from `v1.1`):

- **28,346** scanned boards across **8 ATS brands (10 feeds)** → **11,729** active hiring companies / **362,702** live jobs (`0` duplicates on `(ats, company_slug, job_id, location)`)
- **Heuristic root domains:** **`76.9%`** (`9,015 / 11,729` — `high`: `3,939`, `medium`: `4,881`, `low`: `195`)
- **Tech stack:** **`57.4%`** (`6,731 / 11,729`; **93 rules**, `92` active tags — **`Clay = 0`**, see note below)
- **Normalized USD salaries:** **`16.5%`** (`59,849 / 362,702`; **`0`** rows outside `[10k, 1.5M]`)
- **Remote jobs:** **`59,500` (`16.4%`)** | **Posting within 7d:** **`3,850`** companies (incl. `349` Recruitee)
- **Verified `v1.1` upgrades:** **`first_seen_at` / `last_seen_at` live** (`0` `NaT`, `993` `<=24h`, verified across 2 consecutive runs), Personio errors cut `95–96%` (`+732` active EU companies recovered), **`0 / 27,026`** Recruitee `NaN` dates, **`0`** out-of-bounds salaries, **`0`** `dbt` therapy false positives, **`0`** dupes, and **`26 / 26`** VIP benchmark boards active.

## Honest Limitations

- **Scheduled snapshots, not live scraping:** Runs on a **`Mon / Thu 02:00 UTC` (`full`)** schedule (twice weekly inside Apify's free credit tier). Brand-new roles may lag between refreshes, and closed roles remain until the next poll completes.
- **No Workday, Oracle, LinkedIn, or contact emails:** Only 8 public ATS brands (10 feeds) are indexed; no personal emails or phone numbers are included.
- **Heuristic domains (`domain_confidence`):** Always inspect `domain_confidence` before automating outbound sequences (`low` is noisy; **100%** of BreezyHR resolved domains are `medium`-confidence via Clearbit autocomplete, `0` `high`). *(The bundled earlier `sample_500` file still reflects pre-`1.0.9` edge cases such as bare 2-part suffixes, numeric TLDs, residual CDN/mail hosts, Recruitee blank `age_days`, `1:1` FX outliers, and `dbt` therapy matches — all verified fixed in `Build 1.0.9` production.)*
- **`Clay = 0` in `Build 1.0.9`:** The tech-stack rule enforces a strict `clay.com` match; fixing `www.` URL stripping alone does **not** resolve `Clay = 0`, so `92` of `93` rules emit tags in `Build 1.0.9`.
- **Per-ATS gaps & caps:**
  - **SmartRecruiters:** Paginates up to the **500 newest postings** + true `totalFound` (`145` boards `> 100`, max `25,213` open roles in `v1.1`); velocity/departments/remote reflect up to the 500 newest fetched; tech stack sampled from up to 3 detail postings; **`0.0%`** structured USD salary.
  - **BreezyHR:** Public JSON omits full JD bodies (tech stack extracted from titles only, `8.1%`; **`0.0%`** salary; `medium`-confidence domains only; on-demand `includeDescription` unsupported).
  - **Workable:** Rolling HTTP `429` rate limits on shared cloud IPs keep discovered board coverage lower (`294` active in `v1.1`, carried forward cleanly across runs).
