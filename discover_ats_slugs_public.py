"""
Open-source ATS career-board discovery using CommonCrawl's CloudFront CDN (data.commoncrawl.org).
Uses binary search over cluster.idx + HTTP 206 byte-range reads of cdx-*.gz blocks,
avoiding rate limits on index.commoncrawl.org. Zero proxies, zero headless browsers.

Usage:
    pip install httpx
    python discover_ats_slugs_public.py --blocks-per-ats 120 --out ats_slugs.json
"""
from __future__ import annotations

import argparse
import bisect
import gzip
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

CDN = "https://data.commoncrawl.org"

# (name, SURT prefix, URL regex extracting the company slug)
TARGETS = [
    ("greenhouse_boards", "io,greenhouse,boards)/", re.compile(r"greenhouse\.io/(?:embed/job_board\?for=)?([a-zA-Z0-9_-]{2,60})")),
    ("greenhouse_jobboards", "io,greenhouse,job-boards)/", re.compile(r"greenhouse\.io/(?:embed/job_board\?for=)?([a-zA-Z0-9_-]{2,60})")),
    ("lever", "co,lever,jobs)/", re.compile(r"jobs\.lever\.co/([a-zA-Z0-9_-]{2,60})")),
    ("lever_eu", "co,lever,eu,jobs)/", re.compile(r"jobs\.eu\.lever\.co/([a-zA-Z0-9_-]{2,60})")),
    ("ashby", "com,ashbyhq,jobs)/", re.compile(r"jobs\.ashbyhq\.com/([a-zA-Z0-9_.-]{2,60})")),
    ("workable", "com,workable,apply)/", re.compile(r"apply\.workable\.com/([a-zA-Z0-9_-]{2,60})")),
    ("smartrecruiters", "com,smartrecruiters,careers)/", re.compile(r"careers\.smartrecruiters\.com/([a-zA-Z0-9_-]{2,60})")),
]

IGNORE_SLUGS = {
    "embed", "api", "static", "assets", "js", "css", "v1", "v2", "v3",
    "j", "favicon.ico", "robots.txt", "sitemap.xml", "login", "signin",
    "privacy", "terms", "cdn-cgi", "wp-content", "undefined", "null",
}


def get_latest_collection(client: httpx.Client) -> str:
    r = client.get(f"{CDN}/crawl-data/index.html")
    r.raise_for_status()
    colls = sorted(set(re.findall(r"CC-MAIN-\d{4}-\d{2}", r.text)), reverse=True)
    if not colls:
        raise RuntimeError("Could not find any CommonCrawl collections.")
    return colls[0]


def find_cluster_blocks(cluster_lines: list[str], surt_prefix: str) -> list[tuple[str, int, int]]:
    """Binary-search cluster.idx lines for all cdx-*.gz byte ranges overlapping surt_prefix."""
    lo = bisect.bisect_left(cluster_lines, surt_prefix)
    start_idx = max(0, lo - 1)
    end_prefix = surt_prefix[:-1] + chr(ord(surt_prefix[-1]) + 1)
    hi = bisect.bisect_right(cluster_lines, end_prefix)
    blocks: list[tuple[str, int, int]] = []
    for line in cluster_lines[start_idx : hi + 1]:
        parts = line.split("\t")
        if len(parts) >= 4:
            blocks.append((parts[1], int(parts[2]), int(parts[3])))
            continue
        cols = line.split()
        for idx, tok in enumerate(cols):
            if tok.startswith("cdx-") and tok.endswith(".gz") and idx + 2 < len(cols):
                blocks.append((tok, int(cols[idx + 1]), int(cols[idx + 2])))
                break
    return blocks


