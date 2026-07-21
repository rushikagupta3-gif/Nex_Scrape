"""
NexScrape REST API
Run with:  uvicorn api:app --reload --port 8000
Docs at:   http://localhost:8000/docs
"""

from fastapi import FastAPI, HTTPException, Depends, status, BackgroundTasks, Query, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime, timezone
import os
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

from auth import (
    register_user, login_user, is_admin, get_user_role, set_user_role,
    validate_password_strength, check_registration_rate_limit, record_registration_attempt,
)
from scraper import scrape_website
from db import scraped_collection, users_collection
from schema import create_scraped_document

app = FastAPI(
    title="NexScrape API",
    description="""
## NexScrape — The most powerful free web scraper API

### Features
- 16 scraping methods with automatic fallback
- Playwright stealth for JS-heavy sites
- Parallel scraping up to 20 URLs at once
- MongoDB storage for all results
- Full text extraction — headings, paragraphs, links, images

### Quick Start
1. Register → `POST /auth/register`
2. Login → `POST /auth/login` (get token)
3. Scrape → `POST /scrape` (use token in header)
4. Get results → `GET /results`
    """,
    version="2.0.0",
)

# ── CORS ────────────────────────────────────────────────────────
# Server-to-server calls (requests, curl — the API's own usage example)
# aren't affected by CORS at all; this only matters for browser JS calling
# the API directly. Configurable via ALLOWED_ORIGINS so a real frontend can
# be added without reopening this to every origin on the internet.
_allowed_origins = [
    o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:8501").split(",") if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Token store ───────────────────────────────────────────────
_active_tokens: dict = {}   # token → username
_job_store:     dict = {}   # job_id → status/results

security = HTTPBearer()

def _issue_token(username: str) -> str:
    token = secrets.token_hex(32)
    _active_tokens[token] = username
    return token

def get_current_user(creds: HTTPAuthorizationCredentials = Depends(security)) -> str:
    token = creds.credentials
    # First check session tokens
    user = _active_tokens.get(token)
    if user:
        return user
    # Then check persistent API keys (nxs_...)
    if token.startswith("nxs_"):
        try:
            from api_keys import validate_key
            user = validate_key(token)
            if user:
                return user
        except Exception:
            pass
    raise HTTPException(status_code=401, detail="Invalid or expired token/API key.")


def require_admin(username: str = Depends(get_current_user)) -> str:
    """Dependency that 403s any caller whose role isn't 'admin'."""
    if not is_admin(username):
        raise HTTPException(status_code=403, detail="Admin privileges required.")
    return username


# ── Request / Response Models ─────────────────────────────────
class RegisterRequest(BaseModel):
    username: str
    password: str

class LoginRequest(BaseModel):
    username: str
    password: str

class RoleChangeRequest(BaseModel):
    username: str
    role: str

class ScrapeRequest(BaseModel):
    urls: List[str]
    save: bool = True   # save to MongoDB

class BulkScrapeRequest(BaseModel):
    urls: List[str]     # up to 1000

class ScrapeResult(BaseModel):
    url:              str
    success:          bool
    title:            Optional[str] = None
    method:           Optional[str] = None
    status_code:      Optional[int] = None
    headings:         List[str]     = []
    paragraphs:       List[str]     = []
    links:            List[str]     = []
    images:           List[str]     = []
    headings_count:   int           = 0
    paragraphs_count: int           = 0
    links_count:      int           = 0
    images_count:     int           = 0
    error:            Optional[str] = None
    saved_to_db:      bool          = False
    scraped_at:       Optional[str] = None


# ── Auth ──────────────────────────────────────────────────────
@app.post("/auth/register", tags=["Auth"], summary="Create a new account")
def register(body: RegisterRequest, request: Request):
    # request.client.host is the direct TCP peer — correct for a direct
    # connection, but shows a reverse proxy's IP if deployed behind one.
    client_ip = request.client.host if request.client else None
    allowed, limit_msg = check_registration_rate_limit(client_ip)
    if not allowed:
        raise HTTPException(429, limit_msg)
    pw_ok, pw_err = validate_password_strength(body.password)
    if not pw_ok:
        raise HTTPException(400, pw_err)
    record_registration_attempt(client_ip)
    ok, msg = register_user(body.username, body.password)
    if not ok:
        raise HTTPException(409, msg)
    return {"message": msg}


@app.post("/auth/login", tags=["Auth"], summary="Login and get API token")
def login(body: LoginRequest):
    ok, msg = login_user(body.username, body.password)
    if not ok:
        raise HTTPException(401, msg)
    token = _issue_token(body.username)
    return {
        "access_token": token,
        "token_type":   "bearer",
        "message":      f"Welcome {body.username}! Use this token in Authorization header."
    }


@app.post("/auth/logout", tags=["Auth"], summary="Logout")
def logout(creds: HTTPAuthorizationCredentials = Depends(security)):
    _active_tokens.pop(creds.credentials, None)
    return {"message": "Logged out successfully."}


@app.get("/auth/me", tags=["Auth"], summary="Who am I — reports username and role")
def whoami(username: str = Depends(get_current_user)):
    return {"username": username, "role": get_user_role(username)}


@app.post("/auth/users/role", tags=["Auth"], summary="Admin-only: change another user's role")
def change_role(body: RoleChangeRequest, acting: str = Depends(get_current_user)):
    if not is_admin(acting):
        raise HTTPException(status_code=403, detail="Only admins can change user roles.")
    ok, msg = set_user_role(acting, body.username, body.role)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg}


