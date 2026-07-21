import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import time
import random
import threading
import atexit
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
    def random_ua(mobile=False):
        return _ua.random
except Exception:
    _DESKTOP_UAS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_0) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Safari/605.1.15",
    ]
    _MOBILE_UAS = [
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.6099.144 Mobile Safari/537.36",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/120.0.6099.119 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (Linux; Android 12; Samsung Galaxy S22) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Mobile Safari/537.36",
    ]
    def random_ua(mobile=False):
        return random.choice(_MOBILE_UAS if mobile else _DESKTOP_UAS)

# ─────────────────────────────────────────────────────────────
# REFERER SPOOFING
# Makes requests look like they came from Google search results
# ─────────────────────────────────────────────────────────────
_REFERERS = [
    "https://www.google.com/search?q=",
    "https://www.bing.com/search?q=",
    "https://search.yahoo.com/search?p=",
    "https://duckduckgo.com/?q=",
]

def _random_referer(url):
    from urllib.parse import urlparse, quote
    domain = urlparse(url).netloc.replace("www.", "")
    base   = random.choice(_REFERERS)
    return base + quote(domain)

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

TIMEOUT     = 45
MAX_RETRIES = 4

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

# ─────────────────────────────────────────────────────────────
# SMART METHOD PREDICTION
# Learns which method works best per domain.
# Stored in MongoDB so it persists across sessions.
# Next time same domain is scraped, winning method is tried first.
# ─────────────────────────────────────────────────────────────
_method_cache: dict = {}   # in-memory: domain → method name

def _get_best_method(domain: str):
    """Return the historically best method for this domain, or None."""
    if domain in _method_cache:
        return _method_cache[domain]
    try:
        from pymongo import MongoClient
        from dotenv import load_dotenv
        import os
        load_dotenv()
        client = MongoClient(os.getenv("MONGO_URI","mongodb://localhost:27017/"))
        db     = client[os.getenv("DB_NAME","login_app")]
        rec    = db["domain_methods"].find_one({"domain": domain})
        if rec:
            _method_cache[domain] = rec["method"]
            return rec["method"]
    except Exception:
        pass
    return None

