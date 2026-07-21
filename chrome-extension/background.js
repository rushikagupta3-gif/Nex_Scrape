// NexScrape Background Service Worker

const API_BASE = "http://localhost:8000";

// ── Context menu setup ────────────────────────────────────────
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id:       "nexscrape-page",
    title:    "Scrape this page with NexScrape",
    contexts: ["page", "link"],
  });
  chrome.contextMenus.create({
    id:       "nexscrape-link",
    title:    "Scrape this link with NexScrape",
    contexts: ["link"],
  });
});

// ── Context menu click handler ────────────────────────────────
chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  const url = info.menuItemId === "nexscrape-link"
    ? info.linkUrl
    : tab.url;

  if (!url) return;

  // Notify user scraping started
  chrome.notifications.create({
    type:    "basic",
    iconUrl: "icons/icon48.png",
    title:   "NexScrape",
    message: `Scraping: ${url.substring(0, 60)}...`,
  });

  await scrapeUrl(url);
});

// ── Scrape function ───────────────────────────────────────────
async function scrapeUrl(url) {
  try {
    // Get stored token
    const { token } = await chrome.storage.local.get("token");
    if (!token) {
      chrome.notifications.create({
        type:    "basic",
        iconUrl: "icons/icon48.png",
        title:   "NexScrape — Not logged in",
        message: "Click the NexScrape icon to login first.",
      });
      return null;
    }

    const resp = await fetch(`${API_BASE}/scrape`, {
      method:  "POST",
      headers: {
        "Content-Type":  "application/json",
        "Authorization": `Bearer ${token}`,
      },
      body: JSON.stringify({ urls: [url] }),
    });

    if (!resp.ok) {
      throw new Error(`API error: ${resp.status}`);
    }

    const data = await resp.json();
    const result = data.results?.[0];

    if (result?.success) {
      chrome.notifications.create({
        type:    "basic",
        iconUrl: "icons/icon48.png",
        title:   "NexScrape ✓ Scraped!",
        message: `${result.title || url} — ${result.paragraphs_count} paragraphs, ${result.links_count} links`,
      });
    } else {
      chrome.notifications.create({
        type:    "basic",
        iconUrl: "icons/icon48.png",
        title:   "NexScrape ✗ Failed",
        message: result?.error || "Could not scrape this page.",
      });
    }

    // Store result for popup to display
    await chrome.storage.local.set({ lastResult: result, lastUrl: url });
    return result;

  } catch (err) {
    chrome.notifications.create({
      type:    "basic",
      iconUrl: "icons/icon48.png",
      title:   "NexScrape — Error",
      message: err.message,
    });
    return null;
  }
}

// ── Message handler (from popup) ─────────────────────────────
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.action === "scrape") {
    scrapeUrl(msg.url).then(result => sendResponse({ result }));
    return true; // async response
  }
});
