"""
Tests for scraper.crawl_site — both the original sequential BFS path and the
concurrent "wave" mode added via the new max_workers parameter.

scrape_website / get_crawl_delay / is_allowed_by_robots / time.sleep are all
monkeypatched so tests run instantly and never touch the network.
"""
import threading
import time as _time_module

import pytest

import scraper

# scraper.py does `import time`, so scraper.time IS the real stdlib `time`
# module — patching scraper.time.sleep patches it globally. Capture the real
# sleep now, before the autouse fixture below replaces it with a no-op.
_REAL_SLEEP = _time_module.sleep


# A tiny fake site graph, all on the same domain:
#   start -> a, b
#   a     -> c
#   b     -> c
#   c     -> (dead end)
SITE = {
    "https://example.com/start": ["https://example.com/a", "https://example.com/b"],
    "https://example.com/a": ["https://example.com/c"],
    "https://example.com/b": ["https://example.com/c"],
    "https://example.com/c": [],
}


def _fake_scrape(url):
    return {"success": True, "links": SITE.get(url, []), "title": url}


@pytest.fixture(autouse=True)
def _patch_crawl_internals(monkeypatch):
    monkeypatch.setattr(scraper, "scrape_website", _fake_scrape)
    monkeypatch.setattr(scraper, "get_crawl_delay", lambda url, user_agent="*": 0)
    monkeypatch.setattr(scraper, "is_allowed_by_robots", lambda url, user_agent="*": True)
    # Replace the politeness sleep with a no-op so tests run instantly
    monkeypatch.setattr(scraper.time, "sleep", lambda *a, **kw: None)
    monkeypatch.setattr(scraper.random, "uniform", lambda a, b: 0)


def test_sequential_bfs_visits_each_page_once():
    pages = scraper.crawl_site("https://example.com/start", max_pages=10, max_depth=3)

    urls = [p["crawl_url"] for p in pages]
    assert urls[0] == "https://example.com/start"
    assert len(urls) == len(set(urls)), "every page should be visited at most once"
    assert set(urls) == {
        "https://example.com/start", "https://example.com/a",
        "https://example.com/b", "https://example.com/c",
    }


def test_sequential_bfs_respects_max_pages():
    pages = scraper.crawl_site("https://example.com/start", max_pages=2, max_depth=3)
    assert len(pages) == 2
    assert pages[0]["crawl_url"] == "https://example.com/start"


def test_sequential_bfs_respects_max_depth():
    # depth 0 = start only; links from it would be depth 1, never enqueued
    pages = scraper.crawl_site("https://example.com/start", max_pages=10, max_depth=0)
    assert [p["crawl_url"] for p in pages] == ["https://example.com/start"]


def test_concurrent_mode_visits_same_page_set_without_duplicates():
    pages = scraper.crawl_site(
        "https://example.com/start", max_pages=10, max_depth=3, max_workers=3
    )
    urls = [p["crawl_url"] for p in pages]
    assert len(urls) == len(set(urls)), "concurrent crawl must not double-visit a page"
    assert set(urls) == {
        "https://example.com/start", "https://example.com/a",
        "https://example.com/b", "https://example.com/c",
    }


def test_concurrent_mode_respects_max_pages():
    pages = scraper.crawl_site(
        "https://example.com/start", max_pages=2, max_depth=3, max_workers=4
    )
    assert len(pages) <= 2


def test_concurrent_mode_actually_overlaps_in_time(monkeypatch):
    """Sanity-check that max_workers > 1 really runs fetches in parallel —
    not just sequentially under the hood."""
    in_flight = []
    max_concurrent = [0]
    lock = threading.Lock()

    def slow_scrape(url):
        with lock:
            in_flight.append(url)
            max_concurrent[0] = max(max_concurrent[0], len(in_flight))
        try:
            scraper.time.sleep(0.2)
            return {"success": True, "links": SITE.get(url, []), "title": url}
        finally:
            with lock:
                in_flight.remove(url)

    # Need a *real* sleep here so threads actually overlap
    monkeypatch.setattr(scraper.time, "sleep", _REAL_SLEEP)
    monkeypatch.setattr(scraper, "scrape_website", slow_scrape)

    scraper.crawl_site("https://example.com/start", max_pages=10, max_depth=3, max_workers=3)
    assert max_concurrent[0] > 1, "expected overlapping fetches with max_workers=3"


def test_respects_robots_txt(monkeypatch):
    blocked = {"https://example.com/a"}
    monkeypatch.setattr(
        scraper, "is_allowed_by_robots",
        lambda url, user_agent="*": url not in blocked,
    )

    pages = scraper.crawl_site(
        "https://example.com/start", max_pages=10, max_depth=3, respect_robots=True
    )
    urls = [p["crawl_url"] for p in pages]
    assert "https://example.com/a" not in urls
    assert "https://example.com/start" in urls


def test_on_page_callback_invoked_for_each_page():
    seen = []
    scraper.crawl_site(
        "https://example.com/start", max_pages=10, max_depth=3,
        on_page=lambda data, n, url: seen.append((n, url)),
    )
    assert len(seen) == 4
    assert seen[0] == (1, "https://example.com/start")


def test_on_page_callback_exception_is_swallowed():
    """A buggy on_page callback must not crash the crawl."""
    def boom(data, n, url):
        raise RuntimeError("ui callback exploded")

    pages = scraper.crawl_site(
        "https://example.com/start", max_pages=10, max_depth=3, on_page=boom
    )
    assert len(pages) == 4
