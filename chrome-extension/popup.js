// NexScrape Popup Script

let API_BASE = "http://localhost:8000";

// ── Init ──────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", async () => {
  // Load saved API URL
  const { apiUrl } = await chrome.storage.local.get("apiUrl");
  if (apiUrl) {
    document.getElementById("api-url").value = apiUrl;
    API_BASE = apiUrl;
  }

  // Check if logged in
  const { token, username } = await chrome.storage.local.get(["token", "username"]);

  if (token) {
    showScrapeSection(username);
    loadCurrentUrl();
    loadLastResult();
  } else {
    showAuthSection();
  }
});

// ── Show/hide sections ────────────────────────────────────────
function showAuthSection() {
  document.getElementById("auth-section").style.display = "block";
  document.getElementById("scrape-section").style.display = "none";
}

function showScrapeSection(username) {
  document.getElementById("auth-section").style.display = "none";
  document.getElementById("scrape-section").style.display = "block";
  document.getElementById("username-display").textContent = `👤 ${username || "user"}`;
}

// ── Load current tab URL ──────────────────────────────────────
async function loadCurrentUrl() {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tab?.url) {
      document.getElementById("current-url").textContent = tab.url;
    }
  } catch (e) {
    document.getElementById("current-url").textContent = "Cannot access this page";
  }
}

// ── Load last result ──────────────────────────────────────────
async function loadLastResult() {
  const { lastResult } = await chrome.storage.local.get("lastResult");
  if (lastResult) {
    showResult(lastResult);
  }
}

// ── Login ─────────────────────────────────────────────────────
document.getElementById("login-btn").addEventListener("click", async () => {
  const username = document.getElementById("username").value.trim();
  const password = document.getElementById("password").value.trim();
  const apiUrl   = document.getElementById("api-url").value.trim();

  if (!username || !password) {
    showError("auth-error", "Enter username and password.");
    return;
  }

  API_BASE = apiUrl;
  await chrome.storage.local.set({ apiUrl });

  const btn = document.getElementById("login-btn");
  btn.innerHTML = '<span class="spinner"></span> Signing in...';
  btn.disabled = true;

  try {
    const resp = await fetch(`${API_BASE}/auth/login`, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ username, password }),
    });

    const data = await resp.json();

    if (!resp.ok) {
      throw new Error(data.detail || "Login failed");
    }

    await chrome.storage.local.set({ token: data.access_token, username });
    showScrapeSection(username);
    loadCurrentUrl();

  } catch (err) {
    showError("auth-error", err.message);
    btn.innerHTML = "Sign In";
    btn.disabled = false;
  }
});

// ── Logout ────────────────────────────────────────────────────
document.getElementById("logout-btn").addEventListener("click", async () => {
  await chrome.storage.local.remove(["token", "username", "lastResult"]);
  showAuthSection();
});

// ── Scrape current page ───────────────────────────────────────
document.getElementById("scrape-btn").addEventListener("click", async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const url   = tab?.url;

  if (!url || url.startsWith("chrome://")) {
    showStatus("Cannot scrape browser internal pages.", "error");
    return;
  }

  const btn = document.getElementById("scrape-btn");
  btn.innerHTML = '<span class="spinner"></span> Scraping...';
  btn.disabled  = true;
  document.getElementById("result-section").style.display = "none";

  const { token } = await chrome.storage.local.get("token");

  try {
    const resp = await fetch(`${API_BASE}/scrape`, {
      method:  "POST",
      headers: {
        "Content-Type":  "application/json",
        "Authorization": `Bearer ${token}`,
      },
      body: JSON.stringify({ urls: [url] }),
    });

    if (resp.status === 401) {
      await chrome.storage.local.remove(["token", "username"]);
      showAuthSection();
      return;
    }

    const data   = await resp.json();
    const result = data.results?.[0];

    if (result) {
      await chrome.storage.local.set({ lastResult: result });
      showResult(result);
      showStatus(result.success ? "✓ Scraped successfully!" : "✗ " + (result.error || "Failed"), result.success ? "success" : "error");
    }

  } catch (err) {
    showStatus("Error: " + err.message, "error");
  } finally {
    btn.innerHTML = "Scrape This Page";
    btn.disabled  = false;
  }
});

// ── Open app ──────────────────────────────────────────────────
document.getElementById("open-app-btn").addEventListener("click", () => {
  chrome.tabs.create({ url: "http://localhost:8501" });
});

// ── Show result ───────────────────────────────────────────────
function showResult(result) {
  const section = document.getElementById("result-section");
  section.style.display = "block";

  document.getElementById("result-badge").innerHTML = result.success
    ? '<span class="success-badge">SUCCESS</span>'
    : '<span class="fail-badge">FAILED</span>';

  document.getElementById("result-title").textContent = result.title || result.url || "—";
  document.getElementById("res-method").textContent   = result.method || "—";
  document.getElementById("res-headings").textContent = result.headings_count || 0;
  document.getElementById("res-paras").textContent    = result.paragraphs_count || 0;
  document.getElementById("res-links").textContent    = result.links_count || 0;
  document.getElementById("res-emails").textContent   = (result.emails || []).length;
}

// ── Helpers ───────────────────────────────────────────────────
function showError(id, msg) {
  const el = document.getElementById(id);
  el.textContent = msg;
  el.style.display = "block";
}

function showStatus(msg, type) {
  const el = document.getElementById("scrape-status");
  el.textContent = msg;
  el.className = `status-msg status-${type}`;
  el.style.display = "block";
  setTimeout(() => { el.style.display = "none"; }, 4000);
}