def fetch_block_slugs(
    client: httpx.Client,
    coll: str,
    block: tuple[str, int, int],
    surt_prefix: str,
    rx: re.Pattern[str],
) -> set[str]:
    cdx_file, offset, length = block
    url = f"{CDN}/cc-index/collections/{coll}/indexes/{cdx_file}"
    headers = {"Range": f"bytes={offset}-{offset + length - 1}"}
    for attempt in range(3):
        try:
            r = client.get(url, headers=headers, timeout=25.0)
            if r.status_code in (200, 206):
                raw = gzip.decompress(r.content).decode("utf-8", "replace")
                slugs: set[str] = set()
                for ln in raw.splitlines():
                    if not ln.startswith(surt_prefix):
                        continue
                    jstart = ln.find("{")
                    if jstart == -1:
                        continue
                    try:
                        u = json.loads(ln[jstart:]).get("url", "")
                    except Exception:
                        continue
                    m = rx.search(u)
                    if m:
                        s = m.group(1).strip().lower().rstrip(".")
                        if len(s) >= 2 and s not in IGNORE_SLUGS and not s.endswith((".js", ".css", ".png", ".svg", ".ico")):
                            slugs.add(s)
                return slugs
        except Exception:
            time.sleep(0.5 * (attempt + 1))
    return set()


def main() -> None:
    ap = argparse.ArgumentParser(description="Discover public ATS company board slugs from CommonCrawl CDX.")
    ap.add_argument("--collection", default="", help="CommonCrawl ID (e.g. CC-MAIN-2026-51). Defaults to latest.")
    ap.add_argument("--blocks-per-ats", type=int, default=120, help="Max cdx blocks per SURT prefix (0 = scan all).")
    ap.add_argument("--workers", type=int, default=12, help="Parallel byte-range fetch workers.")
    ap.add_argument("--out", default="ats_slugs.json", help="Output JSON path.")
    args = ap.parse_args()

    t0 = time.time()
    with httpx.Client(
        timeout=30.0,
        follow_redirects=True,
        limits=httpx.Limits(max_connections=args.workers + 8, max_keepalive_connections=args.workers),
        headers={"User-Agent": "Mozilla/5.0 (compatible; OpenATSIndexDiscovery/1.0)"},
    ) as client:
        coll = args.collection or get_latest_collection(client)
        print(f"Collection: {coll}")

        t1 = time.time()
        r = client.get(f"{CDN}/cc-index/collections/{coll}/indexes/cluster.idx", timeout=60.0)
        r.raise_for_status()
        cluster_lines = r.text.splitlines()
        print(f"Loaded cluster.idx ({len(r.content)/1e6:.1f} MB, {len(cluster_lines):,} blocks) in {time.time()-t1:.2f}s")

        merged: dict[str, set[str]] = {
            "greenhouse": set(),
            "lever": set(),
            "lever_eu": set(),
            "ashby": set(),
            "workable": set(),
            "smartrecruiters": set(),
        }

        for name, surt_prefix, rx in TARGETS:
            t_p = time.time()
            blocks = find_cluster_blocks(cluster_lines, surt_prefix)
            if args.blocks_per_ats > 0 and len(blocks) > args.blocks_per_ats:
                step = max(1, len(blocks) // args.blocks_per_ats)
                sample_blocks = blocks[::step][: args.blocks_per_ats]
            else:
                sample_blocks = blocks

            found: set[str] = set()
            with ThreadPoolExecutor(max_workers=args.workers) as ex:
                for res in ex.map(lambda b: fetch_block_slugs(client, coll, b, surt_prefix, rx), sample_blocks):
                    found |= res

            dest = "greenhouse" if name.startswith("greenhouse") else name
            merged[dest] |= found
            mode_note = "all blocks" if len(sample_blocks) == len(blocks) else f"{len(sample_blocks)}/{len(blocks)} blocks"
            print(f"  {name:22s}: {len(found):6,d} slugs ({mode_note}) in {time.time()-t_p:5.2f}s")

    payload = {
        "collection": coll,
        "elapsed_sec": round(time.time() - t0, 2),
        "counts": {k: len(v) for k, v in merged.items()},
        "total_unique_slugs": sum(len(v) for v in merged.values()),
        "slugs": {k: sorted(v) for k, v in merged.items()},
    }
    out_path = Path(args.out)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Saved {payload['total_unique_slugs']:,} unique slugs to {out_path} in {payload['elapsed_sec']}s")


if __name__ == "__main__":
    main()
