"""
Production queue processor — handles 1 lakh URLs/day.

Architecture:
  Fast lane  (aiohttp async, 80 workers) → simple HTTP sites
  Slow lane  (Playwright, process pool)  → JS-heavy sites that fast lane fails

Run with:  python queue_processor.py
"""

import asyncio
import time
import logging
import os
import multiprocessing
from datetime import datetime, timezone
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from collections import defaultdict
from urllib.parse import urlparse

from pymongo import MongoClient, UpdateOne
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s"
)
log = logging.getLogger("QueueProcessor")

# ── MongoDB ───────────────────────────────────────────────────
def _make_db():
    client = MongoClient(
        os.getenv("MONGO_URI", "mongodb://localhost:27017/"),
        maxPoolSize=50,
        serverSelectionTimeoutMS=5000,
    )
    return client[os.getenv("DB_NAME", "login_app")]

db          = _make_db()
jobs_col    = db["scrape_jobs"]
batches_col = db["scrape_batches"]
results_col = db["scraped_data"]

# ── Config ────────────────────────────────────────────────────
FAST_WORKERS     = 80     # async HTTP workers
SLOW_WORKERS     = 6      # Playwright process workers (RAM-limited)
BATCH_SIZE       = 200    # jobs pulled per cycle
DOMAIN_DELAY     = 1.5    # seconds between hits to same domain
POLL_INTERVAL    = 3      # seconds when queue is empty
WRITE_BATCH_SIZE = 50     # MongoDB batch insert size

# ── Domain rate limiter (shared across async tasks) ───────────
_domain_last: dict = defaultdict(float)
_domain_lock = asyncio.Lock() if False else None  # created per event loop

# ── JS-heavy domain list → goes to slow lane ─────────────────
_JS_DOMAINS = {
    "quora.com", "linkedin.com", "twitter.com", "x.com",
    "instagram.com", "facebook.com", "tiktok.com",
    "airbnb.com", "notion.so", "figma.com",
}

def _needs_slow_lane(url: str) -> bool:
    domain = urlparse(url).netloc.lower()
    return any(d in domain for d in _JS_DOMAINS)


# ═════════════════════════════════════════════════════════════
# FAST LANE — async aiohttp (handles ~80% of URLs)
# ═════════════════════════════════════════════════════════════
async def _fast_fetch(session, url: str, semaphore, domain_locks: dict):
    """Single async fetch with domain rate limiting."""
    domain = urlparse(url).netloc

    # Per-domain rate limiting
    if domain not in domain_locks:
        domain_locks[domain] = asyncio.Lock()
    async with domain_locks[domain]:
        last = _domain_last.get(domain, 0)
        wait = DOMAIN_DELAY - (asyncio.get_event_loop().time() - last)
        if wait > 0:
            await asyncio.sleep(wait)
        _domain_last[domain] = asyncio.get_event_loop().time()

    async with semaphore:
        try:
            import random
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
                "Accept-Encoding": "gzip, deflate, br",
                "Sec-CH-UA": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
                "Sec-CH-UA-Mobile": "?0",
                "Sec-CH-UA-Platform": '"Windows"',
                "Sec-Fetch-Dest": "document",
                "Sec-Fetch-Mode": "navigate",
                "Cache-Control": "no-cache",
            }
            async with session.get(
                url, headers=headers, timeout=20,
                allow_redirects=True, ssl=False
            ) as resp:
                if resp.status == 200:
                    text = await resp.text(errors="replace")
                    if text and len(text) > 500 and "<html" in text.lower():
                        return {"success": True, "html": text, "method": "aiohttp-fast", "status_code": 200}
                return {"success": False, "status_code": resp.status}
        except Exception as e:
            return {"success": False, "message": str(e), "status_code": 0}


async def run_fast_lane(urls: list) -> dict:
    """Run async fast lane for a batch of URLs. Returns {url: result}."""
    try:
        import aiohttp
    except ImportError:
        log.warning("aiohttp not installed — fast lane disabled. Run: pip install aiohttp")
        return {}

    semaphore    = asyncio.Semaphore(FAST_WORKERS)
    domain_locks = {}
    results      = {}

    connector = aiohttp.TCPConnector(
        limit=FAST_WORKERS + 20,
        ttl_dns_cache=300,
        ssl=False,
    )
    timeout = aiohttp.ClientTimeout(total=25, connect=8)

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        tasks = [
            asyncio.ensure_future(_fast_fetch(session, url, semaphore, domain_locks))
            for url in urls
        ]
        completed = await asyncio.gather(*tasks, return_exceptions=True)
        for url, result in zip(urls, completed):
            if isinstance(result, Exception):
                results[url] = {"success": False, "message": str(result), "status_code": 0}
            else:
                results[url] = result

    return results


