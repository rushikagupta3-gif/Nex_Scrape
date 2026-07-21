"""
NexScrape Webhooks
POST scrape results to any URL (Zapier, Slack, Discord, your own server).

Webhooks are stored in MongoDB and fired automatically when jobs complete.
100% free — just an outbound HTTP POST.
"""

import os
import json
import requests
from datetime import datetime, timezone
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

client       = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017/"))
db           = client[os.getenv("DB_NAME", "login_app")]
webhooks_col = db["webhooks"]


def add_webhook(url: str, name: str = "", event: str = "job_complete", username: str = ""):
    """Register a new webhook."""
    import uuid
    hook = {
        "hook_id":    str(uuid.uuid4())[:8],
        "url":        url,
        "name":       name or "Webhook",
        "event":      event,            # job_complete | each_url | on_failure
        "active":     True,
        "username":   username,
        "created_at": datetime.now(timezone.utc),
        "fire_count": 0,
    }
    webhooks_col.insert_one(hook)
    return hook["hook_id"]


def list_webhooks(username: str = None):
    q = {"active": True}
    if username:
        q["username"] = username
    return list(webhooks_col.find(q, {"_id": 0}))


def delete_webhook(hook_id: str):
    webhooks_col.update_one({"hook_id": hook_id}, {"$set": {"active": False}})


def _detect_platform(url: str) -> str:
    if "hooks.slack.com" in url:
        return "slack"
    if "discord.com/api/webhooks" in url or "discordapp.com/api/webhooks" in url:
        return "discord"
    return "generic"


def fire_webhooks(event: str, payload: dict, username: str = None):
    """Fire all active webhooks matching an event."""
    hooks = list_webhooks(username)
    fired = 0
    for hook in hooks:
        if hook.get("event") != event and hook.get("event") != "all":
            continue
        url      = hook["url"]
        platform = _detect_platform(url)

        try:
            if platform == "slack":
                body = {"text": _format_slack(payload)}
            elif platform == "discord":
                body = {"content": _format_discord(payload)}
            else:
                body = {"event": event, "data": payload, "timestamp": datetime.now(timezone.utc).isoformat()}

            resp = requests.post(url, json=body, timeout=10)
            if resp.status_code < 300:
                fired += 1
                webhooks_col.update_one(
                    {"hook_id": hook["hook_id"]},
                    {"$set": {"last_fired": datetime.now(timezone.utc)}, "$inc": {"fire_count": 1}}
                )
        except Exception:
            continue
    return fired


def _format_slack(p: dict) -> str:
    if "total" in p:
        return (f":spider_web: *NexScrape Job Complete*\n"
                f"Total: {p.get('total',0)} | Success: {p.get('success',0)} | "
                f"Failed: {p.get('failed',0)} | Rate: {p.get('success_rate',0)}%")
    return f":spider_web: *NexScrape*: {p.get('url','')} — {p.get('status','done')}"


def _format_discord(p: dict) -> str:
    if "total" in p:
        return (f"🕷️ **NexScrape Job Complete**\n"
                f"Total: {p.get('total',0)} | Success: {p.get('success',0)} | "
                f"Failed: {p.get('failed',0)} | Rate: {p.get('success_rate',0)}%")
    return f"🕷️ **NexScrape**: {p.get('url','')} — {p.get('status','done')}"


def test_webhook(url: str) -> bool:
    """Send a test payload to a webhook URL."""
    platform = _detect_platform(url)
    test_payload = {
        "total": 100, "success": 92, "failed": 8, "success_rate": 92,
        "message": "This is a test from NexScrape!",
    }
    try:
        if platform == "slack":
            body = {"text": _format_slack(test_payload)}
        elif platform == "discord":
            body = {"content": _format_discord(test_payload)}
        else:
            body = {"event": "test", "data": test_payload}
        resp = requests.post(url, json=body, timeout=10)
        return resp.status_code < 300
    except Exception:
        return False
