"""
Tests for the no-code visual-builder feature in scraper.py:
  - extract_with_recipe(): replays a {field: css_selector} recipe with
    BeautifulSoup against fetched page HTML
  - save_recipe / list_recipes / delete_recipe: CRUD against the
    `recipes_collection`, exercised against an in-memory FakeCollection
    so the real MongoDB is never touched.

launch_visual_picker() opens a real visible browser driven by the user —
it isn't unit-testable and is intentionally not covered here.
"""
import pytest

import scraper


# ── extract_with_recipe ──────────────────────────────────────────────────

SAMPLE_HTML = """
<html><body>
  <h1 id="title">Breaking News</h1>
  <p class="byline">By Jane Doe</p>
  <span class="price">$19.99</span>
</body></html>
"""


def test_extract_with_recipe_pulls_each_selector(monkeypatch):
    monkeypatch.setattr(scraper, "scrape_website",
                        lambda url, **kw: {"success": True, "url": url, "html": SAMPLE_HTML})

    result = scraper.extract_with_recipe("https://example.com/article", {
        "headline": "#title",
        "author":   ".byline",
        "price":    ".price",
    })

    assert result["success"] is True
    assert result["fields"] == {
        "headline": "Breaking News",
        "author":   "By Jane Doe",
        "price":    "$19.99",
    }


def test_extract_with_recipe_missing_selector_is_none(monkeypatch):
    monkeypatch.setattr(scraper, "scrape_website",
                        lambda url, **kw: {"success": True, "url": url, "html": SAMPLE_HTML})

    result = scraper.extract_with_recipe("https://example.com/article", {
        "nonexistent": ".does-not-exist-on-page",
    })
    assert result["success"] is True
    assert result["fields"] == {"nonexistent": None}


def test_extract_with_recipe_propagates_fetch_failure(monkeypatch):
    monkeypatch.setattr(scraper, "scrape_website",
                        lambda url, **kw: {"success": False, "url": url, "error": "timed out"})

    result = scraper.extract_with_recipe("https://example.com/article", {"headline": "#title"})
    assert result["success"] is False
    assert result["error"] == "timed out"
    assert result["fields"] == {"headline": None}


def test_extract_with_recipe_bad_selector_does_not_raise(monkeypatch):
    monkeypatch.setattr(scraper, "scrape_website",
                        lambda url, **kw: {"success": True, "url": url, "html": SAMPLE_HTML})

    # `:::not-a-css-selector` is invalid CSS — soup.select_one should raise
    # internally, and extract_with_recipe must swallow that and report None.
    result = scraper.extract_with_recipe("https://example.com/article", {
        "broken": ":::not-a-css-selector",
    })
    assert result["fields"] == {"broken": None}


# ── save_recipe / list_recipes / delete_recipe ──────────────────────────

def test_save_recipe_requires_name_and_fields(fake_recipes):
    ok, msg = scraper.save_recipe("alice", "", "https://x.com", {"a": "h1"})
    assert ok is False
    assert "name" in msg.lower()

    ok2, msg2 = scraper.save_recipe("alice", "My Recipe", "https://x.com", {})
    assert ok2 is False
    assert "field" in msg2.lower()


def test_save_and_list_recipe_round_trip(fake_recipes):
    ok, msg = scraper.save_recipe("alice", "Product Page", "https://shop.com/item",
                                  {"title": "h1", "price": ".price"})
    assert ok is True
    assert "saved" in msg.lower()

    recipes = scraper.list_recipes("alice")
    assert len(recipes) == 1
    assert recipes[0]["name"] == "Product Page"
    assert recipes[0]["url"] == "https://shop.com/item"
    assert recipes[0]["fields"] == {"title": "h1", "price": ".price"}
    assert "_id" not in recipes[0]


def test_save_recipe_upserts_instead_of_duplicating(fake_recipes):
    scraper.save_recipe("alice", "Product Page", "https://shop.com/item", {"title": "h1"})
    scraper.save_recipe("alice", "Product Page", "https://shop.com/item-v2", {"title": "h1.new"})

    recipes = scraper.list_recipes("alice")
    assert len(recipes) == 1
    assert recipes[0]["url"] == "https://shop.com/item-v2"
    assert recipes[0]["fields"] == {"title": "h1.new"}


def test_recipes_are_scoped_per_owner(fake_recipes):
    scraper.save_recipe("alice", "Shared Name", "https://a.com", {"x": "h1"})
    scraper.save_recipe("bob",   "Shared Name", "https://b.com", {"y": "h2"})

    alice_recipes = scraper.list_recipes("alice")
    bob_recipes   = scraper.list_recipes("bob")
    assert [r["url"] for r in alice_recipes] == ["https://a.com"]
    assert [r["url"] for r in bob_recipes]   == ["https://b.com"]


def test_delete_recipe_removes_only_the_named_one(fake_recipes):
    scraper.save_recipe("alice", "Keep Me", "https://a.com", {"x": "h1"})
    scraper.save_recipe("alice", "Delete Me", "https://b.com", {"y": "h2"})

    assert scraper.delete_recipe("alice", "Delete Me") is True
    remaining = [r["name"] for r in scraper.list_recipes("alice")]
    assert remaining == ["Keep Me"]


def test_delete_recipe_returns_false_when_not_found(fake_recipes):
    assert scraper.delete_recipe("alice", "Ghost Recipe") is False