# ═════════════════════════════════════════════════════════════
# SLOW LANE — full scraper (Playwright etc.) in process pool
# ═════════════════════════════════════════════════════════════
def _slow_scrape_worker(url: str) -> dict:
    """Runs in a separate process — full scraper with Playwright."""
    try:
        from scraper import scrape_website
        result = scrape_website(url)
        result["url"] = url
        return result
    except Exception as e:
        return {"success": False, "url": url, "message": str(e), "status_code": 0}


def run_slow_lane(urls: list) -> dict:
    """Run full scraper in a process pool. Returns {url: result}."""
    results = {}
    with ProcessPoolExecutor(max_workers=SLOW_WORKERS) as pool:
        future_to_url = {pool.submit(_slow_scrape_worker, url): url for url in urls}
        for future in as_completed(future_to_url, timeout=120):
            url = future_to_url[future]
            try:
                results[url] = future.result()
            except Exception as e:
                results[url] = {"success": False, "url": url, "message": str(e), "status_code": 0}
    return results


# ═════════════════════════════════════════════════════════════
# RESULT PARSER — extract structured data from raw HTML
# ═════════════════════════════════════════════════════════════
def _parse_fast_result(url: str, raw: dict) -> dict:
    """Parse fast-lane HTML into structured scrape result."""
    if not raw.get("success") or not raw.get("html"):
        return raw
    try:
        from scraper import _parse
        data = _parse(raw["html"], url)
        data["success"]     = True
        data["url"]         = url
        data["method"]      = "aiohttp-fast"
        data["status_code"] = 200
        return data
    except Exception as e:
        return {"success": False, "url": url, "message": str(e), "status_code": 0}


# ═════════════════════════════════════════════════════════════
# BATCH MONGODB WRITER
# ═════════════════════════════════════════════════════════════
def _batch_write_results(results: list):
    """Write scrape results to MongoDB in one bulk operation."""
    if not results:
        return
    try:
        from schema import create_scraped_document
        docs = []
        for r in results:
            try:
                doc = create_scraped_document(r)
                doc["batch_id"] = r.get("batch_id")
                doc["job_id"]   = r.get("job_id")
                docs.append(doc)
            except Exception:
                pass
        if docs:
            results_col.insert_many(docs, ordered=False)
    except Exception as e:
        log.error(f"Batch write error: {e}")


def _batch_update_jobs(updates: list):
    """Bulk update job statuses."""
    if not updates:
        return
    try:
        ops = [
            UpdateOne(
                {"_id": u["_id"]},
                {"$set": {"status": u["status"], "finished_at": datetime.now(timezone.utc)}}
            )
            for u in updates
        ]
        jobs_col.bulk_write(ops, ordered=False)
    except Exception as e:
        log.error(f"Batch job update error: {e}")


