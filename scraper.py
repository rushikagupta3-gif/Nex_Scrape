import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import time
import random
import zlib
import gzip

try:
    import brotli
    HAS_BROTLI = True
except ImportError:
    HAS_BROTLI = False

try:
    import brotlicffi as _brotlicffi
    HAS_BROTLICFFI = True
except ImportError:
    HAS_BROTLICFFI = False

def _brotli_decompress(raw):
    """Try brotli then brotlicffi — returns decoded text or raises."""
    if HAS_BROTLI:
        try:
            return brotli.decompress(raw).decode("utf-8", errors="replace")
        except Exception:
            pass
    if HAS_BROTLICFFI:
        return _brotlicffi.decompress(raw).decode("utf-8", errors="replace")
    raise RuntimeError("No brotli library available")

try:
    from markdownify import markdownify as md
    HAS_MARKDOWNIFY = True
except ImportError:
    HAS_MARKDOWNIFY = False

try:
    import cloudscraper
    HAS_CLOUDSCRAPER = True
except ImportError:
    HAS_CLOUDSCRAPER = False

try:
    from playwright.sync_api import sync_playwright
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False

try:
    from playwright_stealth import stealth_sync
    HAS_STEALTH = True
except ImportError:
    HAS_STEALTH = False

try:
    import undetected_chromedriver as uc
    HAS_UC = True
except ImportError:
    HAS_UC = False

try:
    from curl_cffi import requests as curl_requests
    HAS_CURL_CFFI = True
except ImportError:
    HAS_CURL_CFFI = False

try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

try:
    import feedparser
    HAS_FEEDPARSER = True
except ImportError:
    HAS_FEEDPARSER = False

try:
    import socks
    HAS_SOCKS = True
except ImportError:
    HAS_SOCKS = False

try:
    from fake_useragent import UserAgent
    _ua = UserAgent()
    def random_ua():
        return _ua.random
except Exception:
    _FALLBACK_UAS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0",
    ]
    def random_ua():
        return random.choice(_FALLBACK_UAS)

# ─────────────────────────────────────────────────────────────
# PROXY CONFIGURATION
# Add your residential proxy credentials here.
# Format: "http://user:pass@host:port"
# Leave PROXY_LIST empty [] to disable proxies.
# ─────────────────────────────────────────────────────────────
PROXY_LIST = [
    # "http://user:password@proxy-host-1:port",
    # "http://user:password@proxy-host-2:port",
    # Example (BrightData / Oxylabs / Smartproxy style):
    # "http://username-country-US:password@gate.smartproxy.com:7000",
]

def _get_proxy():
    """Return a random proxy dict for requests, or None if list is empty."""
    if not PROXY_LIST:
        return None
    proxy_url = random.choice(PROXY_LIST)
    return {"http": proxy_url, "https": proxy_url}

def _get_proxy_str():
    """Return a raw proxy URL string, or None."""
    if not PROXY_LIST:
        return None
    return random.choice(PROXY_LIST)

# ─────────────────────────────────────────────────────────────
BLOCKED_HTML_MARKERS = (
    "cf-browser-verification",
    "challenge-platform",
    "just a moment",
    "access denied",
    "please enable cookies",
    "bot detection",
    "captcha",
    "verification required",
    "checking your browser",
    "attention required",
)

TIMEOUT     = 30
MAX_RETRIES = 3

# ─────────────────────────────────────────────────────────────
# ROTATING COOKIE POOLS
# Realistic browser cookie sets that make sessions look human.
# ─────────────────────────────────────────────────────────────
_COOKIE_POOLS = [
    {"pref": "en-US", "timezone": "America/New_York",  "theme": "light"},
    {"pref": "en-GB", "timezone": "Europe/London",     "theme": "dark"},
    {"pref": "en-AU", "timezone": "Australia/Sydney",  "theme": "light"},
    {"pref": "en-SG", "timezone": "Asia/Singapore",    "theme": "light"},
]

def _random_cookies():
    pool = random.choice(_COOKIE_POOLS)
    return {
        "pref":         pool["pref"],
        "tz":           pool["timezone"],
        "theme":        pool["theme"],
        "session_id":   "".join(random.choices("abcdef0123456789", k=32)),
        "visitor_id":   str(random.randint(10**9, 10**10)),
    }

