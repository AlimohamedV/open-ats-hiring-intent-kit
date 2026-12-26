# Open Multi-ATS Discovery Script, n8n Workflow & Honest 500-Company Sample

Free, reproducible artifacts behind **B2B Hiring Intent & Multi-ATS Jobs Feed** (`https://apify.com/atsintel/b2b-hiring-intent-engine` — disclosure: my Apify Actor).

## What's Inside

1. **`discover_ats_slugs_public.py`** — Standalone Python script showing how to discover public company career board slugs (Greenhouse, Lever US/EU, Ashby, Workable, SmartRecruiters) directly from CommonCrawl's CloudFront CDN (`data.commoncrawl.org`) using binary search on `cluster.idx` + `HTTP 206` byte-range reads of `cdx-*.gz` blocks. Zero proxies, zero headless browsers, bypasses `index.commoncrawl.org` rate limits.
   ```bash
   pip install httpx
   python discover_ats_slugs_public.py --blocks-per-ats 120 --out ats_slugs.json
   ```
   *(My private production board registry isn't published, only the discovery method.)*

2. **`n8n_workflow_b2b_hiring_intent.json`** — Importable n8n workflow (`Schedule -> HTTP Request -> Domain Filter -> Set`) using `Authorization: Bearer {{ $env.APIFY_TOKEN }}` headers (no tokens in URLs).
   *Note on deduplication:* Set `onlyNewSinceLastRun: false` (default) when running with Apify's `Limited permissions` and deduplicate by `company_slug` in Google Sheets / Postgres / n8n static data, or enable `Full permissions` if you want the Actor to manage a named Key-Value Store for you.

3. **`sample_500_companies_hiring.csv` & `sample_500_companies_hiring.parquet`** — An **un-cherry-picked stratified random sample** (`seed=42`, proportional to ATS counts) of 500 active hiring companies from the `2026-12-26 03:08 UTC` full snapshot (`8,315` active companies / `243,252` jobs across all `28,346` scanned boards).
   - Sample resolved domain rate: **`79.6%`** (full snapshot: `78.9%`)
   - Sample tech-stack detection rate: **`58.4%`** (full snapshot: `56.8%`)
   - Unresolved blank domains and `medium`/`low` confidence rows are intentionally left in the sample so you can inspect real data quality before building on top of it.

## Honest Limitations

- Snapshots are refreshed periodically (not live-scraped on each request).
- **SmartRecruiters** caps public list calls at 100 newest postings per board.
- **BreezyHR** JSON omits full JD bodies (tech stack extracted from titles only, `8.1%`).
- **Workable & Personio** rate-limit aggressive polling, reducing active board coverage relative to Greenhouse/Ashby.
- **Heuristic domains:** Inspect `domain_confidence` before automating outbound sequences; known third-party leaks like `e-verify.gov`, `uscis.gov`, `node.js`, `monday.com`, and `notion.site` are blocked (`0` occurrences in this snapshot). A few residual multi-link hosts (`notion.com`, `box.com`, `postimg.cc`) remain rare edge cases.
