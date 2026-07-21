import streamlit as st
import pandas as pd
import re
from datetime import datetime, timezone
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor, as_completed

# ── In-memory scrape cache (URL → result) ─────────────────────
_scrape_cache: dict = {}

from scraper import scrape_website as _scrape_website
from scraper import (
    launch_visual_picker, extract_with_recipe,
    save_recipe, list_recipes, delete_recipe,
    TOTAL_METHOD_COUNT, FORCEABLE_METHODS,
)

def _cached_scrape(url: str) -> dict:
    """Return cached result if available, otherwise scrape and cache."""
    if url in _scrape_cache:
        cached = _scrape_cache[url].copy()
        cached["from_cache"] = True
        return cached
    result = _scrape_website(url)
    if result.get("success"):
        _scrape_cache[url] = result
    return result

def _scrape_all_parallel(urls: list, max_workers: int = 20) -> dict:
    """Scrape multiple URLs in parallel. Returns {url: result}."""
    results = {}
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_url = {executor.submit(_cached_scrape, url): url for url in urls}
        for future in as_completed(future_to_url):
            url = future_to_url[future]
            try:
                results[url] = future.result()
            except Exception as e:
                results[url] = {"success": False, "message": str(e), "status_code": 0}
    return results

st.set_page_config(
    page_title="NexScrape — Scrape Any Website",
    page_icon="🕷️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&family=Lexend:wght@500;600;700;800&display=swap');

*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
html, body, .stApp {
  font-family: 'Inter', sans-serif !important;
  background:
    radial-gradient(1200px 600px at 12% -10%, rgba(124,58,237,0.10), transparent 60%),
    radial-gradient(900px 500px at 110% 10%, rgba(96,165,250,0.06), transparent 55%),
    #080810 !important;
  color: #e2e8f0;
  letter-spacing: 0.1px;
  line-height: 1.6;
}
h1, h2, h3, h4, h5, h6 { font-family: 'Lexend', 'Inter', sans-serif !important; letter-spacing: -0.4px; }
#MainMenu, footer, header { visibility: hidden; }
.block-container { padding: 0 !important; max-width: 100% !important; }
section[data-testid="stSidebar"] { display: none !important; }

/* ── Smooth, consistent motion everywhere ── */
button, input, textarea, select, a {
  transition: background 0.18s ease, border-color 0.18s ease, color 0.18s ease,
              box-shadow 0.18s ease, transform 0.18s ease !important;
}

/* ── Kill ALL red/pink borders everywhere ── */
*, *:focus, *:active, *:focus-visible {
  outline: none !important;
  box-shadow: none !important;
}
input, textarea, select {
  outline: none !important;
  border-color: #2a2a45 !important;
  color: #f1f5f9 !important;
  -webkit-text-fill-color: #f1f5f9 !important;
}

/* ── Inputs ── */
.stTextInput > div > div,
.stTextArea > div {
  border: none !important;
  background: transparent !important;
}
.stTextInput input,
.stTextArea textarea {
  background: #0f0f1e !important;
  border: 1.5px solid #2a2a45 !important;
  border-radius: 10px !important;
  color: #f1f5f9 !important;
  -webkit-text-fill-color: #f1f5f9 !important;
  font-family: 'Inter', sans-serif !important;
  font-size: 0.9rem !important;
  caret-color: #7c3aed !important;
  transition: border-color 0.2s ease !important;
  outline: none !important;
  box-shadow: none !important;
}
.stTextInput input { padding: 12px 14px !important; }
.stTextArea textarea { padding: 14px !important; line-height: 1.7 !important; }
.stTextInput input:focus,
.stTextArea textarea:focus {
  border-color: #7c3aed !important;
  background: #0f0f1e !important;
  color: #f1f5f9 !important;
  -webkit-text-fill-color: #f1f5f9 !important;
  outline: none !important;
  box-shadow: 0 0 0 3px rgba(124,58,237,0.12) !important;
}
.stTextInput input:focus-visible,
.stTextInput input:active,
.stTextInput input:hover {
  color: #f1f5f9 !important;
  -webkit-text-fill-color: #f1f5f9 !important;
}
/* Kill pink/red focus ring from Streamlit & browser */
.stTextInput > div > div:focus-within,
.stTextInput > div:focus-within,
[data-baseweb="input"]:focus-within,
[data-baseweb="base-input"]:focus-within,
[data-baseweb="input"] *:focus,
[data-baseweb="base-input"] *:focus {
  outline: none !important;
  box-shadow: none !important;
  border-color: #7c3aed !important;
}
/* Prevent BaseWeb from flipping input background white on focus */
[data-baseweb="input"],
[data-baseweb="base-input"],
[data-baseweb="input"]:focus-within,
[data-baseweb="base-input"]:focus-within,
[data-baseweb="input"] > div,
[data-baseweb="base-input"] > div {
  background: #0f0f1e !important;
}
.stTextInput input:-webkit-autofill,
.stTextInput input:-webkit-autofill:focus {
  -webkit-box-shadow: 0 0 0 1000px #0f0f1e inset !important;
  -webkit-text-fill-color: #f1f5f9 !important;
}
/* Hide "Press Enter to apply" message */
.stTextInput [data-testid="InputInstructions"],
small[data-testid="InputInstructions"],
.st-emotion-cache-1bt9eao,
div[data-testid="InputInstructions"] {
  display: none !important;
  visibility: hidden !important;
}
.stTextInput input::placeholder,
.stTextArea textarea::placeholder { color: #6b7a99 !important; -webkit-text-fill-color: #6b7a99 !important; }

/* ── Password eye button ── */
.stTextInput [data-testid="textInputRootElement"] button,
button[kind="icon"] {
  background: #0f0f1e !important;
  border: none !important;
  color: #64748b !important;
}

/* ── Labels ── */
label, .stWidgetLabel p, label p {
  color: #94a3b8 !important;
  font-size: 0.82rem !important;
  font-weight: 500 !important;
  font-family: 'Inter', sans-serif !important;
  margin-bottom: 6px !important;
}

/* ── Selectbox / dropdown (dark theme) ── */
.stSelectbox [data-baseweb="select"] > div,
.stSelectbox [data-baseweb="select"] div[role="button"],
[data-baseweb="select"] > div {
  background: #0f0f1e !important;
  border: 1.5px solid #2a2a45 !important;
  border-radius: 10px !important;
  color: #f1f5f9 !important;
}
.stSelectbox [data-baseweb="select"] div,
.stSelectbox [data-baseweb="select"] span {
  color: #f1f5f9 !important;
  -webkit-text-fill-color: #f1f5f9 !important;
}
.stSelectbox svg { fill: #8b93a7 !important; color: #8b93a7 !important; }
/* Dropdown menu popover */
[data-baseweb="popover"] [role="listbox"],
ul[role="listbox"] {
  background: #0f0f1e !important;
  border: 1.5px solid #2a2a45 !important;
}
[data-baseweb="popover"] li,
ul[role="listbox"] li {
  background: #0f0f1e !important;
  color: #e2e8f0 !important;
}
[data-baseweb="popover"] li:hover,
ul[role="listbox"] li:hover {
  background: rgba(124,58,237,0.18) !important;
  color: #f1f5f9 !important;
}
/* Number input dark */
.stNumberInput input {
  background: #0f0f1e !important;
  border: 1.5px solid #2a2a45 !important;
  border-radius: 10px !important;
  color: #f1f5f9 !important;
  -webkit-text-fill-color: #f1f5f9 !important;
}
.stNumberInput button {
  background: #0f0f1e !important;
  border-color: #2a2a45 !important;
  color: #8b93a7 !important;
}
/* Radio buttons */
.stRadio [role="radiogroup"] label { color: #94a3b8 !important; }

/* ── Buttons ── */
.stButton > button {
  background: linear-gradient(135deg, #7c3aed 0%, #6d28d9 100%) !important;
  color: #fff !important;
  border: none !important;
  border-radius: 10px !important;
  font-family: 'Inter', sans-serif !important;
  font-weight: 600 !important;
  font-size: 0.88rem !important;
  letter-spacing: 0.2px !important;
  padding: 10px 24px !important;
  width: 100% !important;
  cursor: pointer !important;
  transition: all 0.2s ease !important;
  outline: none !important;
  box-shadow: none !important;
}
.stButton > button:hover {
  background: linear-gradient(135deg, #6d28d9 0%, #5b21b6 100%) !important;
  transform: translateY(-1px) !important;
  box-shadow: 0 8px 24px rgba(124,58,237,0.3) !important;
}
.stButton > button:focus, .stButton > button:active {
  outline: none !important;
  box-shadow: none !important;
}
.stDownloadButton > button {
  background: rgba(124,58,237,0.08) !important;
  color: #a78bfa !important;
  border: 1px solid rgba(124,58,237,0.25) !important;
  border-radius: 10px !important;
  font-weight: 600 !important;
  font-size: 0.85rem !important;
  width: 100% !important;
}
.stDownloadButton > button:hover {
  background: rgba(124,58,237,0.18) !important;
  box-shadow: none !important;
}

/* ── TOP-LEVEL Tabs (the 5 groups) ── */
.stTabs [data-baseweb="tab-list"] {
  background: #0f0f1e !important;
  border: 1.5px solid #2a2a45 !important;
  border-radius: 14px !important;
  padding: 6px !important;
  gap: 4px !important;
  justify-content: center !important;
  flex-wrap: wrap !important;
  box-shadow: 0 4px 24px rgba(0,0,0,0.3) !important;
}
.stTabs [data-baseweb="tab"] {
  background: transparent !important;
  color: #8b93a7 !important;
  border-radius: 9px !important;
  font-weight: 600 !important;
  font-size: 0.86rem !important;
  font-family: 'Inter', sans-serif !important;
  border: none !important;
  padding: 9px 22px !important;
  outline: none !important;
  box-shadow: none !important;
  transition: all 0.18s ease !important;
}
.stTabs [data-baseweb="tab"]:hover {
  color: #c4b5fd !important;
  background: rgba(124,58,237,0.10) !important;
}
.stTabs [aria-selected="true"] {
  background: linear-gradient(135deg,#7c3aed,#6d28d9) !important;
  color: #ffffff !important;
  font-weight: 700 !important;
  box-shadow: 0 4px 14px rgba(124,58,237,0.4) !important;
}
.stTabs [data-baseweb="tab-highlight"],
.stTabs [data-baseweb="tab-border"] { display: none !important; }
.stTabs [data-baseweb="tab-panel"] { padding-top: 22px !important; }

/* ── NESTED Sub-tabs (inside a group) — lighter underline style ── */
.stTabs .stTabs [data-baseweb="tab-list"] {
  background: transparent !important;
  border: none !important;
  border-bottom: 1.5px solid #1c2030 !important;
  border-radius: 0 !important;
  padding: 0 0 2px 0 !important;
  justify-content: flex-start !important;
  box-shadow: none !important;
}
.stTabs .stTabs [data-baseweb="tab"] {
  background: transparent !important;
  color: #64748b !important;
  border-radius: 8px 8px 0 0 !important;
  font-size: 0.82rem !important;
  font-weight: 500 !important;
  padding: 7px 16px !important;
}
.stTabs .stTabs [data-baseweb="tab"]:hover {
  background: rgba(124,58,237,0.06) !important;
  color: #a78bfa !important;
}
.stTabs .stTabs [aria-selected="true"] {
  background: transparent !important;
  color: #a78bfa !important;
  font-weight: 700 !important;
  border-bottom: 2px solid #7c3aed !important;
  box-shadow: none !important;
  border-radius: 0 !important;
}
.stTabs .stTabs [data-baseweb="tab-panel"] { padding-top: 18px !important; }

/* ── Responsive ── */
@media (max-width: 900px) {
  .block-container { padding: 0 8px !important; }
  .stTabs [data-baseweb="tab"] { padding: 8px 12px !important; font-size: 0.78rem !important; }
  [data-testid="column"] { width: 100% !important; flex: 1 1 100% !important; min-width: 100% !important; }
}

/* ── Metrics ── */
div[data-testid="metric-container"] {
  background: linear-gradient(180deg,#101022,#0d0d1c) !important;
  border: 1.5px solid #2a2a45 !important;
  border-radius: 12px !important;
  padding: 16px 20px !important;
  transition: border-color 0.2s ease, transform 0.2s ease !important;
}
div[data-testid="metric-container"]:hover {
  border-color: rgba(124,58,237,0.45) !important;
  transform: translateY(-2px) !important;
}
div[data-testid="stMetricValue"] { color: #a78bfa !important; font-weight: 800 !important; font-size: 1.6rem !important; font-family:'Lexend','Inter',sans-serif !important; }
div[data-testid="stMetricLabel"] { color: #64748b !important; font-size: 0.76rem !important; font-weight: 600 !important; text-transform: uppercase; letter-spacing: 0.06em; }

/* ── Headings inside markdown blocks ── */
.stMarkdown h1 { font-size: 1.7rem !important; font-weight: 800 !important; color: #f8fafc !important; }
.stMarkdown h2 { font-size: 1.3rem !important; font-weight: 700 !important; color: #f1f5f9 !important; }
.stMarkdown h3 { font-size: 1.05rem !important; font-weight: 700 !important; color: #e2e8f0 !important; }
.stMarkdown h4 { font-size: 0.95rem !important; font-weight: 700 !important; color: #cbd5e1 !important; letter-spacing: -0.1px; }
.stMarkdown p  { color: #94a3b8 !important; }
.stMarkdown strong { color: #e2e8f0 !important; }
.stMarkdown a  { color: #a78bfa !important; text-decoration: none !important; border-bottom: 1px solid rgba(167,139,250,0.35); }
.stMarkdown a:hover { color: #c4b5fd !important; border-bottom-color: #c4b5fd; }

/* ── Expanders — give them the same card language ── */
.streamlit-expanderHeader, [data-testid="stExpander"] summary {
  background: #0f0f1e !important;
  border: 1.5px solid #2a2a45 !important;
  border-radius: 12px !important;
  color: #cbd5e1 !important;
  font-weight: 600 !important;
  font-size: 0.88rem !important;
}
[data-testid="stExpander"] summary:hover { border-color: rgba(124,58,237,0.4) !important; color: #f1f5f9 !important; }
[data-testid="stExpander"] [data-testid="stExpanderDetails"] {
  background: #0c0c18 !important;
  border: 1.5px solid #1c2030 !important;
  border-top: none !important;
  border-radius: 0 0 12px 12px !important;
}

/* ── Checkbox / toggle ── */
.stCheckbox label p, .stToggle label p { color: #cbd5e1 !important; font-weight: 500 !important; }

/* ── Progress bar ── */
.stProgress > div > div > div { background: linear-gradient(90deg, #7c3aed, #a78bfa) !important; border-radius: 99px !important; }
.stProgress > div > div { background: #0f0f1e !important; border-radius: 99px !important; border: 1px solid #2a2a45 !important; }

/* ── Code/log blocks ── */
pre, code, .stCode { background: #0a0a15 !important; border: 1px solid #2a2a45 !important; border-radius: 10px !important; color: #94a3b8 !important; font-size: 0.8rem !important; }

/* ── Dataframe ── */
.stDataFrame { border-radius: 10px !important; overflow: hidden !important; border: 1px solid #2a2a45 !important; }
.stDataFrame table { background: #0f0f1e !important; }

/* ── Alert / success / error ── */
.stAlert { border-radius: 10px !important; font-family: 'Inter', sans-serif !important; }
[data-testid="stNotification"] { border-radius: 10px !important; }

/* ── Scrollbar ── */
::-webkit-scrollbar { width: 4px; height: 4px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: #2a2a45; border-radius: 99px; }

/* ── Divider ── */
hr { border: none !important; border-top: 1px solid #2a2a45 !important; margin: 24px 0 !important; }

/* ── Caption / small text ── */
.stCaption, small, caption { color: #475569 !important; font-size: 0.78rem !important; }
</style>
""", unsafe_allow_html=True)

# ── Brand logo (clean SVG web-node mark, no emoji) ────────────
def logo_svg(size=36):
    return f'''<svg width="{size}" height="{size}" viewBox="0 0 36 36" fill="none" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0;">
      <defs><linearGradient id="nxg{size}" x1="0" y1="0" x2="36" y2="36" gradientUnits="userSpaceOnUse">
        <stop stop-color="#a78bfa"/><stop offset="1" stop-color="#6d28d9"/></linearGradient></defs>
      <rect width="36" height="36" rx="10" fill="url(#nxg{size})"/>
      <g stroke="#ffffff" stroke-width="1.3" opacity="0.92" stroke-linecap="round">
        <line x1="18" y1="7" x2="18" y2="29"/>
        <line x1="7" y1="18" x2="29" y2="18"/>
        <line x1="10.2" y1="10.2" x2="25.8" y2="25.8"/>
        <line x1="25.8" y1="10.2" x2="10.2" y2="25.8"/>
        <circle cx="18" cy="18" r="9" fill="none" opacity="0.5"/>
      </g>
      <circle cx="18" cy="18" r="4" fill="#ffffff"/>
      <circle cx="18" cy="18" r="1.8" fill="#6d28d9"/>
    </svg>'''

def _feature_row(text):
    return (
        '<div style="display:flex;align-items:center;gap:10px;">'
        '<span style="width:20px;height:20px;border-radius:6px;background:rgba(124,58,237,0.15);display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;">'
        '<svg width="11" height="11" viewBox="0 0 12 12" fill="none"><path d="M2.5 6.5L4.8 8.8L9.5 3.5" stroke="#a78bfa" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
        '</span>'
        f'<span style="color:#cbd5e1;font-size:0.9rem;">{text}</span>'
        '</div>'
    )

# ── Session state ─────────────────────────────────────────────
for k, v in {"logged_in": False, "username": "", "results": [], "open_cards": {}}.items():
    if k not in st.session_state:
        st.session_state[k] = v

# ── Helpers ───────────────────────────────────────────────────
URL_RE = re.compile(r"^(https?://)?(([a-zA-Z0-9-]+\.)+[a-zA-Z]{2,})(/\S*)?$")
def norm(u):
    u = u.strip()
    return u if u.startswith("http") else "https://" + u

def parse_urls(raw):
    lines = [l.strip() for l in raw.replace(",", "\n").splitlines() if l.strip()]
    valid, bad = [], []
    for l in lines:
        (valid if URL_RE.match(l) else bad).append(l)
    return list(dict.fromkeys(norm(u) for u in valid)), bad

def to_json(results):
    import json
    rows = [{
        "url":        d.get("url",""),
        "title":      d.get("title",""),
        "status":     "SUCCESS" if d.get("success") else "FAILED",
        "method":     d.get("method",""),
        "headings":   d.get("headings",[]),
        "paragraphs": d.get("paragraphs",[]),
        "links":      d.get("links",[]),
        "images":     d.get("images",[]),
        "error":      d.get("message","") if not d.get("success") else None,
        "scraped_at": d.get("scraped_at", ""),
    } for d in results]
    return json.dumps(rows, indent=2, ensure_ascii=False).encode("utf-8")

def to_csv(results):
    rows = [{"URL": d.get("url",""), "Title": d.get("title",""),
             "Status": "SUCCESS" if d.get("success") else "FAILED",
             "Method": d.get("method",""),
             "Headings": " | ".join(d.get("headings",[])),
             "Paragraphs": " | ".join(d.get("paragraphs",[])),
             "Links": " | ".join(d.get("links",[])),
             "Error": d.get("message","")} for d in results]
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")

def to_excel(results):
    rows = [{"URL": d.get("url",""), "Title": d.get("title",""),
             "Status": "SUCCESS" if d.get("success") else "FAILED",
             "Method": d.get("method",""),
             "Headings": " | ".join(d.get("headings",[])),
             "Paragraphs": " | ".join(d.get("paragraphs",[])),
             "Links": " | ".join(d.get("links",[])),
             "Error": d.get("message","")} for d in results]
    buf = BytesIO()
    pd.DataFrame(rows).to_excel(buf, index=False, engine="openpyxl")
    return buf.getvalue()

def card(html):
    st.markdown(
        '<div style="background:linear-gradient(180deg,#101022,#0d0d1c);border:1.5px solid #262642;'
        'border-radius:16px;padding:22px 26px;margin-bottom:16px;'
        f'box-shadow:0 10px 30px -12px rgba(0,0,0,0.45);">{html}</div>',
        unsafe_allow_html=True,
    )

def section_header(text, subtitle=None):
    sub = f'<p style="color:#64748b;font-size:0.86rem;margin:2px 0 0 14px;">{subtitle}</p>' if subtitle else ""
    st.markdown(
        '<div style="display:flex;align-items:center;gap:10px;margin-bottom:14px;">'
        '<span style="display:inline-block;width:4px;height:18px;border-radius:99px;background:linear-gradient(180deg,#a78bfa,#7c3aed);"></span>'
        f'<p style="font-size:1.02rem;font-weight:700;color:#f1f5f9;letter-spacing:-0.2px;margin:0;font-family:Lexend,Inter,sans-serif;">{text}</p>'
        '</div>'
        f'{sub}',
        unsafe_allow_html=True,
    )

# ── Queue helpers ─────────────────────────────────────────────
def _submit_to_queue(urls: list, username: str) -> str:
    from db import scraped_collection
    import uuid
    from pymongo import MongoClient
    from dotenv import load_dotenv
    import os
    load_dotenv()
    client     = MongoClient(os.getenv("MONGO_URI","mongodb://localhost:27017/"))
    db_        = client[os.getenv("DB_NAME","login_app")]
    jobs_col   = db_["scrape_jobs"]
    batches_col= db_["scrape_batches"]

    batch_id = str(uuid.uuid4())[:8]
    batches_col.insert_one({
        "_id":        batch_id,
        "username":   username,
        "total":      len(urls),
        "done":       0,
        "failed":     0,
        "progress_pct": 0,
        "status":     "pending",
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    })
    jobs = [{"url": u, "batch_id": batch_id, "status": "pending",
             "created_at": datetime.now(timezone.utc)} for u in urls]
    jobs_col.insert_many(jobs)
    return batch_id

def _get_batches(username: str) -> list:
    from pymongo import MongoClient
    from dotenv import load_dotenv
    import os
    load_dotenv()
    client     = MongoClient(os.getenv("MONGO_URI","mongodb://localhost:27017/"))
    db_        = client[os.getenv("DB_NAME","login_app")]
    return list(db_["scrape_batches"].find(
        {"username": username},
        sort=[("created_at", -1)], limit=10
    ))


# ══════════════════════════════════════════════════════════════
# AUTH
# ══════════════════════════════════════════════════════════════
def show_auth():
    left, right = st.columns([1, 1], gap="large")

    # ── Left: branding panel ──────────────────────────────────
    with left:
        st.markdown(f"""
        <div style="padding:60px 36px 40px 12px;">
          <div style="display:inline-flex;align-items:center;gap:12px;margin-bottom:32px;">
            {logo_svg(40)}
            <span style="font-size:1.6rem;font-weight:800;letter-spacing:-0.8px;color:#f1f5f9;">NexScrape</span>
          </div>
          <h1 style="font-size:2.4rem;font-weight:800;line-height:1.15;letter-spacing:-1px;color:#f1f5f9;margin:0 0 16px;">
            Scrape any website.<br><span style="background:linear-gradient(135deg,#a78bfa,#7c3aed);-webkit-background-clip:text;-webkit-text-fill-color:transparent;">Get clean structured data.</span>
          </h1>
          <p style="color:#8b93a7;font-size:1rem;line-height:1.6;margin:0 0 32px;max-width:420px;">
            The most powerful free web scraper. {TOTAL_METHOD_COUNT} fallback methods, stealth browsing,
            structured extraction, and a full REST API — at zero cost.
          </p>
          <div style="display:flex;flex-direction:column;gap:14px;max-width:380px;">
            {_feature_row(f"{TOTAL_METHOD_COUNT} scraping methods with automatic fallback")}
            {_feature_row("Bypass bot protection with stealth + Tor")}
            {_feature_row("Extract emails, prices, structured JSON")}
            {_feature_row("REST API, scheduling, and webhooks built in")}
          </div>
          <div style="display:flex;gap:22px;margin-top:40px;padding-top:28px;border-top:1px solid #1c2030;">
            <div><div style="color:#a78bfa;font-size:1.5rem;font-weight:800;">{TOTAL_METHOD_COUNT}</div>
              <div style="color:#64748b;font-size:0.74rem;">Methods</div></div>
            <div><div style="color:#34d399;font-size:1.5rem;font-weight:800;">~92%</div>
              <div style="color:#64748b;font-size:0.74rem;">Success rate</div></div>
            <div><div style="color:#60a5fa;font-size:1.5rem;font-weight:800;">$0</div>
              <div style="color:#64748b;font-size:0.74rem;">Forever free</div></div>
          </div>
        </div>
        """, unsafe_allow_html=True)

    # ── Right: auth card ──────────────────────────────────────
    with right:
        st.markdown("<div style='height:48px'></div>", unsafe_allow_html=True)
        st.markdown(
            '<div style="padding:0 6px 18px 6px;">'
            '<h2 style="color:#f8fafc;font-size:1.5rem;font-weight:800;margin:0 0 4px;font-family:\'Lexend\',\'Inter\',sans-serif;letter-spacing:-0.4px;">Welcome back 👋</h2>'
            '<p style="color:#64748b;font-size:0.88rem;margin:0;">Sign in to start scraping in seconds — it\'s free, forever.</p>'
            '</div>',
            unsafe_allow_html=True,
        )

        tab_l, tab_r = st.tabs(["Login", "Register"])

        with tab_l:
            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            u = st.text_input("Username", placeholder="your_username", key="lu")
            p = st.text_input("Password", placeholder="••••••••", type="password", key="lp")
            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            if st.button("Sign In", key="btn_login"):
                if not u or not p:
                    st.error("Please fill in all fields.")
                else:
                    from auth import login_user
                    ok, msg = login_user(u, p)
                    if ok:
                        st.session_state.logged_in = True
                        st.session_state.username  = u
                        st.rerun()
                    else:
                        st.error(msg)

        with tab_r:
            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            ru = st.text_input("Username", placeholder="choose_username", key="ru")
            rp = st.text_input("Password", placeholder="8+ characters, letters & numbers", type="password", key="rp")
            rc = st.text_input("Confirm Password", placeholder="Repeat password", type="password", key="rc")
            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            if st.button("Create Account", key="btn_reg"):
                if not ru or not rp:        st.error("Fill all fields.")
                elif rp != rc:              st.error("Passwords don't match.")
                else:
                    from auth import register_user, check_registration_rate_limit, record_registration_attempt
                    client_ip = st.context.ip_address
                    allowed, limit_msg = check_registration_rate_limit(client_ip)
                    if not allowed:
                        st.error(limit_msg)
                    else:
                        record_registration_attempt(client_ip)
                        ok, msg = register_user(ru, rp)
                        if ok:
                            st.success(msg)
                        else:
                            st.error(msg)

        # Note: there's no anonymous "forgot password" flow here on purpose —
        # this app has no email/SMS verification wired up, so letting anyone
        # reset a password just by typing a username would be an account
        # takeover waiting to happen. Changing your password is available
        # from Settings once you're signed in, where it can require your
        # current password.

        # Footer
        st.markdown("""
        <p style="text-align:center;color:#374151;font-size:0.75rem;margin-top:18px;">
          🔒 Passwords encrypted with bcrypt &nbsp;·&nbsp; Data stored in MongoDB
        </p>
        """, unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════
# DASHBOARD
# ══════════════════════════════════════════════════════════════
def show_dashboard():
    from scraper import scrape_website
    from db import scraped_collection
    from schema import create_scraped_document

    # ── Compute live stats for the hero ───────────────────────
    try:
        _total   = scraped_collection.count_documents({})
        _success = scraped_collection.count_documents({"title": {"$exists": True, "$nin": [None, ""]}})
        _rate    = round(_success / _total * 100) if _total else 0
        from datetime import timedelta as _td
        _today   = scraped_collection.count_documents({"scraped_at": {"$gte": datetime.now(timezone.utc) - _td(days=1)}})
    except Exception:
        _total = _success = _rate = _today = 0

    # ── Top navbar ────────────────────────────────────────────
    _role = ""
    try:
        from auth import get_user_role
        _role = get_user_role(st.session_state.username)
    except Exception:
        pass
    _role_badge = (
        f'<span style="background:linear-gradient(135deg,#f59e0b,#d97706);color:#0c0c18;'
        f'border-radius:99px;padding:3px 10px;font-size:0.68rem;font-weight:800;'
        f'text-transform:uppercase;letter-spacing:0.06em;">★ Admin</span>'
        if _role == "admin" else ""
    )

    st.markdown(
        '<div style="background:rgba(8,8,16,0.85);backdrop-filter:blur(20px);border-bottom:1px solid #21213a;padding:16px 40px;display:flex;align-items:center;justify-content:space-between;position:sticky;top:0;z-index:999;box-shadow:0 8px 32px -8px rgba(0,0,0,0.5);">'
        '<div style="display:flex;align-items:center;gap:12px;">'
        f'{logo_svg(32)}'
        '<span style="font-size:1.2rem;font-weight:800;letter-spacing:-0.6px;color:#f8fafc;font-family:\'Lexend\',\'Inter\',sans-serif;">NexScrape</span>'
        '<span style="color:#262642;font-weight:300;">│</span>'
        f'<span style="color:#5b6478;font-size:0.8rem;font-weight:500;">{TOTAL_METHOD_COUNT} fetch methods · self-hosted · zero cost</span>'
        '</div>'
        '<div style="display:flex;align-items:center;gap:12px;">'
        f'{_role_badge}'
        '<span style="background:#0f0f1e;border:1px solid #2a2a45;border-radius:99px;padding:6px 16px 6px 6px;font-size:0.8rem;color:#cbd5e1;font-weight:600;display:inline-flex;align-items:center;gap:8px;">'
        f'<span style="display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:99px;background:linear-gradient(135deg,#7c3aed,#a78bfa);color:#fff;font-size:0.72rem;font-weight:800;">{(st.session_state.username or "?")[:1].upper()}</span>'
        f'{st.session_state.username}'
        '</span>'
        '</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    # ── Hero band with live stats ─────────────────────────────
    hcol1, hcol2 = st.columns([5, 1])
    with hcol1:
        st.markdown(f"""
        <div style="padding:30px 8px 6px 8px;">
          <span style="display:inline-block;background:rgba(124,58,237,0.12);border:1px solid rgba(124,58,237,0.3);color:#c4b5fd;font-size:0.72rem;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;border-radius:99px;padding:5px 14px;margin-bottom:14px;">⚡ Live dashboard</span>
          <h1 style="font-size:2.05rem;font-weight:800;color:#f8fafc;margin:0 0 8px;letter-spacing:-1px;line-height:1.18;">Scrape any website.<br/><span style="background:linear-gradient(135deg,#a78bfa,#7c3aed 60%,#60a5fa);-webkit-background-clip:text;-webkit-text-fill-color:transparent;">Get clean, structured data.</span></h1>
          <p style="color:#7c8aa5;font-size:0.95rem;margin:0;max-width:640px;">{TOTAL_METHOD_COUNT} fallback fetch methods · stealth browsing · no-code visual builder · structured extraction · live page monitoring</p>
          <div style="display:flex;gap:12px;margin-top:20px;flex-wrap:wrap;">
            <div style="background:linear-gradient(180deg,#101022,#0d0d1c);border:1px solid #2a2a45;border-radius:12px;padding:14px 20px;min-width:128px;"><div style="color:#a78bfa;font-size:1.4rem;font-weight:800;font-family:'Lexend',sans-serif;">{_total:,}</div><div style="color:#5b6478;font-size:0.7rem;font-weight:600;text-transform:uppercase;letter-spacing:0.06em;margin-top:2px;">Total Scraped</div></div>
            <div style="background:linear-gradient(180deg,#101022,#0d0d1c);border:1px solid #2a2a45;border-radius:12px;padding:14px 20px;min-width:128px;"><div style="color:#34d399;font-size:1.4rem;font-weight:800;font-family:'Lexend',sans-serif;">{_rate}%</div><div style="color:#5b6478;font-size:0.7rem;font-weight:600;text-transform:uppercase;letter-spacing:0.06em;margin-top:2px;">Success Rate</div></div>
            <div style="background:linear-gradient(180deg,#101022,#0d0d1c);border:1px solid #2a2a45;border-radius:12px;padding:14px 20px;min-width:128px;"><div style="color:#60a5fa;font-size:1.4rem;font-weight:800;font-family:'Lexend',sans-serif;">{_today:,}</div><div style="color:#5b6478;font-size:0.7rem;font-weight:600;text-transform:uppercase;letter-spacing:0.06em;margin-top:2px;">Last 24h</div></div>
            <div style="background:linear-gradient(180deg,#101022,#0d0d1c);border:1px solid #2a2a45;border-radius:12px;padding:14px 20px;min-width:128px;"><div style="color:#f59e0b;font-size:1.4rem;font-weight:800;font-family:'Lexend',sans-serif;">{TOTAL_METHOD_COUNT}</div><div style="color:#5b6478;font-size:0.7rem;font-weight:600;text-transform:uppercase;letter-spacing:0.06em;margin-top:2px;">Fetch Methods</div></div>
          </div>
        </div>
        """, unsafe_allow_html=True)
    with hcol2:
        st.markdown("<div style='height:38px'></div>", unsafe_allow_html=True)
        if st.button("Sign Out", key="signout"):
            st.session_state.logged_in = False
            st.session_state.username  = ""
            st.session_state.results   = []
            st.session_state.open_cards = {}
            st.rerun()

    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

    # ── Main navigation — 5 grouped tabs ──────────────────────
    g_scrape, g_bulk, g_automate, g_analytics, g_settings = st.tabs([
        "  Scrape  ",
        "  Bulk & Crawl  ",
        "  Automate  ",
        "  Analytics  ",
        "  Settings  ",
    ])

    with g_scrape:
        tab_scrape, tab_advanced, tab_visual = st.tabs(["  Quick Scrape  ", "  Advanced  ", "  Visual Builder  "])
    with g_bulk:
        tab_bulk, tab_queue, tab_sitemap = st.tabs(["  Bulk Upload  ", "  Job Queue  ", "  Sitemap Crawler  "])
    with g_automate:
        tab_schedule, tab_monitor = st.tabs(["  Schedule & Webhooks  ", "  Page Monitor  "])
    # Single-section groups render directly into the group tab
    tab_dashboard = g_analytics
    tab_keys      = g_settings

    # ══════════════════════════════════════════════════════════
    # TAB 2 — BULK UPLOAD
    # ══════════════════════════════════════════════════════════
    with tab_bulk:
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        bl, br = st.columns([1, 1.5], gap="large")
        with bl:
            section_header("Upload URLs File")
            st.markdown("""
            <div style="background:#0f0f1e;border:1.5px solid #2a2a45;border-radius:12px;padding:16px 20px;margin-bottom:16px;">
              <p style="color:#e2e8f0;font-size:0.85rem;font-weight:600;margin-bottom:8px;">Supports:</p>
              <p style="color:#475569;font-size:0.8rem;line-height:1.8;">
                📄 <b style="color:#94a3b8">.txt</b> — one URL per line<br>
                📊 <b style="color:#94a3b8">.csv</b> — URL column<br>
                📗 <b style="color:#94a3b8">.xlsx</b> — URL column<br><br>
                Max <b style="color:#a78bfa">1,00,000 URLs</b> per upload
              </p>
            </div>
            """, unsafe_allow_html=True)

            uploaded = st.file_uploader("Upload file", type=["txt","csv","xlsx"],
                                         label_visibility="collapsed")
            if uploaded:
                urls = []
                try:
                    if uploaded.name.endswith(".txt"):
                        content = uploaded.read().decode("utf-8")
                        urls = [l.strip() for l in content.splitlines() if l.strip()]
                    elif uploaded.name.endswith(".csv"):
                        df = pd.read_csv(uploaded)
                        col = next((c for c in df.columns if "url" in c.lower()), df.columns[0])
                        urls = df[col].dropna().astype(str).tolist()
                    elif uploaded.name.endswith(".xlsx"):
                        df = pd.read_excel(uploaded)
                        col = next((c for c in df.columns if "url" in c.lower()), df.columns[0])
                        urls = df[col].dropna().astype(str).tolist()

                    urls = [norm(u) for u in urls if URL_RE.match(u.strip())]
                    urls = list(dict.fromkeys(urls))  # deduplicate

                    st.success(f"Found {len(urls):,} valid URLs")
                    st.caption(f"First 3: {', '.join(urls[:3])}")

                    if st.button("Add to Queue", key="queue_btn"):
                        batch_id = _submit_to_queue(urls, st.session_state.username)
                        st.success(f"Queued {len(urls):,} URLs! Batch ID: `{batch_id}`")
                        st.info("Start the queue processor in a terminal:\n```\npython queue_processor.py\n```")
                except Exception as e:
                    st.error(f"Error reading file: {e}")

            st.markdown("---")
            section_header("Or paste URLs directly")
            bulk_raw = st.text_area("Paste URLs", label_visibility="collapsed",
                height=150, placeholder="https://example1.com\nhttps://example2.com\n...")
            if st.button("Queue These URLs", key="queue_paste_btn"):
                urls, bad = parse_urls(bulk_raw)
                if bad:   st.error(f"Invalid: {', '.join(bad[:3])}")
                elif not urls: st.warning("No valid URLs found.")
                else:
                    batch_id = _submit_to_queue(urls, st.session_state.username)
                    st.success(f"Queued {len(urls):,} URLs! Batch ID: `{batch_id}`")

        with br:
            section_header("How it works")
            st.markdown("""
            <div style="background:#0f0f1e;border:1.5px solid #2a2a45;border-radius:12px;padding:20px 24px;">
              <div style="display:flex;flex-direction:column;gap:16px;">
                <div style="display:flex;gap:14px;align-items:flex-start;">
                  <span style="background:rgba(124,58,237,0.2);color:#a78bfa;border-radius:99px;width:28px;height:28px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:0.8rem;flex-shrink:0;">1</span>
                  <div>
                    <p style="color:#e2e8f0;font-size:0.85rem;font-weight:600;">Upload your URLs</p>
                    <p style="color:#475569;font-size:0.78rem;">Upload a .txt, .csv, or .xlsx file with up to 1,00,000 URLs</p>
                  </div>
                </div>
                <div style="display:flex;gap:14px;align-items:flex-start;">
                  <span style="background:rgba(124,58,237,0.2);color:#a78bfa;border-radius:99px;width:28px;height:28px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:0.8rem;flex-shrink:0;">2</span>
                  <div>
                    <p style="color:#e2e8f0;font-size:0.85rem;font-weight:600;">Add to Queue</p>
                    <p style="color:#475569;font-size:0.78rem;">URLs are saved to MongoDB job queue</p>
                  </div>
                </div>
                <div style="display:flex;gap:14px;align-items:flex-start;">
                  <span style="background:rgba(124,58,237,0.2);color:#a78bfa;border-radius:99px;width:28px;height:28px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:0.8rem;flex-shrink:0;">3</span>
                  <div>
                    <p style="color:#e2e8f0;font-size:0.85rem;font-weight:600;">Start the processor</p>
                    <p style="color:#475569;font-size:0.78rem;">Run <code style="background:#0a0a15;padding:2px 6px;border-radius:4px;color:#a78bfa;">python queue_processor.py</code> in terminal</p>
                  </div>
                </div>
                <div style="display:flex;gap:14px;align-items:flex-start;">
                  <span style="background:rgba(16,185,129,0.2);color:#10b981;border-radius:99px;width:28px;height:28px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:0.8rem;flex-shrink:0;">4</span>
                  <div>
                    <p style="color:#e2e8f0;font-size:0.85rem;font-weight:600;">Monitor in Job Queue tab</p>
                    <p style="color:#475569;font-size:0.78rem;">Watch progress live — 20 URLs scraped in parallel</p>
                  </div>
                </div>
              </div>
              <div style="margin-top:20px;padding:12px 16px;background:#0a0a15;border-radius:8px;border:1px solid #2a2a45;">
                <p style="color:#64748b;font-size:0.72rem;font-weight:700;text-transform:uppercase;margin-bottom:6px;">Daily capacity with 20 workers</p>
                <p style="color:#a78bfa;font-size:1.1rem;font-weight:700;">~1,15,200 URLs/day</p>
                <p style="color:#475569;font-size:0.72rem;">20 workers × avg 6s/URL × 86,400s = ~1,15,200 theoretical max</p>
              </div>
            </div>
            """, unsafe_allow_html=True)

    # ══════════════════════════════════════════════════════════
    # TAB 3 — JOB QUEUE
    # ══════════════════════════════════════════════════════════
    with tab_queue:
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        if st.button("Refresh Status", key="refresh_queue"):
            st.rerun()

        batches = _get_batches(st.session_state.username)
        if not batches:
            st.markdown("""
            <div style="text-align:center;padding:60px;color:#374151;">
              <div style="font-size:2rem;margin-bottom:12px;">📭</div>
              <p>No jobs yet — upload URLs in the Bulk Upload tab</p>
            </div>
            """, unsafe_allow_html=True)
        else:
            for b in batches:
                pct     = b.get("progress_pct", 0)
                status  = b.get("status","pending")
                color   = "#10b981" if status=="complete" else "#f59e0b" if status=="running" else "#64748b"
                created = b.get("created_at", datetime.now(timezone.utc))
                if isinstance(created, datetime):
                    created = created.strftime("%Y-%m-%d %H:%M")

                st.markdown(f"""
                <div style="background:#0f0f1e;border:1.5px solid #2a2a45;border-left:3px solid {color};border-radius:12px;padding:16px 20px;margin-bottom:10px;">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
                    <div>
                      <span style="color:#e2e8f0;font-weight:600;font-size:0.88rem;">Batch </span>
                      <code style="background:#0a0a15;color:#a78bfa;padding:2px 8px;border-radius:4px;font-size:0.8rem;">{b['_id']}</code>
                    </div>
                    <span style="background:rgba(0,0,0,0.3);color:{color};padding:2px 10px;border-radius:99px;font-size:0.7rem;font-weight:700;text-transform:uppercase;">{status}</span>
                  </div>
                  <div style="display:flex;gap:24px;margin-bottom:10px;">
                    <span style="color:#94a3b8;font-size:0.8rem;">Total: <b style="color:#e2e8f0">{b.get('total',0):,}</b></span>
                    <span style="color:#94a3b8;font-size:0.8rem;">Done: <b style="color:#10b981">{b.get('done',0):,}</b></span>
                    <span style="color:#94a3b8;font-size:0.8rem;">Failed: <b style="color:#ef4444">{b.get('failed',0):,}</b></span>
                    <span style="color:#94a3b8;font-size:0.8rem;">Created: <b style="color:#e2e8f0">{created}</b></span>
                  </div>
                  <div style="background:#0a0a15;border-radius:99px;height:6px;overflow:hidden;">
                    <div style="background:linear-gradient(90deg,#7c3aed,#a78bfa);height:6px;border-radius:99px;width:{pct}%;transition:width 0.3s;"></div>
                  </div>
                  <p style="color:#475569;font-size:0.72rem;margin-top:6px;">{pct}% complete</p>
                </div>
                """, unsafe_allow_html=True)

    # ── Schedule tab ─────────────────────────────────────────
    with tab_schedule:
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        section_header("Create Scheduled Scrape")

        import uuid as _uuid
        from scheduler import save_schedule, load_schedules, delete_schedule

        col1, col2 = st.columns(2)
        with col1:
            job_name  = st.text_input("Job Name", placeholder="e.g. Daily MBA URLs")
            frequency = st.selectbox("Frequency", ["daily", "hourly", "every_6h", "every_12h", "weekly"])
            run_time  = st.text_input("Run Time (HH:MM)", value="09:00", help="24-hour format")
        with col2:
            urls_input = st.text_area("URLs to scrape (one per line)", height=150, placeholder="https://example.com\nhttps://example2.com")

        if st.button("Create Schedule", key="create_schedule"):
            urls = [u.strip() for u in urls_input.strip().splitlines() if u.strip()]
            if not job_name:
                st.error("Please enter a job name.")
            elif not urls:
                st.error("Please enter at least one URL.")
            else:
                job = {
                    "job_id":    str(_uuid.uuid4())[:8],
                    "name":      job_name,
                    "frequency": frequency,
                    "run_time":  run_time,
                    "urls":      urls,
                    "active":    True,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "run_count":  0,
                    "username":  st.session_state.username,
                }
                save_schedule(job)
                st.success(f"Schedule '{job_name}' created! Run `python scheduler.py` in terminal to activate.")

        st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)
        section_header("Active Schedules")

        jobs = load_schedules()
        if not jobs:
            st.info("No scheduled jobs yet. Create one above!")
        else:
            for job in jobs:
                with st.expander(f"{job.get('name')} — {job.get('frequency')} at {job.get('run_time', '')}"):
                    st.write(f"**Job ID:** `{job.get('job_id')}`")
                    st.write(f"**URLs:** {len(job.get('urls', []))} URLs")
                    st.write(f"**Last run:** {job.get('last_run', 'Never')}")
                    st.write(f"**Last success:** {job.get('last_success', 0)} | **Last failed:** {job.get('last_failed', 0)}")
                    st.write(f"**Total runs:** {job.get('run_count', 0)}")
                    if st.button(f"Delete", key=f"del_{job.get('job_id')}"):
                        delete_schedule(job.get("job_id"))
                        st.success("Schedule deleted!")
                        st.rerun()

        # ── Webhooks ──────────────────────────────────────────
        st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
        section_header("Webhooks")
        st.markdown("<p style='color:#64748b;font-size:0.82rem;margin-bottom:12px;'>Get notified in Slack, Discord, or your own server when scrape jobs finish.</p>", unsafe_allow_html=True)

        from webhooks import add_webhook, list_webhooks, delete_webhook, test_webhook

        wh1, wh2 = st.columns([3, 1])
        with wh1:
            webhook_url = st.text_input("Webhook URL", placeholder="https://hooks.slack.com/... or Discord webhook URL", key="webhook_url", label_visibility="collapsed")
        with wh2:
            webhook_name = st.text_input("Name", placeholder="My Slack", key="webhook_name", label_visibility="collapsed")

        wc1, wc2 = st.columns(2)
        with wc1:
            if st.button("Add Webhook", key="add_webhook"):
                if webhook_url:
                    add_webhook(webhook_url, webhook_name, "job_complete", st.session_state.username)
                    st.success("Webhook added! Auto-detects Slack/Discord.")
                    st.rerun()
                else:
                    st.error("Enter a webhook URL.")
        with wc2:
            if st.button("Test Webhook", key="test_webhook"):
                if webhook_url:
                    with st.spinner("Sending test..."):
                        if test_webhook(webhook_url):
                            st.success("Test sent! Check your Slack/Discord.")
                        else:
                            st.error("Test failed — check the URL.")
                else:
                    st.error("Enter a webhook URL.")

        existing_hooks = list_webhooks(st.session_state.username)
        if existing_hooks:
            for hook in existing_hooks:
                hc1, hc2 = st.columns([5, 1])
                with hc1:
                    st.markdown(f"<div style='background:#0f0f1e;border:1px solid #2a2a45;border-radius:8px;padding:10px 14px;margin-bottom:6px;'><span style='color:#a78bfa;font-weight:600;font-size:0.82rem;'>{hook.get('name')}</span><br><span style='color:#64748b;font-size:0.72rem;word-break:break-all;'>{hook.get('url','')[:60]}... · fired {hook.get('fire_count',0)}×</span></div>", unsafe_allow_html=True)
                with hc2:
                    if st.button("✕", key=f"delhook_{hook.get('hook_id')}"):
                        delete_webhook(hook.get("hook_id"))
                        st.rerun()

    # ── Sitemap Crawler tab ───────────────────────────────────
    with tab_sitemap:
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        section_header("Sitemap Crawler")
        st.markdown("<p style='color:#64748b;font-size:0.84rem;margin-bottom:16px;'>Enter a domain — automatically finds all URLs from its sitemap and scrapes them.</p>", unsafe_allow_html=True)

        sm_col1, sm_col2 = st.columns([3, 1])
        with sm_col1:
            sitemap_domain = st.text_input("Domain", placeholder="https://example.com", key="sitemap_domain", label_visibility="collapsed")
        with sm_col2:
            max_urls = st.number_input("Max URLs", min_value=10, max_value=10000, value=100, step=10, key="sitemap_max")

        crawl_clicked = st.button("Find & Scrape URLs from Sitemap", key="sitemap_crawl")

        if crawl_clicked and sitemap_domain:
            with st.spinner("Fetching sitemap..."):
                try:
                    import requests as _req
                    from bs4 import BeautifulSoup as _BS
                    from urllib.parse import urlparse as _up

                    base = sitemap_domain.rstrip("/")
                    if not base.startswith("http"):
                        base = "https://" + base

                    # Try common sitemap locations
                    sitemap_urls_to_try = [
                        f"{base}/sitemap.xml",
                        f"{base}/sitemap_index.xml",
                        f"{base}/sitemap-index.xml",
                        f"{base}/sitemap/sitemap.xml",
                        f"{base}/robots.txt",
                    ]

                    found_urls = []
                    sitemap_found = False

                    for sitemap_url in sitemap_urls_to_try:
                        try:
                            r = _req.get(sitemap_url, timeout=10, headers={"User-Agent": "Mozilla/5.0"}, verify=False)
                            if r.status_code != 200:
                                continue

                            if "robots.txt" in sitemap_url:
                                # Extract sitemap URL from robots.txt
                                for line in r.text.splitlines():
                                    if line.lower().startswith("sitemap:"):
                                        sm = line.split(":",1)[1].strip()
                                        r2 = _req.get(sm, timeout=10, headers={"User-Agent":"Mozilla/5.0"}, verify=False)
                                        if r2.status_code == 200:
                                            soup = _BS(r2.text, "xml")
                                            locs = [t.text.strip() for t in soup.find_all("loc")]
                                            found_urls.extend(locs)
                                            sitemap_found = True
                                            break
                            else:
                                soup = _BS(r.text, "xml")
                                # Handle sitemap index (links to other sitemaps)
                                sitemaps = soup.find_all("sitemap")
                                if sitemaps:
                                    for sm in sitemaps[:5]:
                                        loc = sm.find("loc")
                                        if loc:
                                            r2 = _req.get(loc.text.strip(), timeout=10, headers={"User-Agent":"Mozilla/5.0"}, verify=False)
                                            if r2.status_code == 200:
                                                soup2 = _BS(r2.text, "xml")
                                                locs = [t.text.strip() for t in soup2.find_all("loc")]
                                                found_urls.extend(locs)
                                    sitemap_found = True
                                else:
                                    locs = [t.text.strip() for t in soup.find_all("loc")]
                                    if locs:
                                        found_urls.extend(locs)
                                        sitemap_found = True
                            if sitemap_found:
                                break
                        except Exception:
                            continue

                    # Deduplicate and limit
                    found_urls = list(dict.fromkeys(found_urls))[:max_urls]

                    if not found_urls:
                        st.error("No sitemap found or sitemap is empty. Try entering the full sitemap URL directly.")
                    else:
                        st.success(f"Found {len(found_urls)} URLs in sitemap!")

                        # Show preview
                        with st.expander(f"Preview — {len(found_urls)} URLs found", expanded=True):
                            for u in found_urls[:20]:
                                st.markdown(f"<p style='font-family:monospace;font-size:0.76rem;color:#60a5fa;padding:3px 0;margin:0;'>{u}</p>", unsafe_allow_html=True)
                            if len(found_urls) > 20:
                                st.caption(f"... and {len(found_urls)-20} more")

                        # Save to txt for download
                        urls_txt = "\n".join(found_urls).encode()
                        c1, c2 = st.columns(2)
                        with c1:
                            st.download_button("Download URLs (.txt)", urls_txt, f"sitemap_{_up(base).netloc}.txt", "text/plain")
                        with c2:
                            if st.button("Scrape All These URLs", key="scrape_sitemap_urls"):
                                st.session_state["sitemap_urls_to_scrape"] = found_urls
                                st.info(f"Go to Quick Scrape tab — {len(found_urls)} URLs ready to scrape!")

                except Exception as e:
                    st.error(f"Error: {e}")

    # ── Dashboard tab ─────────────────────────────────────────
    with tab_dashboard:
        import plotly.express as px
        import plotly.graph_objects as go
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        section_header("Usage Dashboard")

        # ── Top metrics ───────────────────────────────────────
        total   = scraped_collection.count_documents({})
        success = scraped_collection.count_documents({"title": {"$exists": True, "$ne": None}})
        failed  = total - success

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Scraped", f"{total:,}")
        m2.metric("Success", f"{success:,}")
        m3.metric("Failed", f"{failed:,}")
        m4.metric("Success Rate", f"{round(success/total*100) if total else 0}%")

        st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

        col1, col2 = st.columns(2)

        # ── URLs scraped per day ──────────────────────────────
        with col1:
            section_header("URLs Scraped Per Day")
            pipeline = [
                {"$match": {"scraped_at": {"$exists": True}}},
                {"$group": {
                    "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$scraped_at"}},
                    "count": {"$sum": 1}
                }},
                {"$sort": {"_id": 1}},
                {"$limit": 30}
            ]
            try:
                daily = list(scraped_collection.aggregate(pipeline))
                if daily:
                    df_daily = pd.DataFrame(daily).rename(columns={"_id": "Date", "count": "URLs"})
                    fig = px.bar(df_daily, x="Date", y="URLs",
                        color_discrete_sequence=["#7c3aed"],
                        template="plotly_dark")
                    fig.update_layout(
                        paper_bgcolor="#0f0f1e",
                        plot_bgcolor="#0f0f1e",
                        font_color="#e2e8f0",
                        margin=dict(l=0, r=0, t=10, b=0),
                        height=280,
                    )
                    st.plotly_chart(fig, use_container_width=True)
                else:
                    st.info("No data yet")
            except Exception:
                st.info("Scrape some URLs to see the chart")

        # ── Methods used ─────────────────────────────────────
        with col2:
            section_header("Methods Used")
            method_pipeline = [
                {"$group": {"_id": "$method", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}},
                {"$limit": 10}
            ]
            try:
                methods = list(scraped_collection.aggregate(method_pipeline))
                if methods:
                    df_methods = pd.DataFrame(methods).rename(columns={"_id": "Method", "count": "Count"})
                    df_methods = df_methods[df_methods["Method"].notna()]
                    fig2 = px.pie(df_methods, values="Count", names="Method",
                        color_discrete_sequence=px.colors.sequential.Purp,
                        template="plotly_dark")
                    fig2.update_layout(
                        paper_bgcolor="#0f0f1e",
                        font_color="#e2e8f0",
                        margin=dict(l=0, r=0, t=10, b=0),
                        height=280,
                        showlegend=True,
                        legend=dict(font=dict(size=10))
                    )
                    st.plotly_chart(fig2, use_container_width=True)
                else:
                    st.info("No data yet")
            except Exception:
                st.info("Scrape some URLs to see the chart")

        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

        col3, col4 = st.columns(2)

        # ── Top domains scraped ───────────────────────────────
        with col3:
            section_header("Top Domains")
            domain_pipeline = [
                {"$match": {"url": {"$ne": None}}},
                {"$group": {
                    "_id": {"$arrayElemAt": [{"$split": [{"$arrayElemAt": [{"$split": ["$url", "//"]}, 1]}, "/"]}, 0]},
                    "count": {"$sum": 1}
                }},
                {"$sort": {"count": -1}},
                {"$limit": 10}
            ]
            try:
                domains_data = list(scraped_collection.aggregate(domain_pipeline))
                if domains_data:
                    df_dom = pd.DataFrame(domains_data).rename(columns={"_id": "Domain", "count": "URLs"})
                    df_dom = df_dom[df_dom["Domain"].notna()]
                    fig3 = px.bar(df_dom, x="URLs", y="Domain", orientation="h",
                        color_discrete_sequence=["#6d28d9"],
                        template="plotly_dark")
                    fig3.update_layout(
                        paper_bgcolor="#0f0f1e",
                        plot_bgcolor="#0f0f1e",
                        font_color="#e2e8f0",
                        margin=dict(l=0, r=0, t=10, b=0),
                        height=280,
                        yaxis=dict(autorange="reversed")
                    )
                    st.plotly_chart(fig3, use_container_width=True)
                else:
                    st.info("No data yet")
            except Exception:
                st.info("Scrape some URLs to see the chart")

        # ── Emails found ──────────────────────────────────────
        with col4:
            section_header("Emails Found")
            try:
                total_emails = sum(
                    len(d.get("emails", []))
                    for d in scraped_collection.find({}, {"emails": 1})
                    if d.get("emails")
                )
                pages_with_emails = scraped_collection.count_documents({"emails": {"$exists": True, "$ne": []}})
                st.markdown(f"""
                <div style="background:#0f0f1e;border:1.5px solid #2a2a45;border-radius:12px;padding:24px;text-align:center;">
                    <div style="color:#34d399;font-size:2.5rem;font-weight:700;">{total_emails:,}</div>
                    <div style="color:#64748b;font-size:0.8rem;margin-top:4px;">Total Emails Extracted</div>
                    <div style="margin-top:16px;padding-top:16px;border-top:1px solid #2a2a45;">
                        <div style="color:#a78bfa;font-size:1.5rem;font-weight:700;">{pages_with_emails:,}</div>
                        <div style="color:#64748b;font-size:0.8rem;margin-top:4px;">Pages with Emails</div>
                    </div>
                </div>
                """, unsafe_allow_html=True)
            except Exception:
                st.info("Scrape some URLs to see stats")

        # ── Method Health ──────────────────────────────────────
        # Verifies every technique in scraper.METHOD_REGISTRY against a
        # real canary URL so "19 methods" is a checked number, not a
        # marketing one — a method that quietly stops working shows up
        # red here instead of padding the headline count.
        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        section_header("Method Health", subtitle="Live check — not a marketing count")

        from db import method_health_collection
        health_doc = method_health_collection.find_one({"_id": "latest"})

        hc1, hc2 = st.columns([4, 1])
        with hc2:
            run_check = st.button("Run Health Check", key="run_health_check", use_container_width=True)

        if run_check:
            with st.spinner(f"Testing all {TOTAL_METHOD_COUNT} methods against live canary URLs — this opens real browsers and a Tor connection, expect ~30-60s..."):
                from scraper import check_method_health
                results   = check_method_health()
                checked_at = datetime.now(timezone.utc)
                method_health_collection.update_one(
                    {"_id": "latest"},
                    {"$set": {"results": results, "checked_at": checked_at}},
                    upsert=True,
                )
                health_doc = {"results": results, "checked_at": checked_at}
            st.rerun()

        if not health_doc or not health_doc.get("results"):
            st.info("Not run yet — click **Run Health Check** to verify every method against a live target.")
        else:
            results    = health_doc["results"]
            checked_at = health_doc.get("checked_at")
            passing    = sum(1 for r in results if r["status"] == "pass")
            with hc1:
                age = ""
                if checked_at:
                    if checked_at.tzinfo is None:
                        checked_at = checked_at.replace(tzinfo=timezone.utc)
                    mins_ago = int((datetime.now(timezone.utc) - checked_at).total_seconds() // 60)
                    age = f" · checked {mins_ago}m ago" if mins_ago < 60 else f" · checked {mins_ago // 60}h ago"
                color = "#34d399" if passing == len(results) else ("#f59e0b" if passing >= len(results) * 0.6 else "#f87171")
                st.markdown(
                    f'<div style="display:flex;align-items:center;gap:10px;height:100%;">'
                    f'<span style="font-size:1.3rem;font-weight:800;color:{color};font-family:Lexend,sans-serif;">{passing}/{len(results)}</span>'
                    f'<span style="color:#64748b;font-size:0.85rem;">methods live{age}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

            badge_html = ""
            for r in results:
                ok = r["status"] == "pass"
                bg, fg, border = ("#0f2a1c", "#34d399", "#1e4d33") if ok else ("#2a1414", "#f87171", "#4d1e1e")
                dot = "●"
                title = f'{r["label"]} — {r["latency_ms"]}ms' + (f' — {r["error"]}' if r.get("error") else "")
                badge_html += (
                    f'<span title="{title}" style="display:inline-flex;align-items:center;gap:6px;'
                    f'background:{bg};color:{fg};border:1px solid {border};border-radius:99px;'
                    f'padding:5px 12px;font-size:0.76rem;font-weight:600;">'
                    f'<span style="font-size:0.6rem;">{dot}</span>{r["key"]}</span>'
                )
            st.markdown(
                f'<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:14px;">{badge_html}</div>',
                unsafe_allow_html=True,
            )
            failing = [r for r in results if r["status"] != "pass"]
            if failing:
                with st.expander(f"{len(failing)} method(s) currently degraded — why"):
                    for r in failing:
                        st.markdown(f"**{r['key']}** ({r['label']}) — {r['error'] or 'unknown error'}")

    # ── Advanced tab (selectors / pagination / login) ─────────
    with tab_advanced:
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

        adv_mode = st.radio(
            "Mode",
            ["Custom Selectors", "Pagination", "Login (Cookies)"],
            horizontal=True, key="adv_mode", label_visibility="collapsed"
        )

        # ── Custom Selectors ──────────────────────────────────
        if adv_mode == "Custom Selectors":
            section_header("Custom CSS Selectors")
            st.markdown("<p style='color:#64748b;font-size:0.82rem;margin-bottom:12px;'>Extract only the exact fields you want using CSS selectors. e.g. <code>.price</code>, <code>h1</code>, <code>#title</code></p>", unsafe_allow_html=True)

            sel_url = st.text_input("URL", placeholder="https://quotes.toscrape.com", key="sel_url")
            st.markdown("<p style='color:#94a3b8;font-size:0.78rem;margin:8px 0 4px;'>Define fields (name → CSS selector):</p>", unsafe_allow_html=True)

            if "sel_fields" not in st.session_state:
                st.session_state.sel_fields = [{"name": "", "selector": ""} for _ in range(3)]

            for idx in range(len(st.session_state.sel_fields)):
                fc1, fc2 = st.columns(2)
                with fc1:
                    st.session_state.sel_fields[idx]["name"] = st.text_input(
                        f"Field name {idx+1}", value=st.session_state.sel_fields[idx]["name"],
                        placeholder="e.g. price", key=f"selname_{idx}", label_visibility="collapsed")
                with fc2:
                    st.session_state.sel_fields[idx]["selector"] = st.text_input(
                        f"Selector {idx+1}", value=st.session_state.sel_fields[idx]["selector"],
                        placeholder="e.g. .price", key=f"selsel_{idx}", label_visibility="collapsed")

            ac1, ac2 = st.columns([1,1])
            with ac1:
                if st.button("+ Add Field", key="add_sel_field"):
                    st.session_state.sel_fields.append({"name":"","selector":""})
                    st.rerun()
            with ac2:
                run_sel = st.button("Extract", key="run_selectors")

            if run_sel and sel_url:
                selectors = {f["name"]: f["selector"] for f in st.session_state.sel_fields if f["name"] and f["selector"]}
                if not selectors:
                    st.warning("Define at least one field + selector.")
                else:
                    with st.spinner("Extracting..."):
                        from scraper import scrape_with_selectors
                        u = sel_url if sel_url.startswith("http") else "https://"+sel_url
                        result = scrape_with_selectors(u, selectors)
                        if result.get("success"):
                            st.success(f"Extracted via {result.get('method')}")
                            ext = result.get("extracted", {})
                            max_len = max((len(v) for v in ext.values()), default=0)
                            rows = []
                            for i in range(max_len):
                                row = {}
                                for field, vals in ext.items():
                                    row[field] = vals[i] if i < len(vals) else ""
                                rows.append(row)
                            if rows:
                                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
                                import json as _json
                                st.download_button("Download JSON", _json.dumps(ext, indent=2, ensure_ascii=False).encode(),
                                    "extracted.json", "application/json")
                            else:
                                st.info("No matches found for those selectors.")
                        else:
                            st.error(result.get("message","Failed"))

        # ── Pagination ────────────────────────────────────────
        elif adv_mode == "Pagination":
            section_header("Pagination Scraper")
            st.markdown("<p style='color:#64748b;font-size:0.82rem;margin-bottom:12px;'>Auto-follows 'Next' links to scrape multiple pages of a listing.</p>", unsafe_allow_html=True)

            pg_url = st.text_input("Start URL", placeholder="https://quotes.toscrape.com", key="pg_url")
            pc1, pc2 = st.columns(2)
            with pc1:
                pg_max = st.number_input("Max pages", min_value=1, max_value=50, value=5, key="pg_max")
            with pc2:
                pg_selector = st.text_input("Next-button selector (optional)", placeholder="e.g. .next a", key="pg_sel")

            if st.button("Scrape All Pages", key="run_pagination") and pg_url:
                with st.spinner(f"Scraping up to {pg_max} pages..."):
                    from scraper import scrape_paginated
                    u = pg_url if pg_url.startswith("http") else "https://"+pg_url
                    result = scrape_paginated(u, max_pages=int(pg_max), next_selector=pg_selector or None)
                    if result.get("success"):
                        st.success(f"Scraped {result.get('pages_scraped')} pages!")
                        for pg in result.get("results", []):
                            with st.expander(f"Page {pg.get('page')} — {pg.get('title','')[:50]} ({len(pg.get('paragraphs',[]))} paras, {len(pg.get('links',[]))} links)"):
                                for h in pg.get("headings", [])[:8]:
                                    st.markdown(f"<p style='color:#e2e8f0;font-size:0.82rem;margin:2px 0;'>• {h}</p>", unsafe_allow_html=True)
                        # Combined export
                        import json as _json
                        all_data = [{"page":p.get("page"),"url":p.get("url"),"title":p.get("title"),
                                     "headings":p.get("headings"),"paragraphs":p.get("paragraphs"),
                                     "links":p.get("links")} for p in result.get("results",[])]
                        st.download_button("Download All Pages (JSON)", _json.dumps(all_data, indent=2, ensure_ascii=False).encode(),
                            "paginated_results.json", "application/json")
                    else:
                        st.error("Could not scrape — check the URL.")

        # ── Login / Cookies ───────────────────────────────────
        else:
            section_header("Login / Cookie Scraping")
            st.markdown("<p style='color:#64748b;font-size:0.82rem;margin-bottom:12px;'>Scrape pages behind a login by pasting your browser cookies. <br>Get cookies: DevTools (F12) → Application → Cookies → copy as <code>key=value; key2=value2</code></p>", unsafe_allow_html=True)

            ck_url = st.text_input("URL (behind login)", placeholder="https://example.com/dashboard", key="ck_url")
            ck_cookies = st.text_area("Cookies", placeholder="session_id=abc123; auth_token=xyz789", height=80, key="ck_cookies")

            if st.button("Scrape with Cookies", key="run_cookies") and ck_url and ck_cookies:
                with st.spinner("Scraping with your session..."):
                    from scraper import scrape_with_cookies
                    u = ck_url if ck_url.startswith("http") else "https://"+ck_url
                    result = scrape_with_cookies(u, ck_cookies)
                    if result.get("success"):
                        st.success(f"Scraped successfully! Title: {result.get('title','')}")
                        st.markdown(f"**Headings:** {len(result.get('headings',[]))} | **Paragraphs:** {len(result.get('paragraphs',[]))} | **Links:** {len(result.get('links',[]))}")
                        for p in result.get("paragraphs", [])[:10]:
                            st.markdown(f"<p style='color:#94a3b8;font-size:0.82rem;border-left:2px solid #7c3aed;padding-left:10px;margin:6px 0;'>{p}</p>", unsafe_allow_html=True)
                    else:
                        st.error(result.get("message","Failed — cookies may be invalid/expired."))

    # ── Monitor tab (change detection) ────────────────────────
    with tab_monitor:
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        section_header("Page Change Monitor")
        st.markdown("<p style='color:#64748b;font-size:0.84rem;margin-bottom:16px;'>Watch URLs for content changes. Each time you scrape a watched URL, NexScrape detects if it changed.</p>", unsafe_allow_html=True)

        from change_detector import add_watch, list_watches, delete_watch, get_history

        mw1, mw2 = st.columns([4, 1])
        with mw1:
            watch_url = st.text_input("URL to watch", placeholder="https://example.com/pricing", key="watch_url", label_visibility="collapsed")
        with mw2:
            if st.button("Watch", key="add_watch_btn"):
                if watch_url:
                    add_watch(watch_url, st.session_state.username)
                    st.success("Now watching!")
                    st.rerun()

        watches = list_watches(st.session_state.username)
        if not watches:
            st.info("No URLs being watched yet. Add one above, then scrape it to track changes.")
        else:
            for w in watches:
                last_checked = w.get("last_checked")
                if isinstance(last_checked, datetime):
                    last_checked = last_checked.strftime("%m/%d %H:%M")
                changes = w.get("change_count", 0)
                badge_color = "#f59e0b" if changes > 0 else "#10b981"
                with st.expander(f"{w.get('url','')[:60]} — {changes} change(s) detected"):
                    st.markdown(f"<span style='color:{badge_color};font-size:0.8rem;'>Changes detected: <b>{changes}</b></span>", unsafe_allow_html=True)
                    st.write(f"**Last checked:** {last_checked or 'Never — scrape it to start'}")
                    hist = get_history(w.get("url"), st.session_state.username)
                    if hist:
                        st.markdown("**Change history:**")
                        for h in hist:
                            ca = h.get("changed_at")
                            if isinstance(ca, datetime):
                                ca = ca.strftime("%m/%d %H:%M")
                            st.markdown(f"<p style='color:#94a3b8;font-size:0.78rem;padding:4px 0;border-bottom:1px solid #1a1a2e;'>🔄 {ca} — {h.get('title','')[:50]}</p>", unsafe_allow_html=True)
                    if st.button("Stop Watching", key=f"delwatch_{w.get('watch_id')}"):
                        delete_watch(w.get("watch_id"))
                        st.rerun()

    # ── API Keys tab ──────────────────────────────────────────
    with tab_keys:
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        section_header("Change Password")
        cp1, cp2, cp3 = st.columns(3)
        with cp1:
            cur_pw = st.text_input("Current password", type="password", key="cp_cur")
        with cp2:
            new_pw = st.text_input("New password", type="password", key="cp_new",
                                    placeholder="8+ characters, letters & numbers")
        with cp3:
            new_pw2 = st.text_input("Confirm new password", type="password", key="cp_new2")
        if st.button("Change Password", key="btn_change_pw"):
            if not cur_pw or not new_pw:
                st.error("Fill all fields.")
            elif new_pw != new_pw2:
                st.error("New passwords don't match.")
            else:
                from auth import reset_password
                ok, msg = reset_password(st.session_state.username, cur_pw, new_pw)
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)

        st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)
        section_header("API Keys")
        st.markdown("<p style='color:#64748b;font-size:0.84rem;margin-bottom:16px;'>Generate keys to use the NexScrape REST API from your own code. Start the API with: <code>uvicorn api:app --port 8000</code></p>", unsafe_allow_html=True)

        from api_keys import generate_key, list_keys, revoke_key

        kc1, kc2 = st.columns([3, 1])
        with kc1:
            key_name = st.text_input("Key name", placeholder="e.g. My Production App", key="key_name", label_visibility="collapsed")
        with kc2:
            if st.button("Generate Key", key="gen_key_btn"):
                new_key = generate_key(st.session_state.username, key_name or "Default")
                st.session_state["new_key"] = new_key

        if st.session_state.get("new_key"):
            st.success("New API key generated — copy it now, it won't be shown in full again!")
            st.code(st.session_state["new_key"], language="text")
            st.session_state["new_key"] = None

        user_keys = list_keys(st.session_state.username)
        if user_keys:
            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            for k in user_keys:
                kr1, kr2 = st.columns([5, 1])
                with kr1:
                    st.markdown(f"<div style='background:#0f0f1e;border:1px solid #2a2a45;border-radius:8px;padding:10px 14px;margin-bottom:6px;'><span style='color:#a78bfa;font-weight:600;font-size:0.82rem;'>{k.get('name')}</span><br><code style='color:#64748b;font-size:0.74rem;'>{k.get('masked')}</code> · used {k.get('use_count',0)}×</div>", unsafe_allow_html=True)
                with kr2:
                    if st.button("Revoke", key=f"revoke_{k.get('key')}"):
                        revoke_key(k.get("key"))
                        st.rerun()

        # Usage example
        st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)
        section_header("Usage Example")
        st.code('''import requests

resp = requests.post(
    "http://localhost:8000/scrape",
    headers={"Authorization": "Bearer nxs_your_key_here"},
    json={"urls": ["https://example.com"]}
)
print(resp.json())''', language="python")

    # ── Two-column layout (Quick Scrape tab) ──────────────────
    with tab_scrape:
      st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
      left_col, right_col = st.columns([1, 1.7], gap="large")

      with left_col:
        st.markdown("<div style='padding:0 0 0 32px'>", unsafe_allow_html=True)

        # URL input label
        st.markdown("""
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;">
          <p style="font-size:0.8rem;font-weight:700;color:#cbd5e1;letter-spacing:0.04em;text-transform:uppercase;margin:0;">Target URLs</p>
          <span style="font-size:0.72rem;color:#475569;">up to 50 · use Bulk for more</span>
        </div>
        """, unsafe_allow_html=True)

        raw = st.text_area("URLs", label_visibility="collapsed", height=200,
            placeholder="https://quotes.toscrape.com\nhttps://wikipedia.org/wiki/Singapore\nhttps://news.ycombinator.com",
            key="url_input")

        # Force method selector (value read via st.session_state.force_method)
        # Options come straight from FORCEABLE_METHODS so this list can never
        # drift out of sync with what scraper.py actually supports.
        st.selectbox(
            "Scraping Method",
            ["Auto (recommended)"] + FORCEABLE_METHODS,
            key="force_method",
            help=f"Auto tries all {TOTAL_METHOD_COUNT} methods automatically. Choose a specific method to force it."
        )

        c1, c2 = st.columns([3, 1])
        with c1: scrape_clicked = st.button("Start Scraping", key="scrape_btn")
        with c2:
            if st.button("Clear", key="clear_btn"):
                st.session_state.results = []
                st.session_state.open_cards = {}
                st.session_state.scraping = False
                st.rerun()

        if scrape_clicked:
            st.session_state.results = []
            st.session_state.open_cards = {}
            st.session_state.scraping = True

        # Stats
        if st.session_state.results and not st.session_state.get("scraping", False):
            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            res = st.session_state.results
            ok  = sum(1 for r in res if r.get("success"))
            m1, m2, m3 = st.columns(3)
            m1.metric("Total", len(res))
            m2.metric("Success", ok)
            m3.metric("Failed", len(res) - ok)

            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            section_header("Export Results")
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            e1, e2, e3 = st.columns(3)
            with e1:
                st.download_button("CSV", to_csv(res), f"nexscrape_{ts}.csv", "text/csv")
            with e2:
                st.download_button("Excel", to_excel(res), f"nexscrape_{ts}.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            with e3:
                st.download_button("JSON", to_json(res), f"nexscrape_{ts}.json", "application/json")

        # History with Search & Filter
        st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)
        total_scraped = scraped_collection.count_documents({})
        section_header(f"Scrape History — {total_scraped} total saved")

        # ── Search & Filter controls ──────────────────────────
        sc1, sc2, sc3 = st.columns([3, 1, 1])
        with sc1:
            search_query = st.text_input("Search", placeholder="Search by URL, title, or domain...", label_visibility="collapsed", key="history_search")
        with sc2:
            filter_status = st.selectbox("Status", ["All", "SUCCESS", "FAILED"], key="history_status", label_visibility="collapsed")
        with sc3:
            sort_by = st.selectbox("Sort", ["Newest", "Oldest"], key="history_sort", label_visibility="collapsed")

        # ── Build MongoDB query ───────────────────────────────
        query = {}
        if search_query:
            query["$or"] = [
                {"url":   {"$regex": search_query, "$options": "i"}},
                {"title": {"$regex": search_query, "$options": "i"}},
            ]
        if filter_status == "SUCCESS":
            query["title"] = {"$exists": True, "$nin": [None, ""]}
        elif filter_status == "FAILED":
            query["$or"] = [{"title": None}, {"title": ""}]

        sort_dir = -1 if sort_by == "Newest" else 1
        matched  = scraped_collection.count_documents(query)

        docs = list(scraped_collection.find(
            query, {"_id":0,"html":0,"markdown":0,"header_html":0,"body_html":0,"footer_html":0}
        ).sort("scraped_at", sort_dir).limit(50))

        if search_query or filter_status != "All":
            st.caption(f"Showing {len(docs)} of {matched} matching results")

        if docs:
            for d in docs:
                if isinstance(d.get("scraped_at"), datetime):
                    d["scraped_at"] = d["scraped_at"].strftime("%m/%d %H:%M")
                if "status" not in d or not d.get("status"):
                    d["status"] = "SUCCESS" if d.get("title") else "FAILED"
                if "scrape_method" not in d or not d.get("scrape_method"):
                    d["scrape_method"] = d.get("method", "unknown")
            rows = []
            for d in docs:
                rows.append({
                    "URL":    (d.get("url") or "")[:50] + "…" if len(d.get("url") or "") > 50 else (d.get("url") or ""),
                    "Status": d.get("status","SUCCESS"),
                    "Method": d.get("scrape_method", d.get("method","unknown")),
                    "Title":  ((d.get("title") or "")[:40] + "…") if len(d.get("title") or "") > 40 else (d.get("title") or ""),
                    "Emails": len(d.get("emails", [])),
                    "Time":   d.get("scraped_at",""),
                })
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True, height=400)

            # Export search results
            if docs:
                import json
                export_data = json.dumps([{
                    "url": d.get("url",""), "title": d.get("title",""),
                    "method": d.get("method",""), "scraped_at": str(d.get("scraped_at","")),
                    "emails": d.get("emails",[]), "phones": d.get("phones",[]),
                } for d in docs], indent=2).encode()
                st.download_button("Export Search Results (JSON)", export_data,
                    f"nexscrape_search_{search_query or 'all'}.json", "application/json",
                    width='stretch')
        else:
            st.markdown("<p style='color:#374151;font-size:0.82rem;text-align:center;padding:16px 0;'>No results found</p>", unsafe_allow_html=True)

        st.markdown("</div>", unsafe_allow_html=True)

    # ── Right panel ───────────────────────────────────────────
    with right_col:
        st.markdown("<div style='padding:0 32px 0 0'>", unsafe_allow_html=True)

        if scrape_clicked:
            valid, bad = parse_urls(raw)
            if bad:
                st.error(f"Invalid URLs: {', '.join(bad)}")
            elif not valid:
                st.warning("Please enter at least one URL.")
            else:
                # ── Duplicate detection ───────────────────────
                from datetime import timedelta
                cutoff      = datetime.now(timezone.utc) - timedelta(days=7)
                recent_urls = set(
                    d['url'] for d in scraped_collection.find(
                        {"scraped_at": {"$gte": cutoff}, "url": {"$ne": None}},
                        {"url": 1}
                    ) if d.get('url')
                )
                dupes  = [u for u in valid if u in recent_urls]
                if dupes:
                    st.info(f"ℹ️ {len(dupes)} URL(s) already scraped in the last 7 days — will use cached results.")
                st.session_state.results = []
                st.session_state.open_cards = {}

                section_header("Live Progress")
                prog     = st.progress(0)
                log_slot = st.empty()
                logs     = []

                # ── Phase 1: Parallel scraping ─────────────────
                selected_method = st.session_state.get("force_method", "Auto (recommended)")
                if selected_method != "Auto (recommended)":
                    logs.append(f"Scraping {len(valid)} URLs using forced method: {selected_method}")
                    # Clear domain predictions so forced method is used
                    from db import scraped_collection as _sc
                    from pymongo import MongoClient
                    from dotenv import load_dotenv
                    import os as _os
                    load_dotenv()
                    _client = MongoClient(_os.getenv("MONGO_URI","mongodb://localhost:27017/"))
                    _db = _client[_os.getenv("DB_NAME","login_app")]
                    from urllib.parse import urlparse as _up
                    for u in valid:
                        domain = _up(u).netloc
                        _db["domain_methods"].update_one(
                            {"domain": domain},
                            {"$set": {"method": selected_method}},
                            upsert=True
                        )
                else:
                    logs.append(f"Scraping {len(valid)} URLs in parallel (up to 20 at once)...")
                log_slot.code("\n".join(logs))
                prog.progress(0.1)

                results_map = _scrape_all_parallel(valid, max_workers=20)

                # ── Phase 2: Save results + log ────────────────
                failed_urls = []
                for i, url in enumerate(valid):
                    data = results_map.get(url, {"success": False, "message": "No result", "status_code": 0})
                    data["url"] = url
                    cached = data.pop("from_cache", False)

                    try:
                        scraped_collection.insert_one(create_scraped_document(data))
                        saved = " · saved"
                    except Exception:
                        saved = ""

                    # ── Change detection ──────────────────────
                    change_note = ""
                    if data.get("success"):
                        try:
                            from change_detector import check_for_change
                            chg = check_for_change(url, data, st.session_state.username)
                            if chg.get("watching") and chg.get("changed"):
                                change_note = "  🔄 CHANGED"
                        except Exception:
                            pass

                    if data["success"]:
                        tag = "CACHE" if cached else data.get('method','?')
                        logs.append(f"OK    [{i+1}/{len(valid)}]  {url}  [{tag}]{saved}{change_note}")
                    else:
                        logs.append(f"FAIL  [{i+1}/{len(valid)}]  {url}  — {data.get('message','failed')[:45]}")
                        failed_urls.append(url)

                    st.session_state.results.append(data)
                    prog.progress(0.1 + 0.7 * (i + 1) / len(valid))
                    log_slot.code("\n".join(logs))

                # ── Phase 3: Auto-retry failed URLs ───────────
                if failed_urls:
                    logs.append(f"\nAuto-retrying {len(failed_urls)} failed URL(s)...")
                    log_slot.code("\n".join(logs))
                    prog.progress(0.85)

                    retry_map = _scrape_all_parallel(failed_urls, max_workers=10)
                    recovered = 0

                    for url in failed_urls:
                        retry_data = retry_map.get(url, {})
                        retry_data["url"] = url
                        if retry_data.get("success"):
                            recovered += 1
                            try:
                                scraped_collection.insert_one(create_scraped_document(retry_data))
                            except Exception:
                                pass
                            # Replace failed result with recovered one
                            for j, r in enumerate(st.session_state.results):
                                if r.get("url") == url:
                                    st.session_state.results[j] = retry_data
                                    break
                            logs.append(f"RECOVERED  {url}  [{retry_data.get('method','?')}]")
                        else:
                            logs.append(f"STILL FAIL  {url}")
                        log_slot.code("\n".join(logs))

                    if recovered:
                        logs.append(f"\nRecovered {recovered} extra URL(s) on retry!")
                        log_slot.code("\n".join(logs))

                prog.progress(1.0)
                ok_n = sum(1 for r in st.session_state.results if r.get("success"))
                st.session_state.scraping = False
                st.success(f"Done — {ok_n} of {len(valid)} URLs scraped successfully")

        # Results cards
        if st.session_state.results:
            st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)
            all_results = st.session_state.results
            total_res   = len(all_results)
            PAGE_SIZE   = 20

            if "result_page" not in st.session_state:
                st.session_state.result_page = 0

            total_pages = max(1, (total_res + PAGE_SIZE - 1) // PAGE_SIZE)
            page        = st.session_state.result_page
            page_start  = page * PAGE_SIZE
            page_end    = min(page_start + PAGE_SIZE, total_res)
            page_results = all_results[page_start:page_end]

            section_header(f"Results — showing {page_start+1}–{page_end} of {total_res}")

            # Pagination controls
            if total_pages > 1:
                pc1, pc2, pc3 = st.columns([1, 2, 1])
                with pc1:
                    if page > 0:
                        if st.button("← Previous", key="prev_page"):
                            st.session_state.result_page -= 1
                            st.rerun()
                with pc2:
                    st.markdown(f"<p style='text-align:center;color:#64748b;font-size:0.8rem;padding-top:8px;'>Page {page+1} of {total_pages}</p>", unsafe_allow_html=True)
                with pc3:
                    if page < total_pages - 1:
                        if st.button("Next →", key="next_page"):
                            st.session_state.result_page += 1
                            st.rerun()

            for i, data in enumerate(page_results):
                i = page_start + i  # real index
                url     = data.get("url","")
                success = data.get("success", False)
                title   = data.get("title") or url
                method  = data.get("method","?")
                short   = title[:54] + ("…" if len(title) > 54 else "")
                color   = "#10b981" if success else "#ef4444"
                bg      = "rgba(16,185,129,0.08)" if success else "rgba(239,68,68,0.08)"
                tag     = "SUCCESS" if success else "FAILED"
                is_open = st.session_state.open_cards.get(i, False)

                st.markdown(f"""
                <div style="background:#0f0f1e;border:1.5px solid #2a2a45;border-left:3px solid {color};border-radius:12px;padding:16px 20px;margin-bottom:6px;">
                  <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
                    <span style="background:{bg};color:{color};padding:2px 10px;border-radius:99px;font-size:0.68rem;font-weight:700;letter-spacing:0.5px;">{tag}</span>
                    <span style="background:rgba(124,58,237,0.08);color:#a78bfa;padding:2px 10px;border-radius:99px;font-size:0.68rem;font-weight:600;">{method}</span>
                  </div>
                  <div style="color:#f1f5f9;font-size:0.88rem;font-weight:500;margin-bottom:4px;line-height:1.4;">{short}</div>
                  <div style="color:#374151;font-size:0.72rem;word-break:break-all;">{url}</div>
                </div>
                """, unsafe_allow_html=True)

                if st.button("Hide Details" if is_open else "View Details", key=f"tog_{i}"):
                    st.session_state.open_cards[i] = not is_open
                    st.rerun()

                if is_open and success:
                    st.markdown(f"""
                    <div style="background:#080810;border:1px solid #2a2a45;border-radius:10px;padding:16px 20px;margin-bottom:8px;">
                      <div style="display:flex;gap:20px;flex-wrap:wrap;">
                        <span style="color:#94a3b8;font-size:0.8rem;">📰 <b style="color:#e2e8f0">{len(data.get('headings',[]))}</b> headings</span>
                        <span style="color:#94a3b8;font-size:0.8rem;">📄 <b style="color:#e2e8f0">{len(data.get('paragraphs',[]))}</b> paragraphs</span>
                        <span style="color:#94a3b8;font-size:0.8rem;">🔗 <b style="color:#e2e8f0">{len(data.get('links',[]))}</b> links</span>
                        <span style="color:#94a3b8;font-size:0.8rem;">🖼️ <b style="color:#e2e8f0">{len(data.get('images',[]))}</b> images</span>
                      </div>
                    </div>
                    """, unsafe_allow_html=True)

                    t1,t2,t3,t4,t5,t6,tSD,t7,t8,t9,t10,t11 = st.tabs([
                        "Headings","Paras","Links","Images",
                        "Emails","Phones","Structured","Screenshot",
                        "Header","Body","Footer","HTML"
                    ])
                    with t1:
                        for h in data.get("headings",[]): st.markdown(f"<p style='color:#e2e8f0;padding:6px 0;border-bottom:1px solid #1a1a2e;margin:0;font-size:0.86rem;'>• {h}</p>", unsafe_allow_html=True)
                    with t2:
                        for p in data.get("paragraphs",[]): st.markdown(f"<p style='color:#94a3b8;font-size:0.84rem;line-height:1.7;border-left:2px solid #7c3aed;padding-left:12px;margin:8px 0;'>{p}</p>", unsafe_allow_html=True)
                    with t3:
                        for lnk in data.get("links",[]): st.markdown(f"<p style='font-family:monospace;font-size:0.76rem;color:#60a5fa;padding:5px 0;border-bottom:1px solid #1a1a2e;margin:0;word-break:break-all;'>{lnk}</p>", unsafe_allow_html=True)
                    with t4:
                        imgs = data.get("images",[])
                        if imgs:
                            cols = st.columns(3)
                            for idx, img in enumerate(imgs[:9]):
                                with cols[idx%3]:
                                    try: st.image(img, use_container_width=True)
                                    except: st.caption(img[-28:])
                        else: st.info("No images found.")
                    with t5:
                        emails = data.get("emails", [])
                        if emails:
                            for email in emails:
                                st.markdown(f"<p style='font-family:monospace;font-size:0.84rem;color:#34d399;padding:6px 0;border-bottom:1px solid #1a1a2e;margin:0;'>✉️  {email}</p>", unsafe_allow_html=True)
                            st.download_button("Download Emails (.txt)", "\n".join(emails).encode(), f"emails_{data.get('url','').split('//')[1][:20]}.txt", "text/plain")
                        else:
                            st.info("No emails found on this page.")
                    with t6:
                        phones = data.get("phones", [])
                        if phones:
                            for phone in phones:
                                st.markdown(f"<p style='font-family:monospace;font-size:0.84rem;color:#a78bfa;padding:6px 0;border-bottom:1px solid #1a1a2e;margin:0;'>📞  {phone}</p>", unsafe_allow_html=True)
                        else:
                            st.info("No phone numbers found on this page.")
                    with tSD:
                        sd = data.get("structured", {})
                        if sd:
                            st.markdown("<p style='color:#64748b;font-size:0.78rem;margin-bottom:10px;'>Clean structured fields auto-extracted from JSON-LD / OpenGraph (like a paid extraction API)</p>", unsafe_allow_html=True)
                            _labels = {
                                "page_type":"Type","author":"Author","published_date":"Published",
                                "modified_date":"Modified","description":"Description","publisher":"Publisher",
                                "price":"Price","currency":"Currency","brand":"Brand","rating":"Rating",
                                "review_count":"Reviews","site_name":"Site Name","og_title":"OG Title",
                                "og_image":"OG Image","keywords":"Keywords","canonical_url":"Canonical URL",
                                "language":"Language",
                            }
                            for k, v in sd.items():
                                label = _labels.get(k, k.replace("_"," ").title())
                                st.markdown(f"<div style='display:flex;padding:7px 0;border-bottom:1px solid #1a1a2e;'><span style='color:#64748b;font-size:0.8rem;width:130px;flex-shrink:0;'>{label}</span><span style='color:#e2e8f0;font-size:0.82rem;word-break:break-word;'>{v}</span></div>", unsafe_allow_html=True)
                            import json as _json
                            st.download_button("Download Structured Data (JSON)",
                                _json.dumps(sd, indent=2, ensure_ascii=False).encode(),
                                f"structured_{data.get('url','').split('//')[-1][:25].replace('/','_')}.json",
                                "application/json", key=f"sd_dl_{i}")
                        else:
                            st.info("No structured data found — this page has no JSON-LD or OpenGraph tags.")
                    with t7:
                        url_for_ss = data.get("url","")
                        if st.button("Take Screenshot", key=f"ss_{i}"):
                            with st.spinner("Taking screenshot..."):
                                from scraper import take_screenshot
                                ss_bytes = take_screenshot(url_for_ss)
                                if ss_bytes:
                                    st.image(ss_bytes, caption=url_for_ss, use_container_width=True)
                                    st.download_button(
                                        "Download Screenshot",
                                        data=ss_bytes,
                                        file_name=f"screenshot_{url_for_ss.split('//')[1][:30].replace('/','_')}.png",
                                        mime="image/png",
                                        width='stretch',
                                    )
                                else:
                                    st.warning("Screenshot failed — site may be blocking headless browsers.")
                        else:
                            st.info("Click 'Take Screenshot' to capture a full-page screenshot of this URL.")
                    with t8: st.code(data.get("header_html") or "No header found.", language="html")
                    with t9:
                        body = data.get("body_html","")
                        st.code(body[:5000] if body else "No body found.", language="html")
                    with t10: st.code(data.get("footer_html") or "No footer found.", language="html")
                    with t11:
                        full = data.get("html","")
                        if full:
                            st.caption(f"Full HTML — {len(full):,} characters")
                            st.code(full[:10000], language="html")
                            if len(full) > 10000:
                                st.caption(f"Showing first 10,000 of {len(full):,} chars")
                            url_slug = data.get("url","page").split("//")[-1].replace("/","_")[:40]
                            st.download_button(
                                "Download Full HTML",
                                data=full.encode("utf-8"),
                                file_name=f"{url_slug}.html",
                                mime="text/html",
                                width='stretch',
                            )
                        else:
                            st.info("No full HTML available.")

                elif is_open and not success:
                    st.error(data.get("message","Unknown error"))
                    st.caption(f"Status code: {data.get('status_code',0)}")

                st.markdown("<div style='height:4px'></div>", unsafe_allow_html=True)

        elif not scrape_clicked:
            st.markdown(f"""
            <div style="height:420px;display:flex;flex-direction:column;align-items:center;justify-content:center;background:linear-gradient(180deg,#0c0c16,#0a0a12);border:1.5px dashed #232838;border-radius:16px;text-align:center;padding:40px;">
              <div style="margin-bottom:20px;opacity:0.95;transform:scale(1.6);">{logo_svg(44)}</div>
              <div style="font-size:1.05rem;font-weight:700;color:#e2e8f0;margin-bottom:8px;">Ready to scrape</div>
              <div style="font-size:0.85rem;color:#64748b;max-width:260px;line-height:1.7;">
                Paste your target URLs on the left and hit
                <span style="color:#a78bfa;font-weight:600;">Start Scraping</span>
              </div>
              <div style="display:flex;gap:8px;margin-top:24px;flex-wrap:wrap;justify-content:center;">
                <span style="background:#13131f;border:1px solid #232838;border-radius:99px;padding:5px 12px;font-size:0.72rem;color:#64748b;">{TOTAL_METHOD_COUNT} methods</span>
                <span style="background:#13131f;border:1px solid #232838;border-radius:99px;padding:5px 12px;font-size:0.72rem;color:#64748b;">20 parallel</span>
                <span style="background:#13131f;border:1px solid #232838;border-radius:99px;padding:5px 12px;font-size:0.72rem;color:#64748b;">auto-export</span>
              </div>
            </div>
            """, unsafe_allow_html=True)

        st.markdown("</div>", unsafe_allow_html=True)


    # ══════════════════════════════════════════════════════════
    # TAB — VISUAL BUILDER (no-code point-and-click recipe builder)
    # ══════════════════════════════════════════════════════════
    with tab_visual:
        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        section_header("No-Code Visual Builder")
        st.caption(
            "Launch a real browser window, click the elements you want to "
            "extract, name each field, then save the recipe to replay on any "
            "matching page — no CSS knowledge required."
        )

        if "vb_picks" not in st.session_state:
            st.session_state.vb_picks = []

        st.markdown("#### Step 1 — Pick elements")
        vb_url = st.text_input(
            "Page to build a recipe from",
            placeholder="https://example.com/article",
            key="vb_url",
        )
        if st.button("🖱️ Launch Picker", key="vb_launch"):
            if not vb_url.strip():
                st.warning("Enter a URL first.")
            else:
                with st.spinner("Browser window opened — click the elements you want, then close the window…"):
                    picks = launch_visual_picker(vb_url.strip())
                st.session_state.vb_picks = picks
                if picks:
                    st.success(f"Captured {len(picks)} element(s).")
                else:
                    st.info("No elements were captured.")
                st.rerun()

        if st.session_state.vb_picks:
            st.markdown("#### Step 2 — Name your fields")
            field_names = {}
            for i, pick in enumerate(st.session_state.vb_picks):
                c1, c2 = st.columns([1, 2])
                with c1:
                    name = st.text_input(
                        f"Field name {i+1}", value=f"field_{i+1}",
                        key=f"vb_field_name_{i}",
                    )
                with c2:
                    st.text_input(
                        f"Selector / sample {i+1}",
                        value=f"{pick['selector']}  →  {pick['sample'][:80]}",
                        key=f"vb_field_preview_{i}", disabled=True,
                    )
                if name.strip():
                    field_names[name.strip()] = pick["selector"]

            st.markdown("#### Step 3 — Save as a recipe")
            recipe_name = st.text_input("Recipe name", placeholder="My Product Recipe", key="vb_recipe_name")
            if st.button("💾 Save Recipe", key="vb_save"):
                ok, msg = save_recipe(st.session_state.username, recipe_name, vb_url.strip(), field_names)
                if ok:
                    st.success(msg)
                    st.session_state.vb_picks = []
                    st.rerun()
                else:
                    st.error(msg)

        st.markdown("---")
        st.markdown("#### Saved recipes — run on any URL")
        recipes = list_recipes(st.session_state.username)
        if not recipes:
            st.info("No saved recipes yet. Build one above.")
        else:
            recipe_names = [r["name"] for r in recipes]
            chosen = st.selectbox("Choose a recipe", recipe_names, key="vb_chosen_recipe")
            recipe = next(r for r in recipes if r["name"] == chosen)
            st.caption(f"Fields: {', '.join(recipe['fields'].keys())}  ·  Saved for: {recipe['url']}")

            run_url = st.text_input(
                "URL to run this recipe on",
                value=recipe["url"], key="vb_run_url",
            )
            rc1, rc2 = st.columns([1, 1])
            with rc1:
                if st.button("▶️ Run Recipe", key="vb_run"):
                    with st.spinner("Extracting…"):
                        result = extract_with_recipe(run_url.strip(), recipe["fields"])
                    if result.get("success"):
                        st.success("Extraction complete.")
                        st.json(result["fields"])
                    else:
                        st.error(result.get("error", "Extraction failed."))
            with rc2:
                if st.button("🗑️ Delete Recipe", key="vb_delete"):
                    if delete_recipe(st.session_state.username, chosen):
                        st.success(f"Deleted '{chosen}'.")
                        st.rerun()
                    else:
                        st.error("Could not delete recipe.")

    # ── Footer ─────────────────────────────────────────────────
    st.markdown(f"""
    <div style="margin-top:48px;padding:28px 40px;border-top:1px solid #1c2030;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:16px;">
      <div style="display:flex;align-items:center;gap:10px;">
        {logo_svg(22)}
        <span style="color:#5b6478;font-size:0.8rem;"><strong style="color:#94a3b8;">NexScrape</strong> — self-hosted, zero-cost web scraping platform</span>
      </div>
      <div style="display:flex;gap:18px;flex-wrap:wrap;">
        <span style="color:#475569;font-size:0.76rem;">{TOTAL_METHOD_COUNT} fetch methods</span>
        <span style="color:#262642;">•</span>
        <span style="color:#475569;font-size:0.76rem;">Browser pooling</span>
        <span style="color:#262642;">•</span>
        <span style="color:#475569;font-size:0.76rem;">Visual builder</span>
        <span style="color:#262642;">•</span>
        <span style="color:#475569;font-size:0.76rem;">REST API · RBAC</span>
      </div>
    </div>
    """, unsafe_allow_html=True)


# ── Router ────────────────────────────────────────────────────
if st.session_state.logged_in:
    show_dashboard()
else:
    show_auth()
