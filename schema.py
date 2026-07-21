from datetime import datetime, timezone

def create_scraped_document(data):
    success = data.get("success", False)

    return {
        # ── Identity ──────────────────────────────────────────
        "url":          data.get("url"),
        "title":        data.get("title"),

        # ── Status ───────────────────────────────────────────
        # "SUCCESS" or "FAILED"
        "status":        "SUCCESS" if success else "FAILED",
        # HTTP-style: 200 for success, 0 for network failure,
        # or the actual HTTP code if the site returned an error
        "status_code":   data.get("status_code", 200 if success else 0),
        # Empty string on success; error message on failure
        "error_message": "" if success else data.get("message", "Unknown error"),
        # Which scraping method succeeded (requests / cloudscraper /
        # playwright-stealth / playwright-visible / undetected-chrome /
        # wayback-machine / blocked)
        "scrape_method": data.get("method", "unknown"),

        # ── Extracted content ─────────────────────────────────
        "headings":    data.get("headings",   []),
        "paragraphs":  data.get("paragraphs", []),
        "links":       data.get("links",      []),
        "images":      data.get("images",     []),

        # ── HTML sections (separate fields) ───────────────────
        "header_html": data.get("header_html", ""),
        "body_html":   data.get("body_html",   ""),
        "footer_html": data.get("footer_html", ""),

        # ── Full exports ──────────────────────────────────────
        "html":     data.get("html"),
        "markdown": data.get("markdown"),

        # ── Timestamps ───────────────────────────────────────
        "scraped_at": datetime.now(timezone.utc),
    }