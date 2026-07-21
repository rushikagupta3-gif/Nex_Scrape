// NexScrape Content Script
// Runs on every page — allows popup to get current tab URL

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.action === "getUrl") {
    sendResponse({ url: window.location.href });
  }
});
