"""
Single-terminal scraper — run this and watch everything happen.
Usage: python run_scraper.py --file /path/to/urls.xlsx
       python run_scraper.py --file /path/to/urls.txt
"""

import sys, os, time, threading
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

# ── Config ────────────────────────────────────────────────────
WORKERS             = 20
RESCRAPE_AFTER_DAYS = 7   # re-scrape URLs older than this many days
INPUT_FILE          = sys.argv[sys.argv.index('--file') + 1] if '--file' in sys.argv else \
                      '/Users/rushikagupta/Downloads/citations_2026-06-01 (2).xlsx'

# ── MongoDB ───────────────────────────────────────────────────
client       = MongoClient(os.getenv('MONGO_URI', 'mongodb://localhost:27017/'))
db           = client[os.getenv('DB_NAME', 'login_app')]
results_col  = db['scraped_data']

# ── Load URLs ─────────────────────────────────────────────────
def load_urls(path):
    if path.endswith('.xlsx') or path.endswith('.xls'):
        import pandas as pd
        df = pd.read_excel(path)
        # find URL column
        url_col = next((c for c in df.columns if 'url' in c.lower()), df.columns[0])
        return df[url_col].dropna().drop_duplicates().tolist()
    else:
        with open(path) as f:
            return [l.strip() for l in f if l.strip()]

# ── Duplicate detection with time-based expiry ───────────────
def get_done_urls():
    """Return URLs scraped within RESCRAPE_AFTER_DAYS — skip these."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=RESCRAPE_AFTER_DAYS)
    return set(
        d['url'] for d in results_col.find(
            {"scraped_at": {"$gte": cutoff}, "url": {"$ne": None}},
            {"url": 1}
        ) if d.get('url')
    )

def get_stale_count(all_urls):
    """Count URLs that exist but are older than RESCRAPE_AFTER_DAYS (will be re-scraped)."""
    cutoff  = datetime.now(timezone.utc) - timedelta(days=RESCRAPE_AFTER_DAYS)
    stale   = set(
        d['url'] for d in results_col.find(
            {"scraped_at": {"$lt": cutoff}, "url": {"$ne": None}},
            {"url": 1}
        ) if d.get('url')
    )
    return len([u for u in all_urls if u in stale])

# ── Scrape one URL ────────────────────────────────────────────
def scrape_one(url):
    from scraper import scrape_website
    from schema import create_scraped_document
    try:
        result = scrape_website(url)
        result['url'] = url  # always attach the URL
        if result.get('success'):
            doc = create_scraped_document(result)
            results_col.insert_one(doc)
        return url, result.get('success', False), result.get('method', '?'), result.get('message', '')
    except Exception as e:
        return url, False, 'error', str(e)

# ── Main ──────────────────────────────────────────────────────
def main():
    print("\n" + "="*60)
    print("  NexScrape — Bulk Scraper")
    print("="*60)

    all_urls  = load_urls(INPUT_FILE)
    done_urls = get_done_urls()
    urls      = [u for u in all_urls if u not in done_urls]
    stale     = get_stale_count(all_urls)

    total     = len(urls)
    skipped   = len(all_urls) - total

    if skipped:
        print(f"  Skipping       : {skipped} URLs (scraped within last {RESCRAPE_AFTER_DAYS} days)")
    if stale:
        print(f"  Stale (re-scraping): {stale} URLs (older than {RESCRAPE_AFTER_DAYS} days)")
    print(f"  URLs to scrape : {total}")
    print(f"  Workers        : {WORKERS}")
    print(f"  Rescrape after : {RESCRAPE_AFTER_DAYS} days")
    print(f"  Est. time      : ~{max(1, total * 6 // WORKERS // 60)} mins (rough estimate)")
    print("="*60 + "\n")

    if total == 0:
        print("All URLs already scraped!")
        return

    done = 0
    success = 0
    failed  = 0
    start   = time.time()

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = {ex.submit(scrape_one, url): url for url in urls}
        for future in as_completed(futures):
            url, ok, method, msg = future.result()
            done += 1
            if ok:
                success += 1
            else:
                failed += 1

            # ── Progress line ─────────────────────────────────
            elapsed   = time.time() - start
            rate      = done / elapsed if elapsed > 0 else 0
            remaining = (total - done) / rate if rate > 0 else 0
            eta       = str(timedelta(seconds=int(remaining)))
            pct       = done / total * 100

            status_icon = "✓" if ok else "✗"
            short_url   = url[:60] + "..." if len(url) > 60 else url

            print(
                f"[{done:>4}/{total}] {pct:5.1f}%  "
                f"{status_icon}  {method:<20}  "
                f"ETA: {eta:<10}  "
                f"{short_url}"
            )

    # ── Final summary ─────────────────────────────────────────
    elapsed      = time.time() - start
    elapsed_mins = elapsed / 60
    print("\n" + "="*60)
    print(f"  DONE in {str(timedelta(seconds=int(elapsed)))}")
    print(f"  Total    : {total}")
    print(f"  Success  : {success} ({success/total*100:.1f}%)")
    print(f"  Failed   : {failed} ({failed/total*100:.1f}%)")
    print(f"  Saved to : MongoDB → scraped_data collection")
    print("="*60 + "\n")

    # ── Send email alert ──────────────────────────────────────
    try:
        from emailer import send_scrape_complete
        sent = send_scrape_complete(
            total=total,
            success=success,
            failed=failed,
            duration_mins=elapsed_mins,
            job_name=f"Scrape — {INPUT_FILE.split('/')[-1]}",
        )
        if sent:
            print("  📧 Email alert sent!")
    except Exception as e:
        print(f"  Email skipped: {e}")

    # ── Fire webhooks ─────────────────────────────────────────
    try:
        from webhooks import fire_webhooks
        n = fire_webhooks("job_complete", {
            "total":        total,
            "success":      success,
            "failed":       failed,
            "success_rate": round(success/total*100) if total else 0,
            "job_name":     INPUT_FILE.split('/')[-1],
        })
        if n:
            print(f"  🔔 Fired {n} webhook(s)!")
    except Exception as e:
        print(f"  Webhooks skipped: {e}")

if __name__ == '__main__':
    main()