# ── Scrape (sync, up to 20 URLs) ──────────────────────────────
@app.post("/scrape", tags=["Scraper"], summary="Scrape up to 20 URLs (parallel)")
def scrape(body: ScrapeRequest, username: str = Depends(get_current_user)):
    """
    Scrape 1-20 URLs in parallel using 16 fallback methods.
    Returns full results including title, headings, paragraphs, links, images.
    """
    if not body.urls:
        raise HTTPException(400, "Provide at least one URL.")
    if len(body.urls) > 20:
        raise HTTPException(400, "Max 20 URLs per request. Use /scrape/bulk for more.")

    urls = [u.strip() if u.startswith("http") else "https://" + u.strip() for u in body.urls]

    def _scrape_one(url):
        data = scrape_website(url)
        data["url"] = url
        saved = False
        if body.save and data.get("success"):
            try:
                doc = create_scraped_document(data)
                scraped_collection.insert_one(doc)
                saved = True
            except Exception:
                pass
        return url, data, saved

    results = []
    with ThreadPoolExecutor(max_workers=20) as ex:
        futures = {ex.submit(_scrape_one, url): url for url in urls}
        for future in as_completed(futures):
            url, data, saved = future.result()
            results.append(ScrapeResult(
                url=url,
                success=data.get("success", False),
                title=data.get("title"),
                method=data.get("method"),
                status_code=data.get("status_code"),
                headings=data.get("headings", []),
                paragraphs=data.get("paragraphs", [])[:5],  # first 5
                links=data.get("links", [])[:10],            # first 10
                images=data.get("images", [])[:10],          # first 10
                headings_count=len(data.get("headings", [])),
                paragraphs_count=len(data.get("paragraphs", [])),
                links_count=len(data.get("links", [])),
                images_count=len(data.get("images", [])),
                error=data.get("message") if not data.get("success") else None,
                saved_to_db=saved,
                scraped_at=datetime.now(timezone.utc).isoformat(),
            ))

    return {
        "total":   len(results),
        "success": sum(1 for r in results if r.success),
        "failed":  sum(1 for r in results if not r.success),
        "results": results,
    }


# ── Bulk Scrape (async, up to 1000 URLs) ─────────────────────
def _run_bulk_job(job_id: str, urls: list, username: str):
    """Runs in background — processes URLs and updates job store."""
    _job_store[job_id]["status"] = "running"
    done = failed = 0

    def _scrape_one(url):
        data = scrape_website(url)
        data["url"] = url
        if data.get("success"):
            try:
                doc = create_scraped_document(data)
                scraped_collection.insert_one(doc)
            except Exception:
                pass
        return url, data

    with ThreadPoolExecutor(max_workers=20) as ex:
        futures = {ex.submit(_scrape_one, url): url for url in urls}
        for future in as_completed(futures):
            url, data = future.result()
            if data.get("success"):
                done += 1
            else:
                failed += 1
            _job_store[job_id]["done"]    = done
            _job_store[job_id]["failed"]  = failed
            _job_store[job_id]["pct"]     = round((done + failed) / len(urls) * 100)

    _job_store[job_id]["status"] = "complete"


