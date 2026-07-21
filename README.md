# SecureApp — Web Scraper

A full-stack web scraping platform with user authentication, a desktop GUI, and a REST API.
Built with Python, Tkinter, FastAPI, and MongoDB.

---

## Features

- **Auth** — Register, login, reset password with bcrypt-hashed passwords stored in MongoDB
- **Multi-method scraper** — 19 fallback techniques tried in order until one succeeds
  (see `scraper.py`'s `METHOD_REGISTRY` for the single source of truth this count is
  generated from). Reddit's own JSON API and RSS-feed detection are tried first when
  applicable, then:
  1. `requests` with rotating User-Agent + proxy support
  2. `curl-cffi` — TLS fingerprint impersonation
  3. `cloudscraper` — bypasses basic Cloudflare JS challenges
  4. `httpx` — HTTP/2
  5. Mobile User-Agent
  6. Jina.ai reader
  7. `playwright` (headless) with stealth patches
  8. `undetected-chromedriver` — full Chrome, non-headless
  9. Tor network
  10. Retry-After–aware requests
  11. Sitemap parser
  12. Googlebot User-Agent — many sites allowlist crawlers for SEO
  13. Bing Cache
  14. Archive.today
  15. Google AMP Cache
  16. **Wayback Machine** — fetches archived snapshots as last resort

  `playwright` (visible browser) is also available and used when a domain's
  cached "best method" calls for it, bringing the total to 19.
- **HTML section parsing** — extracts `<header>`, `<main>`, and `<footer>` separately
- **Web dashboard** — Streamlit app with auth, analytics, scheduling, webhooks, and a
  no-code visual builder (`app.py`)
- **Desktop GUI** — dark-themed Tkinter app with live progress bar and log stream
- **Chrome extension** — scrape directly from the browser
- **REST API** — FastAPI endpoints for scraping and retrieving results programmatically
- **MongoDB** — stores every scrape result (success or failure) with metadata

---

## Tech Stack

| Layer | Tech |
|---|---|
| GUI | Python Tkinter |
| REST API | FastAPI + Uvicorn |
| Auth | bcrypt |
| Database | MongoDB (PyMongo) |
| Scraping | requests, BeautifulSoup, Playwright, cloudscraper, undetected-chromedriver |
| Compression | brotli, gzip, deflate |

---

## Setup

### 1. Clone & create virtual environment
```bash
git clone <your-repo-url>
cd Py-scrapper
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
playwright install chromium
```

### 3. Configure environment
```bash
cp .env.example .env
# Edit .env if your MongoDB is not on localhost:27017
```

### 4. Make sure MongoDB is running
```bash
mongod
```

---

## Running

### Desktop GUI
```bash
python main.py
```

### REST API
```bash
uvicorn api:app --reload
```
API docs available at: `http://127.0.0.1:8000/docs`

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/register` | Create account |
| POST | `/auth/login` | Login → get bearer token |
| POST | `/auth/logout` | Invalidate token |
| POST | `/scrape` | Scrape one or more URLs |
| GET | `/results` | Fetch past scrape results |
| GET | `/results/{url}` | Fetch result for a specific URL |
| GET | `/health` | Health check |

### Example usage
```bash
# Register
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "rushika", "password": "mypassword"}'

# Login
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "rushika", "password": "mypassword"}'

# Scrape (use token from login response)
curl -X POST http://localhost:8000/scrape \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"urls": ["https://example.com"]}'
```

---

## Project Structure

```
.
├── main.py          # Tkinter desktop GUI
├── api.py           # FastAPI REST API
├── scraper.py       # Multi-method scraping engine
├── auth.py          # User auth (bcrypt)
├── db.py            # MongoDB connection
├── schema.py        # MongoDB document schema
├── requirements.txt
├── .env.example
└── downloads/       # Saved HTML / Markdown exports
```

---

## Proxy Support

To route scraping through residential proxies, edit `PROXY_LIST` in `scraper.py`:
```python
PROXY_LIST = [
    "http://user:password@proxy-host:port",
]
```
Supports BrightData, Oxylabs, Smartproxy, and any HTTP/HTTPS proxy format.

---

*Built by Rushika Gupta — NTU Singapore*
