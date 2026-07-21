"""
Tests for self-contained data-processing helpers in scraper.py:
fuzzy_deduplicate, fuzzy_similarity, and screenshot_diff.

These don't touch the network or the database, so they run as plain
unit tests (skipped automatically if their optional dependency —
rapidfuzz / Pillow — isn't installed, matching the project's own
graceful-degradation pattern).
"""
import io

import pytest

import scraper

rapidfuzz = pytest.importorskip("rapidfuzz", reason="rapidfuzz not installed")


# ── fuzzy_similarity ─────────────────────────────────────────────────────

def test_fuzzy_similarity_identical_strings_is_one():
    assert scraper.fuzzy_similarity("hello world", "hello world") == 1.0


def test_fuzzy_similarity_completely_different_is_low():
    assert scraper.fuzzy_similarity("abcdefgh", "12345678") < 0.3


def test_fuzzy_similarity_near_duplicates_score_high():
    score = scraper.fuzzy_similarity("ScrapeMaster Pro", "ScrapeMaster  Pro!")
    assert 0.8 <= score <= 1.0


def test_fuzzy_similarity_returns_float_between_0_and_1():
    score = scraper.fuzzy_similarity("foo", "bar")
    assert isinstance(score, float)
    assert 0.0 <= score <= 1.0


# ── fuzzy_deduplicate ────────────────────────────────────────────────────

def test_fuzzy_deduplicate_removes_near_duplicates():
    items = [
        "Breaking News: Stocks Rally Today",
        "Breaking News: Stocks Rally Today!",   # near-dup of above
        "Weather Update for the Weekend",
        "Weather update for the weekend",       # near-dup (case-only)
        "Sports: Local Team Wins Championship",
    ]
    result, removed = scraper.fuzzy_deduplicate(items, threshold=0.85)

    assert removed == 2
    assert len(result) == 3
    # First occurrence of each near-dup group is kept, in original order
    assert result[0] == items[0]
    assert result[1] == items[2]
    assert result[2] == items[4]


def test_fuzzy_deduplicate_empty_list():
    result, removed = scraper.fuzzy_deduplicate([])
    assert result == []
    assert removed == 0


def test_fuzzy_deduplicate_no_duplicates_keeps_everything():
    items = ["Apple", "Banana", "Cherry", "Date"]
    result, removed = scraper.fuzzy_deduplicate(items, threshold=0.95)
    assert removed == 0
    assert result == items


def test_fuzzy_deduplicate_with_key_extractor_for_dicts():
    items = [
        {"title": "Quarterly Earnings Report Released"},
        {"title": "Quarterly Earnings Report Released."},
        {"title": "New Product Launch Announced"},
    ]
    result, removed = scraper.fuzzy_deduplicate(
        items, threshold=0.9, key=lambda d: d["title"]
    )
    assert removed == 1
    assert len(result) == 2
    assert result[0]["title"] == items[0]["title"]
    assert result[1]["title"] == items[2]["title"]


def test_fuzzy_deduplicate_threshold_controls_strictness():
    items = ["The quick brown fox", "The quick brown fax"]
    # High threshold: treated as distinct
    _, removed_strict = scraper.fuzzy_deduplicate(items, threshold=0.99)
    # Low threshold: treated as duplicates
    _, removed_loose = scraper.fuzzy_deduplicate(items, threshold=0.5)

    assert removed_strict == 0
    assert removed_loose == 1


# ── screenshot_diff ──────────────────────────────────────────────────────

PIL = pytest.importorskip("PIL", reason="Pillow not installed")
from PIL import Image  # noqa: E402


def _png_bytes(color):
    img = Image.new("RGB", (20, 20), color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_screenshot_diff_identical_images_is_zero():
    png = _png_bytes((100, 150, 200))
    assert scraper.screenshot_diff(png, png) == 0.0


def test_screenshot_diff_completely_different_images_is_high():
    diff = scraper.screenshot_diff(_png_bytes((0, 0, 0)), _png_bytes((255, 255, 255)))
    assert diff == 100.0


def test_screenshot_diff_returns_percentage_in_range():
    diff = scraper.screenshot_diff(_png_bytes((10, 20, 30)), _png_bytes((10, 20, 31)))
    assert 0.0 <= diff <= 100.0


def test_screenshot_diff_invalid_bytes_returns_negative_sentinel():
    """screenshot_diff swallows decode errors and returns -1.0 — make sure
    that contract holds (api.py callers branch on this)."""
    assert scraper.screenshot_diff(b"not a png", b"also not a png") == -1.0
