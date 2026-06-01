"""
REST API layer for the scraper.
Run with:  uvicorn api:app --reload
Docs at:   http://127.0.0.1:8000/docs
"""

from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, HttpUrl
from typing import List, Optional
from datetime import datetime, timedelta
import secrets

from auth import register_user, login_user
from scraper import scrape_website
from db import scraped_collection, users_collection
from schema import create_scraped_document

app = FastAPI(
    title="SecureApp Scraper API",
    description="Multi-method web scraper with auth — built by Rushika Gupta",
    version="1.0.0",
)

# ── Simple token store (in-memory; good enough for a portfolio project) ─────
_active_tokens: dict[str, str] = {}   # token → username

security = HTTPBearer()

def _issue_token(username: str) -> str:
    token = secrets.token_hex(32)
    _active_tokens[token] = username
    return token

def get_current_user(creds: HTTPAuthorizationCredentials = Depends(security)) -> str:
    token = creds.credentials
    user  = _active_tokens.get(token)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid or expired token.")
    return user


# ── Schemas ──────────────────────────────────────────────────────────────────
class RegisterRequest(BaseModel):
    username: str
    password: str

class LoginRequest(BaseModel):
    username: str
    password: str

class ScrapeRequest(BaseModel):
    urls: List[str]

class ScrapeResult(BaseModel):
    url: str
    success: bool
    title: Optional[str]        = None
    method: Optional[str]       = None
    status_code: Optional[int]  = None
    headings_count: int         = 0
    paragraphs_count: int       = 0
    links_count: int            = 0
    images_count: int           = 0
    error: Optional[str]        = None
    saved_to_db: bool           = False


# ── Auth endpoints ────────────────────────────────────────────────────────────
@app.post("/auth/register", tags=["Auth"])
def register(body: RegisterRequest):
    """Create a new user account."""
    if len(body.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters.")
    ok, msg = register_user(body.username, body.password)
    if not ok:
        raise HTTPException(409, msg)
    return {"message": msg}


@app.post("/auth/login", tags=["Auth"])
def login(body: LoginRequest):
    """Login and receive a bearer token."""
    ok, msg = login_user(body.username, body.password)
    if not ok:
        raise HTTPException(401, msg)
    token = _issue_token(body.username)
    return {"access_token": token, "token_type": "bearer"}


@app.post("/auth/logout", tags=["Auth"])
def logout(creds: HTTPAuthorizationCredentials = Depends(security)):
    """Invalidate the current token."""
    _active_tokens.pop(creds.credentials, None)
    return {"message": "Logged out."}


# ── Scrape endpoints ──────────────────────────────────────────────────────────
@app.post("/scrape", response_model=List[ScrapeResult], tags=["Scraper"])
def scrape(body: ScrapeRequest, username: str = Depends(get_current_user)):
    """
    Scrape one or more URLs.
    Returns a result object for each URL and saves everything to MongoDB.
    """
    if not body.urls:
        raise HTTPException(400, "Provide at least one URL.")
    if len(body.urls) > 20:
        raise HTTPException(400, "Max 20 URLs per request.")

    results = []
    for url in body.urls:
        url = url.strip()
        if not url.startswith("http"):
            url = "https://" + url

        data  = scrape_website(url)
        saved = False
        try:
            data["url"] = url
            doc = create_scraped_document(data)
            scraped_collection.insert_one(doc)
            saved = True
        except Exception:
            pass

        if data["success"]:
            results.append(ScrapeResult(
                url=url,
                success=True,
                title=data.get("title"),
                method=data.get("method"),
                status_code=data.get("status_code"),
                headings_count=len(data.get("headings", [])),
                paragraphs_count=len(data.get("paragraphs", [])),
                links_count=len(data.get("links", [])),
                images_count=len(data.get("images", [])),
                saved_to_db=saved,
            ))
        else:
            results.append(ScrapeResult(
                url=url,
                success=False,
                error=data.get("message"),
                status_code=data.get("status_code"),
                saved_to_db=saved,
            ))

    return results


@app.get("/results", tags=["Scraper"])
def get_results(
    limit: int = 20,
    skip: int  = 0,
    username: str = Depends(get_current_user),
):
    """Fetch previously scraped results from MongoDB."""
    docs = list(
        scraped_collection.find(
            {},
            {"_id": 0, "html": 0, "markdown": 0,
             "header_html": 0, "body_html": 0, "footer_html": 0}
        ).sort("scraped_at", -1).skip(skip).limit(limit)
    )
    # Convert datetime to ISO string for JSON
    for d in docs:
        if isinstance(d.get("scraped_at"), datetime):
            d["scraped_at"] = d["scraped_at"].isoformat()
    return {"count": len(docs), "results": docs}


@app.get("/results/{url:path}", tags=["Scraper"])
def get_result_by_url(url: str, username: str = Depends(get_current_user)):
    """Fetch the latest scraped result for a specific URL."""
    doc = scraped_collection.find_one(
        {"url": url},
        {"_id": 0, "html": 0, "markdown": 0},
        sort=[("scraped_at", -1)],
    )
    if not doc:
        raise HTTPException(404, f"No result found for: {url}")
    if isinstance(doc.get("scraped_at"), datetime):
        doc["scraped_at"] = doc["scraped_at"].isoformat()
    return doc


# ── Health check ─────────────────────────────────────────────────────────────
@app.get("/health", tags=["System"])
def health():
    """Simple health check."""
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}