# ─────────────────────────────────────────────────────────────
# JS-HEAVY PAGE DETECTION
# Skip slow methods (requests/cloudscraper) for pages that
# clearly need JavaScript rendering.
# ─────────────────────────────────────────────────────────────
def _needs_js(html):
    """Return True if the page is mostly JS with little real content."""
    if not html or len(html) < 500:
        return True
    soup = BeautifulSoup(html, "html.parser")
    scripts = len(soup.find_all("script"))
    text    = soup.get_text(strip=True)
    # Lots of scripts, almost no text → JS-rendered app
    return scripts > 10 and len(text) < 200

# ─────────────────────────────────────────────────────────────
def _failure(msg, status_code=0):
    return {"success": False, "message": msg, "status_code": status_code}

def _is_binary_garbage(text):
    """Return True if the text looks like undecoded binary (Brotli/gzip bytes)."""
    if not text:
        return True
    # Count non-printable, non-whitespace characters in first 500 chars
    sample = text[:500]
    bad = sum(1 for c in sample if ord(c) < 32 and c not in ('\n', '\r', '\t'))
    return bad / max(len(sample), 1) > 0.08   # >8% garbage chars = binary

def _looks_blocked(html):
    if not html or len(html.strip()) < 200:
        return True
    if _is_binary_garbage(html):
        return True
    lower = html.lower()
    if not any(m in lower for m in BLOCKED_HTML_MARKERS):
        return False
    # Marker found — only treat as blocked if page has very little real content.
    # Real pages often embed "captcha" in form scripts without being bot walls.
    soup  = BeautifulSoup(html, "html.parser")
    text  = soup.get_text(strip=True)
    paras = soup.find_all("p")
    heads = soup.find_all(["h1","h2","h3"])
    if len(text) > 1000 and (len(paras) > 3 or len(heads) > 2):
        return False   # Has real content — not actually blocked
    return True

def _decompress_response(resp):
    """
    Return clean decoded HTML text from a requests Response.
    Handles: plain utf-8, gzip, deflate, Brotli (br).
    Returns (text, error_string_or_None).
    """
    encoding = resp.headers.get("Content-Encoding", "").lower().strip()
    raw = resp.content   # raw bytes, never auto-decoded

    try:
        if "br" in encoding:
            if HAS_BROTLI or HAS_BROTLICFFI:
                try:
                    return _brotli_decompress(raw), None
                except Exception as exc:
                    return None, f"Brotli decompression failed: {exc}"
            else:
                return None, "Install brotli: pip install brotlicffi"
        if "gzip" in encoding:
            try:
                decoded = gzip.decompress(raw)
                return decoded.decode("utf-8", errors="replace"), None
            except Exception:
                # Server lied about gzip — content is already plain text
                text = resp.text
                if not _is_binary_garbage(text):
                    return text, None
        if "deflate" in encoding:
            try:
                decoded = zlib.decompress(raw)
            except zlib.error:
                try:
                    decoded = zlib.decompress(raw, -zlib.MAX_WBITS)
                except Exception:
                    text = resp.text
                    if not _is_binary_garbage(text):
                        return text, None
                    return None, "deflate decompression failed"
            return decoded.decode("utf-8", errors="replace"), None

        # No special encoding — requests already decoded it, but double-check
        text = resp.text
        if _is_binary_garbage(text):
            # Last-ditch: try brotli even if header missing
            if HAS_BROTLI or HAS_BROTLICFFI:
                try:
                    return _brotli_decompress(raw), None
                except Exception:
                    pass
            return None, "Response looks like binary/compressed data but could not be decoded."
        return text, None

    except Exception as exc:
        return None, f"Decompression failed ({encoding}): {exc}" 

def _make_headers():
    return {
        "User-Agent": random_ua(),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br" if HAS_BROTLI else "gzip, deflate",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "Cache-Control": "max-age=0",
        "DNT": "1",
    }

# ─────────────────────────────────────────────────────────────
# METHOD 1 — requests with rotating UA + proxy
# ─────────────────────────────────────────────────────────────
def _fetch_requests(url):
    session  = requests.Session()
    last_err = None
    for attempt in range(MAX_RETRIES):
        try:
            session.headers.update(_make_headers())
            session.cookies.update(_random_cookies())   # rotate cookies
            proxies = _get_proxy()
            if attempt > 0:
                # Exponential backoff with jitter: 2s, 4s, 8s ...
                backoff = (2 ** attempt) + random.uniform(0.5, 1.5)
                time.sleep(backoff)
            resp = session.get(
                url, timeout=TIMEOUT, allow_redirects=True, proxies=proxies
            )
            if resp.status_code in (429, 503) and attempt < MAX_RETRIES - 1:
                time.sleep((2 ** (attempt + 1)) + random.uniform(0, 1))
                continue
            if resp.status_code == 200:
                text, err = _decompress_response(resp)
                if err:
                    last_err = err
                    continue
                resp._content = text.encode("utf-8")
                resp.encoding = "utf-8"
                if not _looks_blocked(resp.text):
                    return resp, None
            return resp, None
        except requests.RequestException as e:
            last_err = e
    return None, last_err