# ═════════════════════════════════════════════════════════════
# MAIN BATCH PROCESSOR
# ═════════════════════════════════════════════════════════════
def process_batch():
    """Pull pending jobs, run fast+slow lanes, write results."""
    pending = list(
        jobs_col.find({"status": "pending"})
                .sort("created_at", 1)
                .limit(BATCH_SIZE)
    )
    if not pending:
        return 0

    # Mark all as processing
    ids = [j["_id"] for j in pending]
    jobs_col.update_many(
        {"_id": {"$in": ids}},
        {"$set": {"status": "processing", "started_at": datetime.now(timezone.utc)}}
    )

    # Split into fast and slow lanes
    fast_jobs = [j for j in pending if not _needs_slow_lane(j["url"])]
    slow_jobs = [j for j in pending if _needs_slow_lane(j["url"])]

    log.info(f"Batch: {len(pending)} jobs — {len(fast_jobs)} fast, {len(slow_jobs)} slow")

    all_results = {}

    # ── Fast lane (async) ─────────────────────────────────────
    if fast_jobs:
        fast_urls = [j["url"] for j in fast_jobs]
        t0 = time.time()
        raw_fast = asyncio.run(run_fast_lane(fast_urls))
        elapsed  = time.time() - t0
        log.info(f"Fast lane: {len(fast_urls)} URLs in {elapsed:.1f}s ({len(fast_urls)/elapsed:.1f} URLs/s)")

        for job in fast_jobs:
            url = job["url"]
            raw = raw_fast.get(url, {"success": False})
            if raw.get("success"):
                parsed = _parse_fast_result(url, raw)
            else:
                parsed = raw
            parsed["url"]      = url
            parsed["batch_id"] = job.get("batch_id")
            parsed["job_id"]   = str(job["_id"])
            parsed["_job_doc"] = job
            all_results[url]   = parsed

    # ── Slow lane (process pool) ──────────────────────────────
    if slow_jobs:
        slow_urls = [j["url"] for j in slow_jobs]
        t0 = time.time()
        raw_slow = run_slow_lane(slow_urls)
        elapsed  = time.time() - t0
        log.info(f"Slow lane: {len(slow_urls)} URLs in {elapsed:.1f}s")

        for job in slow_jobs:
            url  = job["url"]
            data = raw_slow.get(url, {"success": False})
            data["url"]      = url
            data["batch_id"] = job.get("batch_id")
            data["job_id"]   = str(job["_id"])
            data["_job_doc"] = job
            all_results[url] = data

    # ── Fast-lane failures → retry via slow lane ──────────────
    fast_failures = [
        v["_job_doc"] for v in all_results.values()
        if not v.get("success") and v.get("_job_doc") in fast_jobs
    ]
    if fast_failures:
        log.info(f"Retrying {len(fast_failures)} fast-lane failures via slow lane...")
        retry_urls = [j["url"] for j in fast_failures]
        retried    = run_slow_lane(retry_urls)
        for job in fast_failures:
            url  = job["url"]
            data = retried.get(url, {"success": False})
            data["url"]      = url
            data["batch_id"] = job.get("batch_id")
            data["job_id"]   = str(job["_id"])
            data["_job_doc"] = job
            all_results[url] = data

    # ── Batch write results ───────────────────────────────────
    to_write = [v for v in all_results.values() if v.get("success")]
    _batch_write_results(to_write)

    # ── Batch update job statuses ─────────────────────────────
    job_updates = []
    for url, data in all_results.items():
        job = data.get("_job_doc", {})
        if job:
            job_updates.append({
                "_id":    job["_id"],
                "status": "done" if data.get("success") else "failed",
            })
    _batch_update_jobs(job_updates)

    # ── Update batch stats ────────────────────────────────────
    batch_ids = set(j.get("batch_id") for j in pending if j.get("batch_id"))
    for batch_id in batch_ids:
        total        = jobs_col.count_documents({"batch_id": batch_id})
        total_done   = jobs_col.count_documents({"batch_id": batch_id, "status": "done"})
        total_failed = jobs_col.count_documents({"batch_id": batch_id, "status": "failed"})
        finished     = total_done + total_failed
        batches_col.update_one(
            {"_id": batch_id},
            {"$set": {
                "done":         total_done,
                "failed":       total_failed,
                "progress_pct": round(finished / total * 100) if total else 0,
                "status":       "complete" if finished >= total else "running",
                "updated_at":   datetime.now(timezone.utc),
            }}
        )

    done   = sum(1 for v in all_results.values() if v.get("success"))
    failed = len(all_results) - done
    log.info(f"Batch complete — {done} OK, {failed} failed out of {len(pending)}")
    return len(pending)


# ═════════════════════════════════════════════════════════════
# ENTRY POINT
# ═════════════════════════════════════════════════════════════
def run():
    log.info("=" * 60)
    log.info("NexScrape Queue Processor — Production Mode")
    log.info(f"Fast workers : {FAST_WORKERS} (async aiohttp)")
    log.info(f"Slow workers : {SLOW_WORKERS} (Playwright process pool)")
    log.info(f"Batch size   : {BATCH_SIZE}")
    log.info(f"Domain delay : {DOMAIN_DELAY}s")
    log.info("=" * 60)

    total_processed = 0
    start_time      = time.time()

    while True:
        try:
            n = process_batch()
            total_processed += n
            if n == 0:
                log.info(f"Queue empty — waiting {POLL_INTERVAL}s... (total processed: {total_processed})")
                time.sleep(POLL_INTERVAL)
            else:
                elapsed  = time.time() - start_time
                rate     = total_processed / elapsed * 3600
                log.info(f"Rate: {rate:.0f} URLs/hour  |  {rate*24:.0f} URLs/day  |  Total: {total_processed}")
        except KeyboardInterrupt:
            log.info("Shutting down...")
            break
        except Exception as e:
            log.error(f"Processor error: {e}")
            time.sleep(10)


if __name__ == "__main__":
    multiprocessing.set_start_method("spawn", force=True)
    run()
