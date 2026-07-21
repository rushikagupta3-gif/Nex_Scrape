"""
NexScrape API Key Management
Generate persistent API keys so users can call the API programmatically.
100% free — keys stored in MongoDB.
"""

import os
import secrets
from datetime import datetime, timezone
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

client    = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017/"))
db        = client[os.getenv("DB_NAME", "login_app")]
keys_col  = db["api_keys"]


def generate_key(username: str, name: str = "Default") -> str:
    """Generate a new API key for a user."""
    key = "nxs_" + secrets.token_hex(24)
    keys_col.insert_one({
        "key":        key,
        "name":       name,
        "username":   username,
        "active":     True,
        "created_at": datetime.now(timezone.utc),
        "last_used":  None,
        "use_count":  0,
    })
    return key


def list_keys(username: str):
    """List a user's API keys (masked)."""
    keys = list(keys_col.find({"username": username, "active": True}, {"_id": 0}))
    for k in keys:
        full = k["key"]
        k["masked"] = full[:12] + "•" * 12 + full[-4:]
    return keys


def revoke_key(key: str):
    keys_col.update_one({"key": key}, {"$set": {"active": False}})


def validate_key(key: str):
    """Return username if key is valid, else None. Updates usage stats."""
    rec = keys_col.find_one({"key": key, "active": True})
    if not rec:
        return None
    keys_col.update_one(
        {"key": key},
        {"$set": {"last_used": datetime.now(timezone.utc)}, "$inc": {"use_count": 1}}
    )
    return rec["username"]