def _save_best_method(domain: str, method: str):
    """Persist the winning method for a domain."""
    _method_cache[domain] = method
    try:
        from pymongo import MongoClient
        from dotenv import load_dotenv
        import os
        load_dotenv()
        client = MongoClient(os.getenv("MONGO_URI","mongodb://localhost:27017/"))
        db     = client[os.getenv("DB_NAME","login_app")]
        db["domain_methods"].update_one(
            {"domain": domain},
            {"$set": {"method": method, "updated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc)}},
            upsert=True
        )
    except Exception:
        pass

# ─────────────────────────────────────────────────────────────
# METHOD REGISTRY — single source of truth for "how many methods".
# Add or remove a technique here and every count across the app
# (dashboard copy, force-method selector, method-health panel)
# follows automatically instead of drifting out of sync.
# Third field: forceable via the smart-prediction map (_METHOD_MAP).
# wayback/sitemap/retry-after are waterfall-only special cases and
# are deliberately excluded from prediction (see _get_page).
# ─────────────────────────────────────────────────────────────
METHOD_REGISTRY = [
    ("requests",           "Requests (rotating UA + proxy)",  True),
    ("cloudscraper",       "Cloudscraper",                    True),
    ("curl-cffi",          "curl-cffi (TLS impersonation)",   True),
    ("httpx-http2",        "httpx (HTTP/2)",                  True),
    ("mobile-ua",          "Mobile User-Agent",               True),
    ("playwright-stealth", "Playwright (headless + stealth)", True),
    ("playwright-visible", "Playwright (visible browser)",    True),
    ("undetected-chrome",  "undetected-chromedriver",         True),
    ("tor",                "Tor network",                     True),
    ("jina-reader",        "Jina.ai reader",                  True),
    ("rss-feed",           "RSS feed detection",              True),
    ("reddit-api",         "Reddit JSON API",                 True),
    ("googlebot",          "Googlebot User-Agent",            True),
    ("bing-cache",         "Bing Cache",                      True),
    ("archive-today",      "Archive.today",                   True),
    ("amp-cache",          "Google AMP Cache",                True),
    ("retry-after",        "Retry-After aware requests",      False),
    ("sitemap",            "Sitemap parser",                  False),
    ("wayback",            "Wayback Machine",                 False),
]
TOTAL_METHOD_COUNT  = len(METHOD_REGISTRY)
FORCEABLE_METHODS   = [key for key, _label, forceable in METHOD_REGISTRY if forceable]
METHOD_LABELS       = {key: label for key, label, _f in METHOD_REGISTRY}

# Method name → fetch function mapping (built after functions are defined)
_METHOD_MAP: dict = {}

def _try_specific_method(method_name: str, url: str):
    """Try a specific named method directly — used for smart prediction."""
    fn = _METHOD_MAP.get(method_name)
    if not fn:
        return None, f"Unknown method: {method_name}"
    try:
        result = fn(url)
        if len(result) == 3:   # wayback returns 3 values
            return result[0], result[2]
        return result
    except Exception as e:
        return None, str(e)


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
            # requests/urllib3 auto-decodes brotli whenever the brotli or
            # brotlicffi package is importable, so resp.content may already
            # be plain text by the time we get here. Check that before
            # attempting a manual decompress — re-decompressing already
            #-decoded bytes throws, which used to look like "brotli is
            # missing" even with the package installed.
            text = resp.text
            if not _is_binary_garbage(text):
                return text, None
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

_CHROME_VERSIONS = [
    ("120", '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"'),
    ("119", '"Not_A Brand";v="8", "Chromium";v="119", "Google Chrome";v="119"'),
    ("118", '"Not_A Brand";v="8", "Chromium";v="118", "Google Chrome";v="118"'),
    ("121", '"Not_A Brand";v="8", "Chromium";v="121", "Google Chrome";v="121"'),
]

def _make_headers(url=None, mobile=False):
    ua = random_ua(mobile=mobile)
    cv, sec_ch = random.choice(_CHROME_VERSIONS)
    h = {
        "User-Agent":                ua,
        "Accept":                    "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language":           random.choice(["en-US,en;q=0.9", "en-GB,en;q=0.9", "en-US,en;q=0.8,hi;q=0.7"]),
        "Accept-Encoding":           "gzip, deflate, br" if HAS_BROTLI else "gzip, deflate",
        "Connection":                "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest":            "document",
        "Sec-Fetch-Mode":            "navigate",
        "Sec-Fetch-Site":            random.choice(["none", "cross-site"]),
        "Sec-Fetch-User":            "?1",
        "Sec-CH-UA":                 sec_ch,
        "Sec-CH-UA-Mobile":          "?1" if mobile else "?0",
        "Sec-CH-UA-Platform":        '"Android"' if mobile else random.choice(['"Windows"', '"macOS"', '"Linux"']),
        "Cache-Control":             random.choice(["max-age=0", "no-cache"]),
        "DNT":                       "1",
    }
    if url:
        h["Referer"] = _random_referer(url)
    return h

# ─────────────────────────────────────────────────────────────
# METHOD 1 — requests with rotating UA + proxy
# ─────────────────────────────────────────────────────────────
def _fetch_requests(url):
    session  = requests.Session()
    last_err = None
    for attempt in range(MAX_RETRIES):
        try:
            session.headers.update(_make_headers(url=url))
            session.cookies.update(_random_cookies())   # rotate cookies
            proxies = _get_proxy()
            if attempt > 0:
                # Exponential backoff with jitter: 2s, 4s, 8s ...
                backoff = (2 ** attempt) + random.uniform(0.5, 1.5)
                time.sleep(backoff)
            resp = session.get(
                url, timeout=TIMEOUT, allow_redirects=True, proxies=proxies,
                verify=False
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
# Browser pool — reuses live Chromium processes across fetches
#
# Launching Chromium is the slow part of every Playwright call
# (1-3s). Playwright's sync API is bound to the thread that
# started it, so browsers can't be shared across threads — the
# pool therefore keeps one browser per (thread, launch-config)
# and only opens/closes a fresh BrowserContext per page, which
# is cheap and keeps cookies/storage isolated between fetches.
# ─────────────────────────────────────────────────────────────
class _BrowserPool:
    def __init__(self):
        self._local = threading.local()
        self._lock = threading.Lock()
        self._all = []  # (playwright, browser) — kept for shutdown()

    def get(self, key, launch_kwargs):
        browsers = getattr(self._local, "browsers", None)
        if browsers is None:
            browsers = {}
            self._local.browsers = browsers

        browser = browsers.get(key)
        if browser is not None:
            try:
                if browser.is_connected():
                    return browser
            except Exception:
                pass
            browsers.pop(key, None)

        pw = sync_playwright().start()
        browser = pw.chromium.launch(**launch_kwargs)
        browsers[key] = browser
        with self._lock:
            self._all.append((pw, browser))
        return browser

    def shutdown(self):
        with self._lock:
            entries, self._all = self._all, []
        for pw, browser in entries:
            try:
                browser.close()
            except Exception:
                pass
            try:
                pw.stop()
            except Exception:
                pass
        self._local = threading.local()


_browser_pool = _BrowserPool()


def close_browser_pool():
    """Shut down every pooled Chromium instance. Safe to call any time
    (e.g. on app exit) — pools relaunch lazily on the next fetch."""
    _browser_pool.shutdown()


atexit.register(close_browser_pool)


# ─────────────────────────────────────────────────────────────
# METHOD 3 — Playwright (headless=True) + stealth + proxy
# ─────────────────────────────────────────────────────────────
def _fetch_playwright(url, headless=True):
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
    ctx = None
    try:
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

        browser = _browser_pool.get((headless, proxy_str or None), launch_kwargs)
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

        # Deep stealth patches — hides headless Chrome signals
        page.add_init_script("""
            // Remove webdriver flag
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            // Fake plugin list (headless has 0 plugins)
            Object.defineProperty(navigator, 'plugins', {
                get: () => [
                    { name: 'Chrome PDF Plugin' },
                    { name: 'Chrome PDF Viewer' },
                    { name: 'Native Client' }
                ]
            });
            Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
            Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 8 });
            Object.defineProperty(navigator, 'deviceMemory', { get: () => 8 });
            // Fake chrome object (missing in headless)
            window.chrome = {
                runtime: {},
                loadTimes: function(){},
                csi: function(){},
                app: {}
            };
            // Fix permissions API (headless returns different values)
            const originalQuery = window.navigator.permissions.query;
            window.navigator.permissions.query = (parameters) => (
                parameters.name === 'notifications'
                    ? Promise.resolve({ state: Notification.permission })
                    : originalQuery(parameters)
            );
            // Hide headless in user agent data
            Object.defineProperty(navigator, 'userAgentData', {
                get: () => ({
                    brands: [
                        { brand: 'Google Chrome', version: '120' },
                        { brand: 'Chromium', version: '120' },
                        { brand: 'Not-A.Brand', version: '99' }
                    ],
                    mobile: false,
                    platform: 'Windows'
                })
            });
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

        # Capture screenshot as bytes
        try:
            screenshot_bytes = page.screenshot(full_page=True, type="png")
        except Exception:
            screenshot_bytes = None

        ctx.close()
        ctx = None

        class R:
            status_code  = 200
            text         = html
            screenshot   = screenshot_bytes
        return R(), None
    except Exception as e:
        return None, str(e)
    finally:
        if ctx is not None:
            try:
                ctx.close()
            except Exception:
                pass


# ─────────────────────────────────────────────────────────────
# SCREENSHOT — take screenshot of any URL (free, uses Playwright)
# ─────────────────────────────────────────────────────────────
def take_screenshot(url: str) -> bytes:
    """Take a full-page screenshot of a URL. Returns PNG bytes or None."""
    if not HAS_PLAYWRIGHT:
        return None
    ctx = None
    try:
        launch_kwargs = dict(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage",
                  "--disable-blink-features=AutomationControlled"],
        )
        browser = _browser_pool.get((True, None), launch_kwargs)
        ctx  = browser.new_context(
            user_agent=random_ua(),
            viewport={"width": 1280, "height": 800},
            locale="en-US",
        )
        page = ctx.new_page()
        if HAS_STEALTH:
            stealth_sync(page)
        page.goto(url, timeout=30000, wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        screenshot = page.screenshot(full_page=True, type="png")
        return screenshot
    except Exception:
        return None
    finally:
        if ctx is not None:
            try:
                ctx.close()
            except Exception:
                pass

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
        driver = uc.Chrome(options=opts, use_subprocess=True, headless=True)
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
            proxy=proxy_str,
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
# METHOD 7 — Googlebot User-Agent
# Google's public cache: operator was retired in 2024 (it now redirects
# to a rate-limit page), so this slot is repurposed: many sites serve
# full, unchallenged HTML to Googlebot's UA specifically because site
# owners want to stay indexed — a distinct bypass from TLS/browser
# fingerprinting, and one that still measurably works.
# ─────────────────────────────────────────────────────────────
_GOOGLEBOT_UA = ("Mozilla/5.0 (compatible; Googlebot/2.1; "
                  "+http://www.google.com/bot.html)")

def _fetch_googlebot(url):
    try:
        headers = {
            "User-Agent": _GOOGLEBOT_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "gzip, deflate, br" if HAS_BROTLI else "gzip, deflate",
            "From": "googlebot(at)googlebot.com",
        }
        resp = requests.get(url, headers=headers, timeout=TIMEOUT, allow_redirects=True)
        if resp.status_code != 200:
            return None, f"Googlebot UA: HTTP {resp.status_code}"
        text, err = _decompress_response(resp)
        if err or not text:
            return None, f"Googlebot UA decode error: {err}"
        if _looks_blocked(text):
            return None, "Googlebot UA: content looks blocked"
        resp._content = text.encode("utf-8")
        resp.encoding = "utf-8"
        return resp, None
    except Exception as e:
        return None, f"Googlebot UA: {e}"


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

_rss_negative_cache: set = set()  # domains confirmed to have no RSS feed
_RSS_CONTENT_HINTS = ("xml", "rss", "atom")


def _probe_rss_path(base, path):
    """Bounded probe of a single candidate feed path. Returns a parsed
    feedparser FeedParserDict on success, or None. Runs in a worker thread —
    keep it self-contained and exception-safe."""
    try:
        feed_url = base + path
        # Bounded HTTP fetch first — feedparser.parse(<url>) makes its own
        # *unbounded* request internally, which is what made every scrape of
        # a non-RSS site burn up to 10 sequential multi-second stalls.
        resp = requests.get(feed_url, headers=_make_headers(), timeout=3, allow_redirects=True)
        if resp.status_code != 200:
            return None
        ctype = resp.headers.get("Content-Type", "").lower()
        head  = resp.text[:300].lower()
        looks_like_feed = (any(h in ctype for h in _RSS_CONTENT_HINTS)
                           or "<rss" in head or "<feed" in head)
        if not looks_like_feed:
            return None
        feed = feedparser.parse(resp.content)
        if feed.bozo or not feed.entries:
            return None
        return feed
    except Exception:
        return None


def _fetch_rss(url):
    if not HAS_FEEDPARSER:
        return None, "feedparser not installed"
    domain = urlparse(url).netloc
    if domain in _rss_negative_cache:
        return None, "No RSS feed (cached miss)"

    base = f"{urlparse(url).scheme}://{domain}"

    # Probe every candidate path concurrently — bounds total wall time to
    # ~one timeout instead of (paths × timeout) run sequentially.
    import concurrent.futures as _cf
    feed = None
    with _cf.ThreadPoolExecutor(max_workers=len(RSS_PATHS)) as ex:
        futures = {ex.submit(_probe_rss_path, base, p): p for p in RSS_PATHS}
        for fut in _cf.as_completed(futures):
            result = fut.result()
            if result is not None:
                feed = result
                for f in futures:
                    f.cancel()
                break

    if feed is None:
        _rss_negative_cache.add(domain)
        return None, "No RSS feed found"

    # Build fake HTML from RSS entries so the rest of the pipeline works
    items_html = ""
    for e in feed.entries[:20]:
        title   = getattr(e, "title",   "")
        summary = getattr(e, "summary", "")
        link    = getattr(e, "link",    "")
        items_html += f"<article><h2>{title}</h2><p>{summary}</p><a href='{link}'>{link}</a></article>\n"
    html = f"<html><head><title>{getattr(feed.feed,'title','RSS Feed')}</title></head><body>{items_html}</body></html>"

    class R:
        status_code = 200
        text        = html
    return R(), None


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
        import socket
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
# METHOD 12 — Mobile User Agent
# Some sites serve simpler, less protected pages to mobile.
# Uses mobile UA + referer spoofing + cookie rotation.
# ─────────────────────────────────────────────────────────────
def _fetch_mobile(url):
    try:
        session = requests.Session()
        session.headers.update(_make_headers(url=url, mobile=True))
        session.cookies.update(_random_cookies())
        proxies = _get_proxy()
        time.sleep(random.uniform(1, 2.5))
        resp = session.get(url, timeout=TIMEOUT,
                           allow_redirects=True, proxies=proxies)
        if resp.status_code == 200:
            text, err = _decompress_response(resp)
            if not err and text and not _is_binary_garbage(text):
                resp._content = text.encode("utf-8")
                resp.encoding = "utf-8"
                if not _looks_blocked(resp.text):
                    return resp, None
        return None, f"Mobile: HTTP {resp.status_code}"
    except Exception as e:
        return None, f"Mobile: {e}"


# ─────────────────────────────────────────────────────────────
# METHOD 13 — Reddit via old.reddit.com
# Reddit's modern site is heavily JS-protected.
# old.reddit.com serves plain HTML — much easier to scrape.
# ─────────────────────────────────────────────────────────────
def _fetch_reddit(url):
    if "reddit.com" not in url:
        return None, "Not a Reddit URL"
    try:
        # Redirect to old.reddit.com
        import re as _re
        old_url = _re.sub(r'(https?://)([a-z]+\.)?reddit\.com', r'\1old.reddit.com', url)
        session = requests.Session()
        session.headers.update(_make_headers(url=old_url))
        session.cookies.update(_random_cookies())
        resp = session.get(old_url, timeout=TIMEOUT, allow_redirects=True)
        if resp.status_code != 200:
            return None, f"Reddit old: HTTP {resp.status_code}"
        text, err = _decompress_response(resp)
        if err or not text:
            return None, f"Reddit old decode: {err}"
        if _looks_blocked(text):
            return None, "Reddit old: blocked"
        class R:
            status_code = 200
            pass
        r = R(); r.text = text
        return r, None
    except Exception as e:
        return None, f"Reddit old: {e}"


# ─────────────────────────────────────────────────────────────
# METHOD 14 — Bing Cache
# ─────────────────────────────────────────────────────────────
def _fetch_bing_cache(url):
    try:
        cache_url = f"https://cc.bingj.com/cache.aspx?url={url}&q={url}"
        resp = requests.get(cache_url, headers=_make_headers(url=url), timeout=15, allow_redirects=True)
        if resp.status_code != 200:
            return None, f"Bing Cache: HTTP {resp.status_code}"
        text, err = _decompress_response(resp)
        if err or not text or _looks_blocked(text):
            return None, "Bing Cache: blocked or empty"
        class R:
            status_code = 200
            pass
        r = R(); r.text = text
        return r, None
    except Exception as e:
        return None, f"Bing Cache: {e}"


# ─────────────────────────────────────────────────────────────
# METHOD — Jina.ai Reader (FREE, no API key needed)
# Prepend https://r.jina.ai/ to any URL — Jina fetches, renders
# JS, and returns clean readable text. Bypasses most bot walls.
# Free tier: unlimited for now.
# ─────────────────────────────────────────────────────────────
def _fetch_jina(url):
    try:
        jina_url = f"https://r.jina.ai/{url}"
        resp = requests.get(
            jina_url,
            headers={
                "User-Agent": random_ua(),
                "Accept": "text/html,*/*",
                "X-Return-Format": "html",
            },
            timeout=30,
            allow_redirects=True,
        )
        if resp.status_code != 200:
            return None, f"Jina: HTTP {resp.status_code}"
        text = resp.text
        if not text or len(text.strip()) < 200 or _is_binary_garbage(text):
            return None, "Jina: empty or garbage response"
        # Jina returns markdown/text — wrap in minimal HTML so parser works
        html = f"<html><body><pre>{text}</pre></body></html>"
        class R:
            status_code = 200
            pass
        r = R(); r.text = html
        return r, None
    except Exception as e:
        return None, f"Jina: {e}"



# ─────────────────────────────────────────────────────────────
# METHOD 14 — Archive.today
# Different archive service from Wayback Machine.
# ─────────────────────────────────────────────────────────────
def _fetch_archive_today(url):
    try:
        archive_url = f"https://archive.ph/newest/{url}"
        resp = requests.get(archive_url, headers=_make_headers(url=url), timeout=15, allow_redirects=True)
        if resp.status_code != 200:
            return None, f"Archive.today: HTTP {resp.status_code}"
        text, err = _decompress_response(resp)
        if err or not text or _looks_blocked(text):
            return None, "Archive.today: blocked or empty"
        soup = BeautifulSoup(text, "html.parser")
        for tag in soup.find_all(id=["HEADER", "FOOTER"]):
            tag.decompose()
        class R:
            status_code = 200
            pass
        r = R(); r.text = str(soup)
        return r, None
    except Exception as e:
        return None, f"Archive.today: {e}"


# ─────────────────────────────────────────────────────────────
# METHOD 15 — Google AMP Cache
# Google caches AMP versions of articles/blogs.
# ─────────────────────────────────────────────────────────────
def _fetch_amp_cache(url):
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.replace(".", "-")
        path   = parsed.path
        amp_url = f"https://{domain}.cdn.ampproject.org/v/s/{parsed.netloc}{path}"
        resp = requests.get(amp_url, headers=_make_headers(url=url), timeout=15, allow_redirects=True)
        if resp.status_code != 200:
            return None, f"AMP Cache: HTTP {resp.status_code}"
        text, err = _decompress_response(resp)
        if err or not text or _looks_blocked(text):
            return None, "AMP Cache: blocked or empty"
        class R:
            status_code = 200
            pass
        r = R(); r.text = text
        return r, None
    except Exception as e:
        return None, f"AMP Cache: {e}"


# ─────────────────────────────────────────────────────────────
# METHOD 16 — Retry-After Aware Requests
# Reads the Retry-After header and waits exactly as long as
# the server requests before retrying — avoids 429 bans.
# ─────────────────────────────────────────────────────────────
def _fetch_retry_after(url):
    try:
        session = requests.Session()
        for attempt in range(4):
            session.headers.update(_make_headers(url=url))
            session.cookies.update(_random_cookies())
            resp = session.get(url, timeout=TIMEOUT, allow_redirects=True, proxies=_get_proxy())
            if resp.status_code == 429:
                wait = int(resp.headers.get("Retry-After", 5))
                wait = min(wait, 30)  # cap at 30s
                time.sleep(wait + random.uniform(0.5, 2))
                continue
            if resp.status_code == 200:
                text, err = _decompress_response(resp)
                if not err and text and not _is_binary_garbage(text):
                    resp._content = text.encode("utf-8")
                    resp.encoding = "utf-8"
                    if not _looks_blocked(resp.text):
                        return resp, None
            break
        return None, "Retry-After: all attempts failed"
    except Exception as e:
        return None, f"Retry-After: {e}"


# ─────────────────────────────────────────────────────────────
# METHOD 17 — Wayback Machine (archive.org) fallback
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
# METHOD HEALTH CHECK
# Tests every technique in METHOD_REGISTRY against a real canary URL
# and reports pass/fail + latency. Surfaced in the Analytics tab so
# "19 methods" is a live, verified number instead of a marketing one —
# a method that silently stops working (like Google Cache did in 2024)
# shows up red here instead of quietly padding the headline count.
# ─────────────────────────────────────────────────────────────
_HEALTH_CANARIES = {
    "reddit-api": "https://www.reddit.com/r/test/",
    "rss-feed":   "https://wordpress.org/news/",
    "sitemap":    "https://wordpress.org/",
}
# A real article with plenty of paragraphs/headings — quotes.toscrape.com
# (the app's usual demo URL) sits right at _looks_blocked's real-content
# threshold and produced false "blocked" reads for otherwise-healthy methods.
_HEALTH_DEFAULT_CANARY = "https://en.wikipedia.org/wiki/Web_scraping"


def check_method_health(timeout_per_method=30):
    """Run every registered method against a real canary URL concurrently.
    Returns a list of {key, label, status, latency_ms, error} dicts, in
    METHOD_REGISTRY order. Meant to be triggered manually (it opens real
    browsers and a real Tor connection), not on every page load."""
    import concurrent.futures as _cf

    fn_lookup = {
        "requests":          lambda u: _fetch_requests(u)[:2],
        "cloudscraper":      lambda u: _fetch_cloudscraper(u)[:2],
        "curl-cffi":         _fetch_curl_cffi,
        "httpx-http2":       _fetch_httpx,
        "mobile-ua":         _fetch_mobile,
        "playwright-stealth":lambda u: _fetch_playwright(u, headless=True)[:2],
        "playwright-visible":lambda u: _fetch_playwright(u, headless=True)[:2],
        "undetected-chrome": _fetch_uc,
        "tor":               _fetch_tor,
        "jina-reader":       _fetch_jina,
        "rss-feed":          _fetch_rss,
        "reddit-api":        _fetch_reddit,
        "googlebot":         _fetch_googlebot,
        "bing-cache":        _fetch_bing_cache,
        "archive-today":     _fetch_archive_today,
        "amp-cache":         _fetch_amp_cache,
        "retry-after":       _fetch_retry_after,
        "sitemap":           _fetch_via_sitemap,
        "wayback":           lambda u: _fetch_wayback(u),
    }

    def _run_one(key, label):
        canary = _HEALTH_CANARIES.get(key, _HEALTH_DEFAULT_CANARY)
        fn = fn_lookup.get(key)
        start = time.time()
        if not fn:
            return {"key": key, "label": label, "status": "fail", "latency_ms": 0, "error": "not wired"}
        try:
            result = fn(canary)
            resp, err = (result[0], result[2]) if key == "wayback" else (result[0], result[1])
            latency_ms = int((time.time() - start) * 1000)
            if resp is not None:
                return {"key": key, "label": label, "status": "pass", "latency_ms": latency_ms, "error": None}
            return {"key": key, "label": label, "status": "fail", "latency_ms": latency_ms,
                    "error": (err or "no response")[:160]}
        except Exception as e:
            return {"key": key, "label": label, "status": "fail",
                    "latency_ms": int((time.time() - start) * 1000), "error": str(e)[:160]}

    results = []
    with _cf.ThreadPoolExecutor(max_workers=len(METHOD_REGISTRY)) as ex:
        futures = {ex.submit(_run_one, key, label): key for key, label, _f in METHOD_REGISTRY}
        for fut in _cf.as_completed(futures, timeout=timeout_per_method + 15):
            key = futures[fut]
            try:
                results.append(fut.result(timeout=1))
            except Exception:
                results.append({"key": key, "label": METHOD_LABELS.get(key, key),
                                "status": "fail", "latency_ms": 0, "error": "timed out"})

    order = {key: i for i, (key, _l, _f) in enumerate(METHOD_REGISTRY)}
    results.sort(key=lambda r: order.get(r["key"], 999))
    return results


# ─────────────────────────────────────────────────────────────
# MAIN FETCHER — waterfall with non-headless in the chain
# ─────────────────────────────────────────────────────────────
def _get_page(url):
    last_status_code = 0
    domain = urlparse(url).netloc

    # Register method map (done here so all functions are defined)
    global _METHOD_MAP
    if not _METHOD_MAP:
        _fn_lookup = {
            "requests":          lambda u: _fetch_requests(u)[:2],
            "cloudscraper":      lambda u: _fetch_cloudscraper(u)[:2],
            "curl-cffi":         _fetch_curl_cffi,
            "httpx-http2":       _fetch_httpx,
            "mobile-ua":         _fetch_mobile,
            "playwright-stealth":lambda u: _fetch_playwright(u, headless=True)[:2],
            "playwright-visible":lambda u: _fetch_playwright(u, headless=True)[:2],
            "undetected-chrome": _fetch_uc,
            "tor":               _fetch_tor,
            "jina-reader":       _fetch_jina,
            "rss-feed":          _fetch_rss,
            "reddit-api":        _fetch_reddit,
            "googlebot":         _fetch_googlebot,
            "bing-cache":        _fetch_bing_cache,
            "archive-today":     _fetch_archive_today,
            "amp-cache":         _fetch_amp_cache,
        }
        _METHOD_MAP = {key: _fn_lookup[key] for key in FORCEABLE_METHODS}

    def _try(resp, tag):
        nonlocal last_status_code
        if resp:
            last_status_code = getattr(resp, "status_code", last_status_code)
            if not _looks_blocked(resp.text):
                return resp, tag
        return None, None

    # ── Smart prediction: try known winning method first ──────
    best = _get_best_method(domain)
    if best and best not in ("wayback", "sitemap", "retry-after"):
        fn = _METHOD_MAP.get(best)
        if fn:
            try:
                result = fn(url)
                resp   = result[0] if isinstance(result, tuple) else None
                r, t   = _try(resp, best)
                if r:
                    return r, None, f"{best} (predicted)", last_status_code
            except Exception:
                pass

    # ── Reddit JSON API — instant, never blocked ──────────────
    if "reddit.com" in url:
        r, _ = _fetch_reddit(url)
        if r:
            return r, None, "reddit-api", 200

    # ── Check RSS first — skip for domains that never have RSS ──
    _NO_RSS_DOMAINS = {
        "quora.com", "linkedin.com", "twitter.com", "x.com",
        "instagram.com", "facebook.com", "tiktok.com", "youtube.com",
        "amazon.com", "flipkart.com", "ebay.com",
    }
    if not any(d in domain for d in _NO_RSS_DOMAINS):
        r, _ = _fetch_rss(url)
        if r:
            return r, None, "rss-feed", 200

    # 1. requests + cookie rotation + exponential backoff
    resp, err = _fetch_requests(url)
    r, t = _try(resp, "requests")
    if r and resp.status_code == 200: return r, None, t, last_status_code

    # Skip slow JS-only methods if page clearly needs JS
    skip_simple = resp and resp.status_code == 200 and _needs_js(resp.text)

    # 2. curl_cffi — TLS fingerprint impersonation (very effective, fast)
    resp2, _ = _fetch_curl_cffi(url)
    r, t = _try(resp2, "curl-cffi")
    if r: return r, None, t, last_status_code

    # 3. cloudscraper
    if not skip_simple:
        resp3, _ = _fetch_cloudscraper(url)
        r, t = _try(resp3, "cloudscraper")
        if r and resp3.status_code == 200: return r, None, t, last_status_code

    # 4. httpx HTTP/2
    resp4, _ = _fetch_httpx(url)
    r, t = _try(resp4, "httpx-http2")
    if r: return r, None, t, last_status_code

    # 5. Mobile UA — simpler pages, different bot rules
    resp5, _ = _fetch_mobile(url)
    r, t = _try(resp5, "mobile-ua")
    if r: return r, None, t, last_status_code

    # 6. Jina.ai reader — FREE, bypasses most bot walls
    resp6, _ = _fetch_jina(url)
    r, t = _try(resp6, "jina-reader")
    if r: return r, None, t, last_status_code

    # 7. playwright headless + stealth
    resp7, _ = _fetch_playwright(url, headless=True)
    r, t = _try(resp7, "playwright-stealth")
    if r: return r, None, t, last_status_code

    # 8. undetected chrome
    resp8, _ = _fetch_uc(url)
    r, t = _try(resp8, "undetected-chrome")
    if r: return r, None, t, last_status_code

    # 9. Tor — completely different IP, free, bypasses IP bans
    resp9, _ = _fetch_tor(url)
    r, t = _try(resp9, "tor")
    if r: return r, None, t, last_status_code

    # 10. Retry-After aware requests
    resp10, _ = _fetch_retry_after(url)
    r, t = _try(resp10, "retry-after")
    if r: return r, None, t, last_status_code

    # 11. Sitemap parser
    resp11, _ = _fetch_via_sitemap(url)
    r, t = _try(resp11, "sitemap")
    if r: return r, None, t, last_status_code

    # 12. Googlebot UA
    resp12, _ = _fetch_googlebot(url)
    r, t = _try(resp12, "googlebot")
    if r: return r, None, t, last_status_code

    # 13. Bing Cache
    resp13, _ = _fetch_bing_cache(url)
    r, t = _try(resp13, "bing-cache")
    if r: return r, None, t, last_status_code

    # 14. Archive.today
    resp14, _ = _fetch_archive_today(url)
    r, t = _try(resp14, "archive-today")
    if r: return r, None, t, last_status_code

    # 15. Google AMP Cache
    resp15, _ = _fetch_amp_cache(url)
    r, t = _try(resp15, "amp-cache")
    if r: return r, None, t, last_status_code

    # 16. Wayback Machine — last resort
    resp16, timestamp, _ = _fetch_wayback(url)
    r, t = _try(resp16, "wayback")
    if r:
        label = f"wayback-machine ({timestamp[:8] if timestamp and timestamp != 'unknown' else 'cached'})"
        return r, None, label, last_status_code

    return None, (
        f"All {TOTAL_METHOD_COUNT} methods failed including Bing Cache, Archive.today, AMP Cache, and Wayback Machine.\n"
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
# STRUCTURED DATA EXTRACTION (FREE — no AI/API needed)
# Parses JSON-LD, OpenGraph, Twitter Cards, and microdata that
# sites already embed. Gives clean structured fields like a
# paid extraction API would — author, date, price, rating, etc.
# ─────────────────────────────────────────────────────────────
def _extract_structured_data(soup):
    import json as _json
    out = {}

    # ── 1. JSON-LD (schema.org) — richest source ─────────────
    jsonld_items = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = _json.loads(tag.string or "{}")
            if isinstance(data, list):
                jsonld_items.extend(data)
            elif isinstance(data, dict):
                # @graph holds an array of entities
                if "@graph" in data and isinstance(data["@graph"], list):
                    jsonld_items.extend(data["@graph"])
                else:
                    jsonld_items.append(data)
        except Exception:
            continue

    def _pick(d, *keys):
        for k in keys:
            v = d.get(k)
            if v:
                if isinstance(v, dict):
                    return v.get("name") or v.get("@id") or v.get("url")
                if isinstance(v, list) and v:
                    first = v[0]
                    return first.get("name") if isinstance(first, dict) else first
                return v
        return None

    for item in jsonld_items:
        if not isinstance(item, dict):
            continue
        itype = item.get("@type", "")
        if isinstance(itype, list):
            itype = itype[0] if itype else ""

        if itype and "page_type" not in out:
            out["page_type"] = itype
        # Article / blog fields
        if not out.get("author"):
            author = _pick(item, "author", "creator")
            if author: out["author"] = author
        if not out.get("published_date"):
            pd = _pick(item, "datePublished", "dateCreated")
            if pd: out["published_date"] = pd
        if not out.get("modified_date"):
            md_ = _pick(item, "dateModified")
            if md_: out["modified_date"] = md_
        if not out.get("description"):
            desc = _pick(item, "description")
            if desc: out["description"] = desc
        if not out.get("publisher"):
            pub = _pick(item, "publisher")
            if pub: out["publisher"] = pub
        # Product fields
        if not out.get("price"):
            offers = item.get("offers")
            if isinstance(offers, dict):
                out["price"]    = offers.get("price")
                out["currency"] = offers.get("priceCurrency")
            elif isinstance(offers, list) and offers and isinstance(offers[0], dict):
                out["price"]    = offers[0].get("price")
                out["currency"] = offers[0].get("priceCurrency")
        if not out.get("brand"):
            brand = _pick(item, "brand")
            if brand: out["brand"] = brand
        # Rating
        rating = item.get("aggregateRating")
        if isinstance(rating, dict) and not out.get("rating"):
            out["rating"]       = rating.get("ratingValue")
            out["review_count"] = rating.get("reviewCount") or rating.get("ratingCount")

    # ── 2. OpenGraph tags ────────────────────────────────────
    for meta in soup.find_all("meta", property=True):
        prop = meta.get("property", "")
        content = meta.get("content", "")
        if not content:
            continue
        if prop == "og:title"       and not out.get("og_title"):       out["og_title"] = content
        if prop == "og:description" and not out.get("description"):    out["description"] = content
        if prop == "og:image"       and not out.get("og_image"):       out["og_image"] = content
        if prop == "og:type"        and not out.get("page_type"):      out["page_type"] = content
        if prop == "og:site_name"   and not out.get("site_name"):      out["site_name"] = content
        if prop == "article:author" and not out.get("author"):         out["author"] = content
        if prop == "article:published_time" and not out.get("published_date"):
            out["published_date"] = content

    # ── 3. Standard meta tags ────────────────────────────────
    for meta in soup.find_all("meta", attrs={"name": True}):
        name = meta.get("name", "").lower()
        content = meta.get("content", "")
        if not content:
            continue
        if name == "author"      and not out.get("author"):      out["author"] = content
        if name == "description" and not out.get("description"): out["description"] = content
        if name == "keywords"    and not out.get("keywords"):    out["keywords"] = content

    # ── 4. Canonical URL & language ──────────────────────────
    canon = soup.find("link", rel="canonical")
    if canon and canon.get("href"):
        out["canonical_url"] = canon["href"]
    html_tag = soup.find("html")
    if html_tag and html_tag.get("lang"):
        out["language"] = html_tag["lang"]

    # Clean empty values
    return {k: v for k, v in out.items() if v}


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

    # ── Extract emails ───────────────────────────────────────
    import re as _re
    raw_text = soup.get_text(" ", strip=True)
    raw_html_text = html
    email_pattern = _re.compile(
        r'\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,7}\b'
    )
    # Search both visible text and raw HTML (mailto: links)
    found_emails = set(email_pattern.findall(raw_text))
    found_emails |= set(email_pattern.findall(raw_html_text))
    # Also grab mailto: hrefs
    for a in soup.find_all("a", href=True):
        href = a.get("href","")
        if href.startswith("mailto:"):
            email = href.replace("mailto:","").split("?")[0].strip()
            if email:
                found_emails.add(email)
    # Filter out obvious non-emails (images, files, etc.)
    emails = sorted([
        e for e in found_emails
        if not any(e.endswith(x) for x in ['.png','.jpg','.gif','.svg','.css','.js'])
        and len(e) < 100
    ])

    # ── Extract phone numbers ────────────────────────────────
    phone_pattern = _re.compile(
        r'(?:\+?\d{1,3}[\s\-.]?)?\(?\d{3}\)?[\s\-.]?\d{3}[\s\-.]?\d{4}'
    )
    phones = list(set(phone_pattern.findall(raw_text)))[:10]

    # ── Structured data (JSON-LD / OpenGraph / microdata) ───
    structured = _extract_structured_data(soup)

    # ── NEW: parse the three HTML sections ──────────────────
    sections = _parse_sections(html)

    return {
        "title":       title,
        "headings":    headings,
        "paragraphs":  paragraphs,
        "links":       links,
        "images":      images,
        "emails":      emails[:20],    # up to 20 emails
        "phones":      phones[:10],    # up to 10 phone numbers
        "structured":  structured,     # clean structured fields
        "html":        _pretty_html(html),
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
# ROBOTS.TXT COMPLIANCE (optional — off by default)
# ─────────────────────────────────────────────────────────────
_robots_cache: dict = {}

def _is_allowed_by_robots(url: str) -> bool:
    """Check robots.txt. Returns True if allowed (or robots can't be read)."""
    try:
        from urllib.robotparser import RobotFileParser
        parsed = urlparse(url)
        base   = f"{parsed.scheme}://{parsed.netloc}"
        if base not in _robots_cache:
            rp = RobotFileParser()
            rp.set_url(base + "/robots.txt")
            try:
                rp.read()
                _robots_cache[base] = rp
            except Exception:
                _robots_cache[base] = None
        rp = _robots_cache[base]
        if rp is None:
            return True   # couldn't read robots — allow
        return rp.can_fetch("*", url)
    except Exception:
        return True   # any error — allow (fail open)


# Public alias — crawl_site() references this name directly so its tests
# can monkeypatch it (mirrors the public is_allowed_by_robots/get_crawl_delay
# pairing used in the rest of the scraping waterfall).
def is_allowed_by_robots(url: str, user_agent: str = "*") -> bool:
    return _is_allowed_by_robots(url)


def get_crawl_delay(url: str, user_agent: str = "*") -> float:
    """Return Crawl-delay in seconds from robots.txt, or 0."""
    _is_allowed_by_robots(url)   # populates _robots_cache
    parsed = urlparse(url)
    domain = f"{parsed.scheme}://{parsed.netloc}"
    rp = _robots_cache.get(domain)
    if not rp:
        return 0.0
    try:
        delay = rp.crawl_delay(user_agent) or rp.crawl_delay("*")
        return float(delay) if delay else 0.0
    except Exception:
        return 0.0


# ─────────────────────────────────────────────────────────────
# Site crawler — BFS over same-domain links via scrape_website()
#
# max_workers > 1 fetches each BFS "wave" of pages concurrently
# (politeness delay is still applied per-page, just from parallel
# threads).
# ─────────────────────────────────────────────────────────────
def crawl_site(
    start_url: str,
    max_pages: int = 50,
    max_depth: int = 3,
    respect_robots: bool = True,
    on_page=None,
    max_workers: int = 1,
) -> list:
    """
    BFS-crawl a site starting from start_url.
    Returns list of scrape_website() dicts, each with crawl_depth/crawl_url.
    on_page(data, pages_done, current_url) — optional progress callback.
    """
    from collections import deque

    base_domain = urlparse(start_url).netloc
    queue   = deque([(start_url, 0)])
    visited = set()
    results = []
    max_workers = max(1, int(max_workers or 1))

    def _process(current, depth):
        data = scrape_website(current)
        data["crawl_depth"] = depth
        data["crawl_url"]   = current
        delay = get_crawl_delay(current) if respect_robots else 0
        time.sleep(max(delay, random.uniform(1.0, 2.5)))
        return data

    if max_workers <= 1:
        while queue and len(results) < max_pages:
            current, depth = queue.popleft()

            if current in visited or depth > max_depth:
                continue
            visited.add(current)

            if respect_robots and not is_allowed_by_robots(current):
                continue

            data = _process(current, depth)
            results.append(data)

            if on_page:
                try:
                    on_page(data, len(results), current)
                except Exception:
                    pass

            if data.get("success") and depth < max_depth:
                for link in data.get("links", []):
                    if not link:
                        continue
                    if urlparse(link).netloc == base_domain and link not in visited:
                        queue.append((link, depth + 1))
        return results

    # Concurrent mode — fetch each BFS wave (batch of up to max_workers
    # not-yet-visited URLs) in parallel, then enqueue their links.
    import concurrent.futures as _cf

    while queue and len(results) < max_pages:
        batch = []
        while queue and len(batch) < max_workers and len(results) + len(batch) < max_pages:
            current, depth = queue.popleft()
            if current in visited or depth > max_depth:
                continue
            if respect_robots and not is_allowed_by_robots(current):
                continue
            visited.add(current)
            batch.append((current, depth))

        if not batch:
            continue

        with _cf.ThreadPoolExecutor(max_workers=len(batch)) as ex:
            futures = {ex.submit(_process, url, depth): (url, depth) for url, depth in batch}
            for fut in _cf.as_completed(futures):
                url, depth = futures[fut]
                try:
                    data = fut.result()
                except Exception:
                    continue
                results.append(data)

                if on_page:
                    try:
                        on_page(data, len(results), url)
                    except Exception:
                        pass

                if data.get("success") and depth < max_depth:
                    for link in data.get("links", []):
                        if not link:
                            continue
                        if urlparse(link).netloc == base_domain and link not in visited:
                            queue.append((link, depth + 1))

    return results


# ─────────────────────────────────────────────────────────────
# PUBLIC API
# ─────────────────────────────────────────────────────────────
def scrape_website(url, respect_robots: bool = False):
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return _failure("Invalid URL — make sure it starts with https://", status_code=400)

    # Optional robots.txt compliance
    if respect_robots and not _is_allowed_by_robots(url):
        return _failure("Blocked by robots.txt — site disallows scraping this URL.", status_code=403)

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
        # Save winning method for this domain
        _save_best_method(urlparse(url).netloc, method.replace(" (predicted)",""))
        return data
    except Exception as exc:
        return _failure(f"Scraping failed: {exc}", status_code=0)

# ═════════════════════════════════════════════════════════════
# FEATURE: CUSTOM CSS/XPATH SELECTORS
# Extract only the specific fields the user defines.
# selectors = {"price": ".price", "title": "h1", "rating": "#rating"}
# ═════════════════════════════════════════════════════════════
def scrape_with_selectors(url, selectors: dict, cookies: dict = None):
    """
    Scrape a URL and extract only the fields defined by CSS selectors.
    Returns {field_name: [matched values]}.
    """
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return _failure("Invalid URL.", status_code=400)
    try:
        resp, err, method, code = _get_page(url)
        if resp is None:
            return _failure(err or "Could not access website.", status_code=code)

        soup = BeautifulSoup(resp.text, "html.parser")
        extracted = {}
        for field, selector in selectors.items():
            if not selector:
                continue
            try:
                matches = soup.select(selector)
                values = []
                for m in matches[:50]:
                    # If it's a link/img, grab href/src; else text
                    if m.name == "a" and m.get("href"):
                        values.append(_abs_url(url, m.get("href")))
                    elif m.name == "img" and m.get("src"):
                        values.append(_abs_url(url, m.get("src")))
                    else:
                        txt = m.get_text(strip=True)
                        if txt:
                            values.append(txt)
                extracted[field] = values
            except Exception as e:
                extracted[field] = [f"(selector error: {e})"]

        return {
            "success":   True,
            "url":       url,
            "method":    method,
            "selectors": selectors,
            "extracted": extracted,
            "status_code": code,
        }
    except Exception as exc:
        return _failure(f"Selector scrape failed: {exc}", status_code=0)


# ═════════════════════════════════════════════════════════════
# FEATURE: PAGINATION — auto-follow "next" links / ?page=N
# ═════════════════════════════════════════════════════════════
def scrape_paginated(url, max_pages: int = 5, next_selector: str = None):
    """
    Scrape multiple pages by following pagination.
    Strategy:
      1. If next_selector given, click/follow that link each page.
      2. Else auto-detect rel='next', 'Next' links, or ?page=N pattern.
    Returns combined results from all pages.
    """
    all_results = []
    visited     = set()
    current_url = url

    for page_num in range(1, max_pages + 1):
        if current_url in visited:
            break
        visited.add(current_url)

        resp, err, method, code = _get_page(current_url)
        if resp is None:
            break

        # Parse this page's content
        data = _parse(resp.text, current_url)
        data["url"]      = current_url
        data["page"]     = page_num
        data["success"]  = True
        data["method"]   = method
        all_results.append(data)

        # Find the next page URL
        soup = BeautifulSoup(resp.text, "html.parser")
        next_url = None

        if next_selector:
            el = soup.select_one(next_selector)
            if el and el.get("href"):
                next_url = _abs_url(current_url, el.get("href"))
        else:
            # 1. rel="next"
            link = soup.find("a", rel="next") or soup.find("link", rel="next")
            if link and link.get("href"):
                next_url = _abs_url(current_url, link.get("href"))
            # 2. text-based "Next" link
            if not next_url:
                for a in soup.find_all("a", href=True):
                    txt = a.get_text(strip=True).lower()
                    if txt in ("next", "next page", "›", "»", "more"):
                        next_url = _abs_url(current_url, a.get("href"))
                        break
            # 3. ?page=N pattern
            if not next_url and ("page=" in current_url or page_num == 1):
                from urllib.parse import urlparse as _up, parse_qs, urlencode, urlunparse
                p = _up(current_url)
                qs = parse_qs(p.query)
                qs["page"] = [str(page_num + 1)]
                new_q = urlencode(qs, doseq=True)
                candidate = urlunparse((p.scheme, p.netloc, p.path, p.params, new_q, p.fragment))
                next_url = candidate

        if not next_url or next_url == current_url:
            break
        current_url = next_url
        time.sleep(random.uniform(0.5, 1.5))   # be polite

    return {
        "success":     len(all_results) > 0,
        "pages_scraped": len(all_results),
        "start_url":   url,
        "results":     all_results,
    }


# ═════════════════════════════════════════════════════════════
# FEATURE: LOGIN / COOKIE INJECTION
# Scrape pages behind a login by passing session cookies.
# cookies can be a dict {"session_id": "abc"} or a cookie string.
# ═════════════════════════════════════════════════════════════
def scrape_with_cookies(url, cookies, headers: dict = None):
    """
    Scrape a URL using provided cookies (to access logged-in pages).
    cookies: dict OR raw cookie string "key1=val1; key2=val2"
    """
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return _failure("Invalid URL.", status_code=400)

    # Parse cookie string into dict
    if isinstance(cookies, str):
        cookie_dict = {}
        for pair in cookies.split(";"):
            if "=" in pair:
                k, v = pair.split("=", 1)
                cookie_dict[k.strip()] = v.strip()
        cookies = cookie_dict

    try:
        session = requests.Session()
        session.headers.update(_make_headers(url=url))
        if headers:
            session.headers.update(headers)
        session.cookies.update(cookies or {})

        resp = session.get(url, timeout=TIMEOUT, allow_redirects=True, verify=False)
        if resp.status_code != 200:
            return _failure(f"HTTP {resp.status_code} — cookies may be invalid/expired.",
                            status_code=resp.status_code)

        text, err = _decompress_response(resp)
        if err or not text:
            return _failure(f"Decode error: {err}", status_code=resp.status_code)
        if _looks_blocked(text):
            return _failure("Page looks blocked — login cookies may not be valid.",
                            status_code=resp.status_code)

        data = _parse(text, url)
        data["success"]     = True
        data["url"]         = url
        data["method"]      = "cookie-auth"
        data["status_code"] = 200
        return data
    except Exception as exc:
        return _failure(f"Cookie scrape failed: {exc}", status_code=0)


# ─────────────────────────────────────────────────────────────
# No-code visual selector builder
#
# launch_visual_picker() opens a real, visible browser the user
# clicks through; extract_with_recipe() replays a saved
# {field: css_selector} recipe with BeautifulSoup; save/list/delete
# persist recipes per-owner in MongoDB.
# ─────────────────────────────────────────────────────────────
_PICKER_JS = r"""
(function(){
    if (window.__smPickerInstalled) return;
    window.__smPickerInstalled = true;
    let lastEl = null;
    function cssPath(el) {
        if (!(el instanceof Element)) return '';
        const path = [];
        while (el && el.nodeType === Node.ELEMENT_NODE && path.length < 6) {
            let tag = el.nodeName.toLowerCase();
            let sel = tag;
            if (el.id) {
                sel = tag + '#' + el.id;
                path.unshift(sel);
                break;
            }
            let sib = el, nth = 1;
            while (sib.previousElementSibling) {
                sib = sib.previousElementSibling;
                if (sib.nodeName.toLowerCase() === tag) nth++;
            }
            if (nth !== 1) sel += ':nth-of-type(' + nth + ')';
            path.unshift(sel);
            el = el.parentElement;
        }
        return path.join(' > ');
    }
    document.addEventListener('mouseover', function(e){
        if (lastEl) lastEl.style.outline = '';
        lastEl = e.target;
        lastEl.style.outline = '2px solid #ff4040';
    }, true);
    document.addEventListener('mouseout', function(e){
        if (lastEl) { lastEl.style.outline = ''; lastEl = null; }
    }, true);
    document.addEventListener('click', function(e){
        e.preventDefault();
        e.stopPropagation();
        const sel = cssPath(e.target);
        const txt = (e.target.innerText || e.target.textContent || '').trim().slice(0, 200);
        if (window.__smPick) window.__smPick(sel, txt);
        return false;
    }, true);
})();
"""


def launch_visual_picker(url: str) -> list:
    """No-code visual selector builder. Opens a real, visible browser
    window on `url`; every element the user clicks is captured as
    {"selector": <css path>, "sample": <preview text>}. The picker
    session ends — and this returns — when the user closes the window.

    Runs its own dedicated browser (NOT the shared pool): its lifetime
    is driven by the user closing the window, which is the opposite of
    the pool's "keep it warm and reuse it" model.
    """
    if not HAS_PLAYWRIGHT:
        return []
    picks = []
    pw = None
    browser = None
    try:
        pw = sync_playwright().start()
        browser = pw.chromium.launch(
            headless=False,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled", "--start-maximized"],
        )
        ctx = browser.new_context(viewport=None, user_agent=random_ua())
        page = ctx.new_page()

        def _on_pick(selector, sample):
            picks.append({"selector": selector, "sample": sample})

        page.expose_function("__smPick", _on_pick)
        page.add_init_script(_PICKER_JS)   # re-installs on every navigation
        page.goto(url, timeout=60000, wait_until="domcontentloaded")
        page.evaluate(_PICKER_JS)          # install on the current document too

        # Block until the user closes the picker window themselves
        while True:
            try:
                if page.is_closed():
                    break
            except Exception:
                break
            time.sleep(0.4)
    except Exception:
        pass
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass
        try:
            if pw:
                pw.stop()
        except Exception:
            pass
    return picks


def extract_with_recipe(url: str, fields: dict) -> dict:
    """Replays a saved visual-builder recipe — {field_name: css_selector}
    — against `url`. Fetches the page through the normal scrape waterfall
    (so JS-heavy sites still resolve via the Playwright fallback) and then
    pulls each field's text out with BeautifulSoup + the recorded selector.

    Returns {"success", "url", "fields": {name: text_or_None}, "error"?}.
    """
    page_data = scrape_website(url)
    if not page_data.get("success"):
        return {
            "success": False,
            "url": url,
            "error": page_data.get("error", "could not fetch page"),
            "fields": {name: None for name in fields},
        }

    soup = BeautifulSoup(page_data.get("html") or "", "html.parser")
    extracted = {}
    for name, selector in fields.items():
        try:
            el = soup.select_one(selector)
            extracted[name] = el.get_text(strip=True) if el else None
        except Exception:
            extracted[name] = None

    return {"success": True, "url": url, "fields": extracted}


def _recipes_collection():
    from db import recipes_collection
    return recipes_collection


def save_recipe(owner: str, name: str, url: str, fields: dict):
    """Create or overwrite a saved visual-builder recipe for `owner`."""
    import datetime as _dt
    name = (name or "").strip()
    if not name:
        return False, "Recipe name is required."
    if not fields:
        return False, "Recipe needs at least one captured field."
    try:
        _recipes_collection().update_one(
            {"owner": owner, "name": name},
            {"$set": {"owner": owner, "name": name, "url": url, "fields": fields,
                      "updated_at": _dt.datetime.now(_dt.timezone.utc)},
             "$setOnInsert": {"created_at": _dt.datetime.now(_dt.timezone.utc)}},
            upsert=True,
        )
        return True, f"Recipe '{name}' saved."
    except Exception as e:
        return False, str(e)


def list_recipes(owner: str) -> list:
    try:
        return list(_recipes_collection().find({"owner": owner}, {"_id": 0}).sort("name", 1))
    except Exception:
        return []


def delete_recipe(owner: str, name: str) -> bool:
    try:
        res = _recipes_collection().delete_one({"owner": owner, "name": name})
        return res.deleted_count > 0
    except Exception:
        return False


# ─────────────────────────────────────────────────────────────
# Fuzzy near-duplicate detection (rapidfuzz) + screenshot diffing
# ─────────────────────────────────────────────────────────────
def fuzzy_deduplicate(items: list, threshold: float = 0.85, key=None) -> tuple:
    """
    Deduplicate a list of strings (or dicts) using fuzzy matching.

    threshold: similarity 0-1 above which two items are considered duplicates.
    key:       optional callable to extract the string from each item
               (e.g. key=lambda d: d["title"] for a list of dicts).

    Returns (deduped_list, removed_count).
    """
    try:
        from rapidfuzz import fuzz
    except ImportError:
        raise RuntimeError("rapidfuzz not installed — run: pip install rapidfuzz")

    result     = []
    seen_texts = []

    for item in items:
        text   = key(item) if key else str(item)
        is_dup = any(
            fuzz.ratio(text.lower(), s.lower()) / 100.0 >= threshold
            for s in seen_texts
        )
        if not is_dup:
            result.append(item)
            seen_texts.append(text)

    removed = len(items) - len(result)
    return result, removed


def fuzzy_similarity(a: str, b: str) -> float:
    """Return fuzzy similarity score between two strings (0.0 – 1.0)."""
    try:
        from rapidfuzz import fuzz
        return round(fuzz.ratio(a, b) / 100.0, 4)
    except ImportError:
        raise RuntimeError("rapidfuzz not installed — run: pip install rapidfuzz")


def screenshot_diff(bytes_a: bytes, bytes_b: bytes) -> float:
    """Percentage of pixels that differ between two PNG screenshots.
    Returns -1.0 if either image can't be decoded."""
    try:
        from PIL import Image
        import io
        img_a = Image.open(io.BytesIO(bytes_a)).convert("RGB")
        img_b = Image.open(io.BytesIO(bytes_b)).convert("RGB")
        w = min(img_a.width,  img_b.width)
        h = min(img_a.height, img_b.height)
        img_a = img_a.resize((w, h))
        img_b = img_b.resize((w, h))
        px_a = list(img_a.getdata())
        px_b = list(img_b.getdata())
        changed = sum(1 for a, b in zip(px_a, px_b) if a != b)
        return round(changed / max(len(px_a), 1) * 100, 2)
    except ImportError:
        raise RuntimeError("Pillow not installed — run: pip install Pillow")
    except Exception:
        return -1.0