# ─────────────────────────────────────────────────────────────
# METHOD 2 — cloudscraper + proxy
# ─────────────────────────────────────────────────────────────
def _fetch_cloudscraper(url):
    if not HAS_CLOUDSCRAPER:
        return None, "cloudscraper not installed"
    try:
        proxies = _get_proxy()
        scraper = cloudscraper.create_scraper(
            browser={"browser": "chrome", "platform": "windows", "desktop": True}
        )
        scraper.headers.update(_make_headers())
        resp = scraper.get(url, timeout=TIMEOUT, proxies=proxies)
        if resp.status_code == 200:
            text, err = _decompress_response(resp)
            if not err and text:
                resp._content = text.encode("utf-8")
                resp.encoding = "utf-8"
        return resp, None
    except Exception as e:
        return None, str(e)

# ─────────────────────────────────────────────────────────────
# METHOD 3 — Playwright (headless=True) + stealth + proxy
# ─────────────────────────────────────────────────────────────
def _fetch_playwright(url, headless=False):
    if not HAS_PLAYWRIGHT:
        return None, "playwright not installed"
    proxy_str = _get_proxy_str()
    proxy_cfg = None
    if proxy_str:
        from urllib.parse import urlparse as _up
        parsed = _up(proxy_str)
        proxy_cfg = {
            "server": f"{parsed.scheme}://{parsed.hostname}:{parsed.port}",
        }
        if parsed.username:
            proxy_cfg["username"] = parsed.username
        if parsed.password:
            proxy_cfg["password"] = parsed.password
    try:
        with sync_playwright() as p:
            launch_kwargs = dict(
                headless=headless,
                args=[
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                    "--disable-infobars",
                    "--start-maximized",
                ],
            )
            if proxy_cfg:
                launch_kwargs["proxy"] = proxy_cfg

            browser = p.chromium.launch(**launch_kwargs)
            ctx_kwargs = dict(
                user_agent=random_ua(),
                viewport={"width": 1366, "height": 768},
                locale="en-US",
                java_script_enabled=True,
                # Mimic a real user's timezone
                timezone_id="America/New_York",
            )
            ctx = browser.new_context(**ctx_kwargs)
            page = ctx.new_page()

            # Stealth patches
            if HAS_STEALTH:
                stealth_sync(page)

            # Additional JS patches to hide automation fingerprints
            page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3] });
                Object.defineProperty(navigator, 'languages', {
                    get: () => ['en-US', 'en']
                });
                window.chrome = { runtime: {} };
            """)

            page.goto(url, timeout=40000, wait_until="domcontentloaded")
            page.wait_for_timeout(random.randint(2500, 4500))

            # Human-like mouse movement + scroll
            page.mouse.move(
                random.randint(100, 600),
                random.randint(100, 400)
            )
            page.mouse.wheel(0, random.randint(400, 900))
            page.wait_for_timeout(random.randint(1500, 3000))

            html = page.content()
            browser.close()

            class R:
                status_code = 200
                text = html
            return R(), None
    except Exception as e:
        return None, str(e)

# ─────────────────────────────────────────────────────────────
# METHOD 3b — Playwright NON-HEADLESS (visible browser)
# Better for heavily-guarded sites. Slower but harder to detect.
# ─────────────────────────────────────────────────────────────
def _fetch_playwright_visible(url):
    return _fetch_playwright(url, headless=False)

# ─────────────────────────────────────────────────────────────
# METHOD 4 — undetected-chromedriver + proxy
# ─────────────────────────────────────────────────────────────
def _fetch_uc(url):
    if not HAS_UC:
        return None, "undetected_chromedriver not installed"
    driver = None
    try:
        opts = uc.ChromeOptions()
        opts.add_argument("--disable-blink-features=AutomationControlled")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument(f"--user-agent={random_ua()}")

        proxy_str = _get_proxy_str()
        if proxy_str:
            opts.add_argument(f"--proxy-server={proxy_str}")

        # headless=False is intentional here — UC is most effective
        # when it runs a visible browser; many Cloudflare/bot checks
        # specifically look for headless Chrome signals.
        driver = uc.Chrome(options=opts, use_subprocess=True, headless=False)
        driver.get(url)
        time.sleep(random.uniform(3, 5))
        driver.execute_script(
            "window.scrollTo(0, document.body.scrollHeight * 0.4);"
        )
        time.sleep(random.uniform(1.5, 3))
        driver.execute_script(
            "window.scrollTo(0, document.body.scrollHeight * 0.7);"
        )
        time.sleep(1.5)
        html = driver.page_source
        class R:
            status_code = 200
            text = html
        return R(), None
    except Exception as e:
        return None, str(e)
    finally:
        try:
            if driver:
                driver.quit()
        except Exception:
            pass

# ─────────────────────────────────────────────────────────────
# METHOD 5 — curl_cffi (TLS fingerprint impersonation)
# Mimics Chrome/Firefox at the TLS handshake level.
# This defeats Cloudflare, Akamai, and DataDome which fingerprint
# the TLS JA3/JA4 signature — something requests/httpx can't do.
# ─────────────────────────────────────────────────────────────
def _fetch_curl_cffi(url):
    if not HAS_CURL_CFFI:
        return None, "curl_cffi not installed"
    _IMPERSONATIONS = [
        "chrome120", "chrome119", "chrome116",
        "firefox117", "firefox115",
        "safari17_0", "safari16_5",
    ]
    proxy_str = _get_proxy_str()
    proxies   = {"http": proxy_str, "https": proxy_str} if proxy_str else None
    for impersonate in random.sample(_IMPERSONATIONS, len(_IMPERSONATIONS)):
        try:
            resp = curl_requests.get(
                url,
                impersonate=impersonate,
                headers=_make_headers(),
                timeout=TIMEOUT,
                proxies=proxies,
                allow_redirects=True,
            )
            if resp.status_code == 200:
                text = resp.text
                if not _is_binary_garbage(text):
                    class R:
                        status_code = 200
                        pass
                    r = R()
                    r.text = text
                    return r, None
        except Exception:
            continue
    return None, "curl_cffi: all impersonations failed"


# ─────────────────────────────────────────────────────────────
# METHOD 6 — httpx with HTTP/2
# Some CDNs and modern servers treat HTTP/2 clients differently
# from HTTP/1.1 scrapers, reducing the chance of blocking.
# ─────────────────────────────────────────────────────────────
def _fetch_httpx(url):
    if not HAS_HTTPX:
        return None, "httpx not installed"
    proxy_str = _get_proxy_str()
    try:
        with httpx.Client(
            http2=True,
            follow_redirects=True,
            timeout=TIMEOUT,
            headers=_make_headers(),
            proxies=proxy_str,
        ) as client:
            resp = client.get(url)
            if resp.status_code == 200:
                text = resp.text
                if not _is_binary_garbage(text):
                    class R:
                        status_code = 200
                        pass
                    r = R()
                    r.text = text
                    return r, None
            return None, f"httpx: HTTP {resp.status_code}"
    except Exception as e:
        return None, f"httpx: {e}"


# ─────────────────────────────────────────────────────────────
# METHOD 7 — Google Cache
# Fetches Google's cached HTML snapshot of the page.
# Works for indexed public pages that block direct scraping.
# ─────────────────────────────────────────────────────────────
def _fetch_google_cache(url):
    cache_url = f"https://webcache.googleusercontent.com/search?q=cache:{url}"
    try:
        resp = requests.get(
            cache_url,
            headers=_make_headers(),
            timeout=15,
            allow_redirects=True,
        )
        if resp.status_code != 200:
            return None, f"Google Cache: HTTP {resp.status_code}"
        text, err = _decompress_response(resp)
        if err or not text:
            return None, f"Google Cache decode error: {err}"
        # Strip Google's cache banner div
        soup = BeautifulSoup(text, "html.parser")
        for tag in soup.find_all("div", id=["google-cache-hdr", "cacheheader"]):
            tag.decompose()
        clean = str(soup)
        if _looks_blocked(clean):
            return None, "Google Cache: content looks blocked"
        class R:
            status_code = 200
            pass
        r = R()
        r.text = clean
        return r, None
    except Exception as e:
        return None, f"Google Cache: {e}"


# ─────────────────────────────────────────────────────────────
# METHOD 9 — RSS Feed Detection
# Many sites expose RSS even when HTML scraping is blocked.
# Checks common RSS paths and returns structured feed content.
# ─────────────────────────────────────────────────────────────
RSS_PATHS = [
    "/feed", "/rss", "/feed.xml", "/rss.xml", "/atom.xml",
    "/feeds/posts/default", "/blog/feed", "/news/feed",
    "/index.xml", "/?feed=rss2",
]

def _fetch_rss(url):
    if not HAS_FEEDPARSER:
        return None, "feedparser not installed"
    base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    for path in RSS_PATHS:
        try:
            feed_url = base + path
            feed = feedparser.parse(feed_url)
            if feed.bozo:
                continue
            entries = feed.entries
            if not entries:
                continue
            # Build fake HTML from RSS entries so the rest of pipeline works
            items_html = ""
            for e in entries[:20]:
                title   = getattr(e, "title",   "")
                summary = getattr(e, "summary", "")
                link    = getattr(e, "link",    "")
                items_html += f"<article><h2>{title}</h2><p>{summary}</p><a href='{link}'>{link}</a></article>\n"
            html = f"<html><head><title>{getattr(feed.feed,'title','RSS Feed')}</title></head><body>{items_html}</body></html>"
            class R:
                status_code = 200
                text        = html
            return R(), None
        except Exception:
            continue
    return None, "No RSS feed found"


# ─────────────────────────────────────────────────────────────
# METHOD 10 — Sitemap Parser
# /sitemap.xml is almost never blocked. Fetches the sitemap
# and returns the first content page found in it.
# ─────────────────────────────────────────────────────────────
def _fetch_via_sitemap(url):
    base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    try:
        sitemap_resp = requests.get(
            base + "/sitemap.xml",
            headers=_make_headers(), timeout=15, allow_redirects=True
        )
        if sitemap_resp.status_code != 200:
            return None, "No sitemap"
        soup = BeautifulSoup(sitemap_resp.text, "xml")
        locs = [t.text.strip() for t in soup.find_all("loc") if t.text.strip()]
        if not locs:
            return None, "Sitemap empty"
        # Try to fetch a content page from the sitemap
        target = next((l for l in locs if l.rstrip("/") != base.rstrip("/")), locs[0])
        resp = requests.get(
            target, headers=_make_headers(),
            timeout=TIMEOUT, allow_redirects=True
        )
        if resp.status_code == 200 and not _looks_blocked(resp.text):
            class R:
                status_code = 200
                text        = resp.text
            return R(), None
        return None, f"Sitemap page returned {resp.status_code}"
    except Exception as e:
        return None, str(e)


# ─────────────────────────────────────────────────────────────
# METHOD 11 — Tor Network
# Routes through Tor (port 9050) for a completely different
# IP. Requires Tor to be installed and running locally.
# Install: brew install tor && brew services start tor
# ─────────────────────────────────────────────────────────────
def _fetch_tor(url):
    try:
        import socks, socket
        # Quick check that Tor SOCKS5 proxy is reachable
        test = socket.socket()
        test.settimeout(3)
        test.connect(("127.0.0.1", 9050))
        test.close()
    except Exception:
        return None, "Tor not running (install: brew install tor && brew services start tor)"
    try:
        session = requests.Session()
        session.proxies = {
            "http":  "socks5h://127.0.0.1:9050",
            "https": "socks5h://127.0.0.1:9050",
        }
        session.headers.update(_make_headers())
        session.cookies.update(_random_cookies())
        resp = session.get(url, timeout=TIMEOUT, allow_redirects=True)
        if resp.status_code == 200:
            text, err = _decompress_response(resp)
            if not err and text and not _is_binary_garbage(text):
                resp._content = text.encode("utf-8")
                resp.encoding = "utf-8"
                if not _looks_blocked(resp.text):
                    return resp, None
        return None, f"Tor: HTTP {resp.status_code}"
    except Exception as e:
        return None, f"Tor: {e}"


# ─────────────────────────────────────────────────────────────
# METHOD 12 — Wayback Machine (archive.org) fallback
# ─────────────────────────────────────────────────────────────
def _fetch_wayback(url):
    try:
        api_url = f"https://archive.org/wayback/available?url={url}"
        api_resp = requests.get(api_url, timeout=15, headers=_make_headers())
        if api_resp.status_code != 200:
            return None, None, "Wayback API unreachable"
        data      = api_resp.json()
        snapshots = data.get("archived_snapshots", {})
        closest   = snapshots.get("closest", {})
        if not closest.get("available"):
            return None, None, f"No Wayback snapshot found for {url}"
        snapshot_url       = closest["url"]
        snapshot_timestamp = closest.get("timestamp", "unknown")
        snap_resp = requests.get(
            snapshot_url, timeout=TIMEOUT,
            headers=_make_headers(), allow_redirects=True,
        )
        if snap_resp.status_code != 200:
            return None, None, f"Wayback snapshot returned HTTP {snap_resp.status_code}"
        if _looks_blocked(snap_resp.text):
            return None, None, "Wayback snapshot content looks blocked"
        soup = BeautifulSoup(snap_resp.text, "html.parser")
        for tag in soup.find_all(id=["wm-ipp-base", "wm-ipp", "donato"]):
            tag.decompose()
        for tag in soup.find_all("div", class_=["wb-autocomplete-suggestion"]):
            tag.decompose()
        clean_html = str(soup)
        class R:
            status_code = 200
            text        = clean_html
        return R(), snapshot_timestamp, None
    except Exception as e:
        return None, None, str(e)


# ─────────────────────────────────────────────────────────────
# MAIN FETCHER — waterfall with non-headless in the chain
# ─────────────────────────────────────────────────────────────
def _get_page(url):
    last_status_code = 0

    def _try(resp, tag):
        nonlocal last_status_code
        if resp:
            last_status_code = getattr(resp, "status_code", last_status_code)
            if not _looks_blocked(resp.text):
                return resp, tag
        return None, None

    # ── Check RSS first — never blocked, instant ──────────────
    r, _ = _fetch_rss(url)
    if r:
        return r, None, "rss-feed", 200

    # 1. requests + cookie rotation + exponential backoff
    resp, err = _fetch_requests(url)
    r, t = _try(resp, "requests")
    if r and resp.status_code == 200: return r, None, t, last_status_code

    # Skip slow JS-only methods if page clearly needs JS
    skip_simple = resp and resp.status_code == 200 and _needs_js(resp.text)

    # 2. cloudscraper
    if not skip_simple:
        resp2, _ = _fetch_cloudscraper(url)
        r, t = _try(resp2, "cloudscraper")
        if r and resp2.status_code == 200: return r, None, t, last_status_code

    # 3. Tor (different IP entirely)
    resp3, _ = _fetch_tor(url)
    r, t = _try(resp3, "tor")
    if r: return r, None, t, last_status_code

    # 4. curl_cffi — TLS fingerprint impersonation
    resp4, _ = _fetch_curl_cffi(url)
    r, t = _try(resp4, "curl-cffi")
    if r: return r, None, t, last_status_code

    # 5. httpx HTTP/2
    resp5, _ = _fetch_httpx(url)
    r, t = _try(resp5, "httpx-http2")
    if r: return r, None, t, last_status_code

    # 6. playwright headless + stealth
    resp6, _ = _fetch_playwright(url, headless=False)
    r, t = _try(resp6, "playwright-stealth")
    if r: return r, None, t, last_status_code

    # 7. playwright visible
    resp7, _ = _fetch_playwright_visible(url)
    r, t = _try(resp7, "playwright-visible")
    if r: return r, None, t, last_status_code

    # 8. undetected chrome
    resp8, _ = _fetch_uc(url)
    r, t = _try(resp8, "undetected-chrome")
    if r: return r, None, t, last_status_code

    # 9. Sitemap parser
    resp9, _ = _fetch_via_sitemap(url)
    r, t = _try(resp9, "sitemap")
    if r: return r, None, t, last_status_code

    # 10. Google Cache
    resp10, _ = _fetch_google_cache(url)
    r, t = _try(resp10, "google-cache")
    if r: return r, None, t, last_status_code

    # 11. Wayback Machine — last resort
    resp11, timestamp, _ = _fetch_wayback(url)
    r, t = _try(resp11, "wayback")
    if r:
        label = f"wayback-machine ({timestamp[:8] if timestamp and timestamp != 'unknown' else 'cached'})"
        return r, None, label, last_status_code

    return None, (
        "All 11 methods failed including RSS, Tor, Google Cache, and Wayback Machine.\n"
        "The site may be behind a login wall, never indexed, or your "
        "network is blocking outbound requests."
    ), "blocked", last_status_code


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────
def _abs_url(base, href):
    if not href:
        return None
    href = href.strip()
    if href.startswith(("#", "javascript:", "mailto:", "tel:")):
        return None
    if "web.archive.org/web/" in href and base not in href:
        return None
    return urljoin(base, href)

def _pretty_html(raw):
    try:
        return BeautifulSoup(raw, "html.parser").prettify()
    except Exception:
        return raw

def _to_markdown(raw):
    if HAS_MARKDOWNIFY:
        try:
            return md(raw)
        except Exception:
            pass
    return "(markdownify not installed — run: pip install markdownify)"

def _element_to_clean_html(element):
    """Return prettified outer HTML of a BS4 element, or empty string."""
    if element is None:
        return ""
    try:
        return BeautifulSoup(str(element), "html.parser").prettify()
    except Exception:
        return str(element)

# ─────────────────────────────────────────────────────────────
# HTML SECTION PARSER
# Extracts <header>, <main>/<article>/<body-content>, <footer>
# as separate strings and stores them individually.
# ─────────────────────────────────────────────────────────────
_HEADER_SELECTORS = [
    "header",
    "[id*='header']", "[class*='header']",
    "[id*='nav']",    "[class*='navbar']",
    "[role='banner']",
]
_FOOTER_SELECTORS = [
    "footer",
    "[id*='footer']", "[class*='footer']",
    "[role='contentinfo']",
]
_MAIN_SELECTORS = [
    "main",
    "[role='main']",
    "article",
    "[id*='content']", "[class*='content']",
    "[id*='main']",    "[class*='main']",
]

def _first_match(soup, selectors):
    for sel in selectors:
        try:
            tag = soup.select_one(sel)
            if tag:
                return tag
        except Exception:
            pass
    return None

def _parse_sections(html):
    """
    Returns a dict with three keys:
      header_html  — raw HTML of the header section
      body_html    — raw HTML of the main/article section
      footer_html  — raw HTML of the footer section
    Each value is a pretty-printed HTML string (or empty string).
    """
    soup = BeautifulSoup(html, "html.parser")

    header_tag = _first_match(soup, _HEADER_SELECTORS)
    footer_tag = _first_match(soup, _FOOTER_SELECTORS)
    main_tag   = _first_match(soup, _MAIN_SELECTORS)

    # If no explicit <main>, build body content by removing header/footer
    if main_tag is None:
        body = soup.find("body")
        if body:
            cloned = BeautifulSoup(str(body), "html.parser")
            # Remove nodes that match header/footer selectors from the clone
            for sel in _HEADER_SELECTORS + _FOOTER_SELECTORS:
                try:
                    for t in cloned.select(sel):
                        t.decompose()
                except Exception:
                    pass
            main_tag = cloned.find("body") or cloned

    return {
        "header_html": _element_to_clean_html(header_tag),
        "body_html":   _element_to_clean_html(main_tag),
        "footer_html": _element_to_clean_html(footer_tag),
    }

def build_sectioned_html_file(data):
    """
    Build a single downloadable HTML file that clearly separates
    header / main body / footer with visual dividers and labels.
    """
    header  = data.get("header_html", "") or "<p><em>No header section found.</em></p>"
    body    = data.get("body_html",   "") or "<p><em>No main body section found.</em></p>"
    footer  = data.get("footer_html", "") or "<p><em>No footer section found.</em></p>"
    title   = data.get("title", "Scraped Page")
    url     = data.get("url",   "")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title} — Sectioned Export</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #0f0f1e; color: #e0e0e0; padding: 24px;
    }}
    .meta {{
      background: #1a1a2e; border: 1px solid #3d3d6e;
      border-radius: 8px; padding: 16px 20px; margin-bottom: 28px;
    }}
    .meta h1 {{ font-size: 1.1rem; color: #7c3aed; margin-bottom: 4px; }}
    .meta p  {{ font-size: 0.8rem; color: #888; }}
    .section-wrapper {{
      margin-bottom: 32px;
      border: 1px solid #3d3d6e; border-radius: 8px; overflow: hidden;
    }}
    .section-label {{
      display: flex; align-items: center; gap: 10px;
      padding: 10px 16px;
      font-size: 0.78rem; font-weight: 700; letter-spacing: 0.08em;
      text-transform: uppercase;
    }}
    .section-label.header-label {{ background: #1e1b4b; color: #a78bfa; }}
    .section-label.body-label   {{ background: #1a2e1a; color: #4ade80; }}
    .section-label.footer-label {{ background: #2e1a1a; color: #f87171; }}
    .section-content {{
      background: #1a1a2e; padding: 20px;
      overflow-x: auto; white-space: pre-wrap;
      font-family: "Consolas", "Fira Code", monospace;
      font-size: 0.78rem; line-height: 1.6; color: #c8c8e8;
      max-height: 480px; overflow-y: auto;
    }}
    ::-webkit-scrollbar {{ width: 6px; height: 6px; }}
    ::-webkit-scrollbar-track {{ background: #252545; }}
    ::-webkit-scrollbar-thumb {{ background: #7c3aed; border-radius: 3px; }}
  </style>
</head>
<body>
  <div class="meta">
    <h1>🕷️ Sectioned HTML Export</h1>
    <p>Source: {url}</p>
    <p>Page title: {title}</p>
  </div>

  <div class="section-wrapper">
    <div class="section-label header-label">▲ &nbsp;HEADER SECTION</div>
    <div class="section-content">{header}</div>
  </div>

  <div class="section-wrapper">
    <div class="section-label body-label">■ &nbsp;MAIN BODY SECTION</div>
    <div class="section-content">{body}</div>
  </div>

  <div class="section-wrapper">
    <div class="section-label footer-label">▼ &nbsp;FOOTER SECTION</div>
    <div class="section-content">{footer}</div>
  </div>
</body>
</html>
"""

