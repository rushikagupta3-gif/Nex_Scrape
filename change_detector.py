"""
NexScrape Change Detection
Tracks content hashes over time and detects when a page changes.
100% free — just hashing + MongoDB.
"""

import os
import hashlib
from datetime import datetime, timezone
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

client      = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017/"))
db          = client[os.getenv("DB_NAME", "login_app")]
watches_col = db["page_watches"]      # URLs being monitored
history_col = db["page_history"]      # content hash snapshots


def _content_hash(data: dict) -> str:
    """Build a stable hash of the meaningful content of a scrape result."""
    parts = [
        data.get("title", ""),
        " ".join(data.get("headings", [])),
        " ".join(data.get("paragraphs", [])),
    ]
    blob = "\n".join(parts).encode("utf-8", errors="replace")
    return hashlib.sha256(blob).hexdigest()


def add_watch(url: str, username: str = "") -> str:
    """Start watching a URL for changes."""
    import uuid
    watch = {
        "watch_id":   str(uuid.uuid4())[:8],
        "url":        url,
        "username":   username,
        "active":     True,
        "created_at": datetime.now(timezone.utc),
        "last_hash":  None,
        "last_checked": None,
        "change_count": 0,
    }
    watches_col.update_one({"url": url, "username": username},
                           {"$setOnInsert": watch}, upsert=True)
    return watch["watch_id"]


def list_watches(username: str = None):
    q = {"active": True}
    if username:
        q["username"] = username
    return list(watches_col.find(q, {"_id": 0}).sort("created_at", -1))


def delete_watch(watch_id: str):
    watches_col.update_one({"watch_id": watch_id}, {"$set": {"active": False}})


def check_for_change(url: str, data: dict, username: str = "") -> dict:
    """
    Compare a fresh scrape against the stored hash.
    Returns {changed: bool, first_seen: bool, diff_summary: str}.
    """
    new_hash = _content_hash(data)
    watch    = watches_col.find_one({"url": url, "username": username})

    if not watch:
        return {"changed": False, "first_seen": True, "watching": False}

    old_hash = watch.get("last_hash")
    changed  = old_hash is not None and old_hash != new_hash
    first    = old_hash is None

    # Update watch record
    update = {"last_hash": new_hash, "last_checked": datetime.now(timezone.utc)}
    if changed:
        update_inc = {"change_count": 1}
        watches_col.update_one({"url": url, "username": username},
                               {"$set": update, "$inc": update_inc})
        # Save a history snapshot
        history_col.insert_one({
            "url":       url,
            "username":  username,
            "hash":      new_hash,
            "title":     data.get("title", ""),
            "headings":  data.get("headings", [])[:5],
            "changed_at": datetime.now(timezone.utc),
        })
    else:
        watches_col.update_one({"url": url, "username": username}, {"$set": update})

    return {
        "changed":    changed,
        "first_seen": first,
        "watching":   True,
        "change_count": watch.get("change_count", 0) + (1 if changed else 0),
    }


def get_history(url: str, username: str = ""):
    """Get the change history for a URL."""
    return list(history_col.find(
        {"url": url, "username": username}, {"_id": 0}
    ).sort("changed_at", -1).limit(20))