@app.post("/scrape/bulk", tags=["Scraper"], summary="Scrape up to 1000 URLs (async background job)")
def bulk_scrape(
    body: BulkScrapeRequest,
    background_tasks: BackgroundTasks,
    username: str = Depends(get_current_user),
):
    """
    Submit up to 1000 URLs for background scraping.
    Returns a job_id — poll GET /scrape/bulk/{job_id} for status.
    """
    if not body.urls:
        raise HTTPException(400, "Provide at least one URL.")
    if len(body.urls) > 1000:
        raise HTTPException(400, "Max 1000 URLs per bulk request.")

    urls   = [u.strip() if u.startswith("http") else "https://" + u.strip() for u in body.urls]
    job_id = str(uuid.uuid4())[:8]

    _job_store[job_id] = {
        "job_id":   job_id,
        "status":   "queued",
        "total":    len(urls),
        "done":     0,
        "failed":   0,
        "pct":      0,
        "username": username,
        "created":  datetime.now(timezone.utc).isoformat(),
    }

    background_tasks.add_task(_run_bulk_job, job_id, urls, username)

    return {
        "job_id":   job_id,
        "message":  f"Job started — {len(urls)} URLs queued.",
        "status_url": f"/scrape/bulk/{job_id}",
    }


@app.get("/scrape/bulk/{job_id}", tags=["Scraper"], summary="Check bulk job status")
def bulk_status(job_id: str, username: str = Depends(get_current_user)):
    job = _job_store.get(job_id)
    if not job:
        raise HTTPException(404, f"Job {job_id} not found.")
    return job


# ── Results ───────────────────────────────────────────────────
@app.get("/results", tags=["Results"], summary="Get all scraped results")
def get_results(
    limit:   int = Query(20, le=200),
    skip:    int = Query(0),
    search:  Optional[str] = Query(None, description="Search in title or URL"),
    username: str = Depends(get_current_user),
):
    """Fetch scraped results from MongoDB. Supports search and pagination."""
    query = {}
    if search:
        query = {"$or": [
            {"url":   {"$regex": search, "$options": "i"}},
            {"title": {"$regex": search, "$options": "i"}},
        ]}

    docs = list(scraped_collection.find(
        query,
        {"_id": 0, "html": 0, "markdown": 0, "header_html": 0, "body_html": 0, "footer_html": 0}
    ).sort("scraped_at", -1).skip(skip).limit(limit))

    total = scraped_collection.count_documents(query)

    for d in docs:
        if isinstance(d.get("scraped_at"), datetime):
            d["scraped_at"] = d["scraped_at"].isoformat()

    return {
        "total":   total,
        "count":   len(docs),
        "skip":    skip,
        "limit":   limit,
        "results": docs,
    }


@app.get("/results/stats", tags=["Results"], summary="Get scraping statistics")
def get_stats(username: str = Depends(get_current_user)):
    """Returns overall scraping statistics."""
    total   = scraped_collection.count_documents({})
    with_url = scraped_collection.count_documents({"url": {"$ne": None}})
    return {
        "total_scraped":  total,
        "with_url":       with_url,
        "domains_scraped": len(scraped_collection.distinct("url")),
    }


@app.delete("/results", tags=["Results"], summary="Clear all scraped results")
def clear_results(username: str = Depends(get_current_user)):
    """Delete all scraped results from MongoDB."""
    result = scraped_collection.delete_many({})
    return {"deleted": result.deleted_count, "message": "All results cleared."}


# ── API Key Management ────────────────────────────────────────
class KeyRequest(BaseModel):
    name: str = "Default"

@app.post("/keys", tags=["API Keys"], summary="Generate a new API key")
def create_key(body: KeyRequest, username: str = Depends(get_current_user)):
    """Generate a persistent API key for programmatic access."""
    from api_keys import generate_key
    key = generate_key(username, body.name)
    return {"api_key": key, "name": body.name,
            "message": "Save this key — it won't be shown again in full."}

@app.get("/keys", tags=["API Keys"], summary="List your API keys")
def get_keys(username: str = Depends(get_current_user)):
    from api_keys import list_keys
    return {"keys": list_keys(username)}

@app.delete("/keys/{key}", tags=["API Keys"], summary="Revoke an API key")
def revoke(key: str, username: str = Depends(get_current_user)):
    from api_keys import revoke_key
    revoke_key(key)
    return {"message": "Key revoked."}


# ── Health ────────────────────────────────────────────────────
@app.get("/health", tags=["System"], summary="Health check")
def health():
    return {
        "status":    "ok",
        "version":   "2.0.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/", tags=["System"], summary="API info")
def root():
    return {
        "name":        "NexScrape API",
        "version":     "2.0.0",
        "docs":        "/docs",
        "endpoints": {
            "register":    "POST /auth/register",
            "login":       "POST /auth/login",
            "scrape":      "POST /scrape (up to 20 URLs)",
            "bulk_scrape": "POST /scrape/bulk (up to 1000 URLs)",
            "results":     "GET /results",
            "stats":       "GET /results/stats",
        }
    }