# ─────────────────────────────────────────────────────────────
# PARSE (unchanged core fields + sections added)
# ─────────────────────────────────────────────────────────────
def _parse(html, base_url):
    soup = BeautifulSoup(html, "html.parser")

    title = soup.title.get_text(strip=True) if soup.title else "No title found"

    headings = []
    for tag in soup.find_all(["h1", "h2", "h3"]):
        t = tag.get_text(strip=True)
        if t and t not in headings:
            headings.append(t)
        if len(headings) >= 20:
            break

    paragraphs = []
    for p in soup.find_all("p"):
        t = p.get_text(strip=True)
        if len(t) > 40 and t not in paragraphs:
            paragraphs.append(t)
        if len(paragraphs) >= 25:
            break

    links = []
    for a in soup.find_all("a", href=True):
        full = _abs_url(base_url, a.get("href"))
        if full and full not in links:
            links.append(full)
        if len(links) >= 20:
            break

    images = []
    for img in soup.find_all("img", src=True):
        full = _abs_url(base_url, img.get("src"))
        if full and full not in images:
            images.append(full)
        if len(images) >= 20:
            break

    # ── NEW: parse the three HTML sections ──────────────────
    sections = _parse_sections(html)

    return {
        "title":       title,
        "headings":    headings,
        "paragraphs":  paragraphs,
        "links":       links,
        "images":      images,
        "html":        _pretty_html(html),          # full page (unchanged)
        "markdown":    _to_markdown(html),
        # Three separate sections for MongoDB + download
        "header_html": sections["header_html"],
        "body_html":   sections["body_html"],
        "footer_html": sections["footer_html"],
    }

