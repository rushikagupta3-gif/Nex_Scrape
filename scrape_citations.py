"""
Scrapes all URLs from citations_2026-06-01 (1).xlsx
Saves results to scraped_citations.xlsx
Run: python scrape_citations.py
"""

import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import time

INPUT_FILE  = "/Users/rushikagupta/Downloads/citations_2026-06-01 (1).xlsx"
OUTPUT_FILE = "scraped_citations.xlsx"
MAX_WORKERS = 20

# ── Load URLs ──────────────────────────────────────────────────
print("Loading URLs...")
df_in   = pd.read_excel(INPUT_FILE, sheet_name="Citations")
all_urls = df_in["URL"].dropna().unique().tolist()
print(f"Found {len(all_urls):,} unique URLs")

# ── Scrape ─────────────────────────────────────────────────────
from scraper import scrape_website

results = []
start   = time.time()

def scrape_one(url):
    try:
        data = scrape_website(url)
        return {
            "url":        url,
            "success":    data.get("success", False),
            "title":      data.get("title", ""),
            "method":     data.get("method", ""),
            "headings":   " | ".join(data.get("headings", [])),
            "paragraphs": " | ".join(data.get("paragraphs", [])),
            "links":      " | ".join(data.get("links", [])),
            "images":     " | ".join(data.get("images", [])),
            "error":      "" if data.get("success") else data.get("message",""),
            "scraped_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        }
    except Exception as e:
        return {
            "url": url, "success": False, "title": "", "method": "",
            "headings": "", "paragraphs": "", "links": "", "images": "",
            "error": str(e), "scraped_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        }

print(f"\nScraping {len(all_urls):,} URLs with {MAX_WORKERS} workers...\n")

def _save_progress(data, filepath):
    df_tmp = pd.DataFrame(data)
    with pd.ExcelWriter(filepath, engine="openpyxl") as w:
        df_tmp.to_excel(w, sheet_name="All Results", index=False)
        df_tmp[df_tmp["success"]].to_excel(w, sheet_name="Success Only", index=False)
        df_tmp[~df_tmp["success"]].to_excel(w, sheet_name="Failed", index=False)

SAVE_EVERY = 100   # auto-save every 100 URLs
done = 0
with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
    futures = {ex.submit(scrape_one, url): url for url in all_urls}
    for future in as_completed(futures):
        result = future.result()
        results.append(result)
        done += 1
        status = "✅" if result["success"] else "❌"
        elapsed = time.time() - start
        rate    = done / elapsed
        eta_sec = (len(all_urls) - done) / rate if rate > 0 else 0
        eta_min = int(eta_sec / 60)
        print(f"{status} [{done:>4}/{len(all_urls)}]  "
              f"{result['url'][:60]:<60}  "
              f"[{result['method'] or 'failed':<20}]  "
              f"ETA: {eta_min}m")
        # Auto-save every 100 URLs
        if done % SAVE_EVERY == 0:
            _save_progress(results, OUTPUT_FILE)
            print(f"\n💾 Auto-saved {done} results to {OUTPUT_FILE}\n")

# ── Save results ───────────────────────────────────────────────
df_out = pd.DataFrame(results)
ok     = df_out["success"].sum()
fail   = len(df_out) - ok

print(f"\n{'='*60}")
print(f"Done!  ✅ {ok:,} succeeded   ❌ {fail:,} failed")
print(f"Time:  {(time.time()-start)/60:.1f} minutes")
print(f"Rate:  {len(all_urls)/(time.time()-start):.1f} URLs/sec")

# Save to Excel with two sheets
with pd.ExcelWriter(OUTPUT_FILE, engine="openpyxl") as writer:
    df_out.to_excel(writer, sheet_name="All Results", index=False)
    df_out[df_out["success"]].to_excel(writer, sheet_name="Success Only", index=False)
    df_out[~df_out["success"]].to_excel(writer, sheet_name="Failed", index=False)

print(f"\nSaved to: {OUTPUT_FILE}")
print(f"Sheets: All Results | Success Only | Failed")
