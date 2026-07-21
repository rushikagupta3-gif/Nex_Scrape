"""
NexScrape Scheduler — run recurring scrape jobs automatically.

Run with:  python scheduler.py
"""

import schedule
import time
import json
import os
import logging
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s"
)
log = logging.getLogger("Scheduler")

# ── MongoDB ───────────────────────────────────────────────────
client        = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017/"))
db            = client[os.getenv("DB_NAME", "login_app")]
schedules_col = db["scheduled_jobs"]
results_col   = db["scraped_data"]

SCHEDULES_FILE = "schedules.json"

# ── Load/Save schedules ───────────────────────────────────────
def load_schedules():
    """Load saved schedules from MongoDB."""
    return list(schedules_col.find({"active": True}, {"_id": 0}))

def save_schedule(job: dict):
    """Save a schedule to MongoDB."""
    schedules_col.update_one(
        {"job_id": job["job_id"]},
        {"$set": job},
        upsert=True
    )

def delete_schedule(job_id: str):
    """Delete a schedule."""
    schedules_col.update_one(
        {"job_id": job_id},
        {"$set": {"active": False}}
    )

# ── Run a scheduled scrape ────────────────────────────────────
def run_scheduled_scrape(job_id: str):
    """Execute a scheduled scrape job."""
    job = schedules_col.find_one({"job_id": job_id})
    if not job or not job.get("active"):
        return

    urls = job.get("urls", [])
    log.info(f"Running scheduled job '{job.get('name')}' — {len(urls)} URLs")

    from scraper import scrape_website
    from schema import create_scraped_document

    done = failed = 0

    def _scrape_one(url):
        data = scrape_website(url)
        data["url"] = url
        if data.get("success"):
            try:
                doc = create_scraped_document(data)
                doc["scheduled_job_id"] = job_id
                results_col.insert_one(doc)
            except Exception:
                pass
        return data.get("success", False)

    with ThreadPoolExecutor(max_workers=20) as ex:
        futures = [ex.submit(_scrape_one, url) for url in urls]
        for future in as_completed(futures):
            if future.result():
                done += 1
            else:
                failed += 1

    # Update last run info
    schedules_col.update_one(
        {"job_id": job_id},
        {"$set": {
            "last_run":     datetime.now(timezone.utc).isoformat(),
            "last_success": done,
            "last_failed":  failed,
            "run_count":    job.get("run_count", 0) + 1,
        }}
    )
    log.info(f"Job '{job.get('name')}' done — {done} OK, {failed} failed")

# ── Schedule a job ────────────────────────────────────────────
def schedule_job(job: dict):
    """Add a job to the scheduler based on frequency."""
    job_id    = job["job_id"]
    frequency = job.get("frequency", "daily")
    run_time  = job.get("run_time", "09:00")  # HH:MM

    if frequency == "hourly":
        schedule.every().hour.do(run_scheduled_scrape, job_id=job_id).tag(job_id)
    elif frequency == "daily":
        schedule.every().day.at(run_time).do(run_scheduled_scrape, job_id=job_id).tag(job_id)
    elif frequency == "weekly":
        schedule.every().monday.at(run_time).do(run_scheduled_scrape, job_id=job_id).tag(job_id)
    elif frequency == "every_6h":
        schedule.every(6).hours.do(run_scheduled_scrape, job_id=job_id).tag(job_id)
    elif frequency == "every_12h":
        schedule.every(12).hours.do(run_scheduled_scrape, job_id=job_id).tag(job_id)

    log.info(f"Scheduled '{job.get('name')}' — {frequency} at {run_time}")

# ── Main loop ─────────────────────────────────────────────────
def run():
    log.info("=" * 50)
    log.info("NexScrape Scheduler started")
    log.info("=" * 50)

    # Load all active schedules from MongoDB
    jobs = load_schedules()
    if jobs:
        for job in jobs:
            schedule_job(job)
        log.info(f"Loaded {len(jobs)} scheduled jobs")
    else:
        log.info("No scheduled jobs found — waiting for new ones...")

    while True:
        schedule.run_pending()
        # Check for new schedules every 30 seconds
        time.sleep(30)

if __name__ == "__main__":
    run()