# ─────────────────────────────────────────────────────────────
# IMAGE DOWNLOAD
# ─────────────────────────────────────────────────────────────
def fetch_image_bytes(url, max_bytes=3_000_000):
    try:
        resp = requests.get(
            url, headers=_make_headers(), timeout=12, stream=True,
            proxies=_get_proxy()
        )
        if resp.status_code != 200:
            return None
        data = b""
        for chunk in resp.iter_content(8192):
            data += chunk
            if len(data) > max_bytes:
                return None
        return data or None
    except Exception:
        return None

# ─────────────────────────────────────────────────────────────
# PUBLIC API
# ─────────────────────────────────────────────────────────────
def scrape_website(url):
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return _failure("Invalid URL — make sure it starts with https://", status_code=400)
    try:
        resp, err, method, last_status_code = _get_page(url)
        if resp is None:
            # Translate last_status_code into something meaningful:
            #   200  → site responded but content was binary/JS/unreadable → 422
            #   0    → pure network failure, no response at all             →   0
            #   else → real HTTP error (403, 404, 503 …)                   → as-is
            if last_status_code == 200:
                final_code = 422   # Unprocessable — got bytes, couldn't parse them
            else:
                final_code = last_status_code   # 0, 403, 404, 503, etc.
            return _failure(err or "Could not access website.",
                            status_code=final_code)
        actual_code = getattr(resp, "status_code", last_status_code or 200)
        if _looks_blocked(resp.text):
            return _failure("Website returned anti-bot protection page.", status_code=actual_code)
        data = _parse(resp.text, url)

        # Ghost-success guard: HTTP 200 but page was JS-only / bot-wall /
        # encrypted and yielded zero usable content.
        title_missing = (not data["title"] or data["title"] == "No title found")
        content_empty = (
            not data["headings"] and
            not data["paragraphs"] and
            not data["links"]
        )
        sections_empty = (
            not data["header_html"] and
            not data["body_html"] and
            not data["footer_html"]
        )
        if title_missing and content_empty and sections_empty:
            return _failure(
                "Page returned HTTP 200 but contained no usable content. "
                "The site likely requires JavaScript rendering or uses "
                "Brotli compression. Try installing: pip install brotli playwright",
                status_code=actual_code
            )

        data["success"]     = True
        data["method"]      = method
        data["status_code"] = actual_code
        return data
    except Exception as exc:
        return _failure(f"Scraping failed: {exc}", status_code=0)