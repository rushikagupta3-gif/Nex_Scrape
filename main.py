import tkinter as tk
from tkinter import messagebox
from io import BytesIO
from auth import login_user, register_user, reset_password
import re
import threading
from db import scraped_collection
from schema import create_scraped_document
from urllib.parse import urlparse

# ── Colours ───────────────────────────────────────────────────────────────────
BG           = "#1a1a2e"
FG           = "#e0e0e0"
FG_MUTED     = "#888888"
FG_LABEL     = "#aaaaaa"
ACCENT       = "#7c3aed"
ACCENT_HOV   = "#6d28d9"
ENTRY_BG     = "#2d2d4e"
ENTRY_BORDER = "#3d3d6e"
BTN_DANGER   = "#dc2626"
BTN_NEUTRAL  = "#374151"
SUCCESS_FG   = "#4ade80"
HEADER_FG    = "#a78bfa"
BODY_FG      = "#4ade80"
FOOTER_FG    = "#f87171"

LOGIN_GEOMETRY     = "420x560"
DASHBOARD_GEOMETRY = "500x860"

session_user = None

# ── Root ──────────────────────────────────────────────────────────────────────
root = tk.Tk()
root.title("SecureApp")
root.configure(bg=BG)
root.resizable(False, False)

# Block macOS from opening URLs in ANY Text widget across the whole app
root.bind_class("Text", "<Meta-Button-1>",    lambda e: "break")
root.bind_class("Text", "<Control-Button-1>", lambda e: "break")
root.bind_class("Text", "<Double-Button-1>",  lambda e: "break")

def _no_url(s):
    """Insert a zero-width space after :// so macOS stops detecting URLs."""
    return s.replace("://", "://​")

# ── Helpers ───────────────────────────────────────────────────────────────────
def clear_frame():
    for w in root.winfo_children():
        w.destroy()

def center_window(size):
    w, h = map(int, size.split("x"))
    root.update_idletasks()
    x = (root.winfo_screenwidth()  // 2) - (w // 2)
    y = (root.winfo_screenheight() // 2) - (h // 2)
    root.geometry(f"{w}x{h}+{x}+{y}")

def truncate(text, n=48):
    text = text.strip()
    return text if len(text) <= n else text[:n-3] + "..."

def label(parent, text, size=10, color=FG_LABEL, bold=False, anchor="w"):
    tk.Label(parent, text=text, bg=BG, fg=color,
             font=("Arial", size, "bold" if bold else "normal")
             ).pack(anchor=anchor, pady=(6, 1))

def entry(parent, show=None):
    f = tk.Frame(parent, bg=ENTRY_BORDER)
    f.pack(fill="x", pady=(0, 8))
    e = tk.Entry(f, bg=ENTRY_BG, fg=FG, insertbackground=FG,
                 relief="flat", font=("Arial", 12), show=show, bd=0)
    e.pack(fill="x", padx=1, pady=1, ipady=9)
    return e

def button(parent, text, command, bg=ACCENT, top_pad=6):
    outer = tk.Frame(parent, bg=bg)
    outer.pack(fill="x", pady=(top_pad, 2))
    btn = tk.Label(outer, text=text, bg=bg, fg="white",
                   font=("Arial", 11, "bold"), cursor="hand2", pady=11)
    btn.pack(fill="x")
    btn.bind("<Enter>", lambda e: btn.config(bg=ACCENT_HOV if bg==ACCENT else "#4b5563"))
    btn.bind("<Leave>", lambda e: btn.config(bg=bg))
    btn.bind("<Button-1>", lambda e: command())
    return btn

def divider(parent):
    tk.Frame(parent, bg="#2d2d4e", height=1).pack(fill="x", pady=10)

def title_block(parent, line1, line2):
    tk.Label(parent, text=line1, bg=BG, fg=ACCENT,
             font=("Arial", 22, "bold")).pack(pady=(10, 2))
    tk.Label(parent, text=line2, bg=BG, fg=FG_MUTED,
             font=("Arial", 10)).pack(pady=(0, 18))

def scrollable_text(parent, height=8):
    card = tk.Frame(parent, bg="#252545")
    card.pack(fill="x")
    tf = tk.Frame(card, bg="#252545")
    tf.pack(fill="x", padx=1, pady=1)
    sb = tk.Scrollbar(tf, bg=ENTRY_BG, troughcolor="#252545",
                      activebackground=ACCENT, relief="flat", width=8)
    sb.pack(side="right", fill="y")
    txt = tk.Text(tf, bg="#252545", fg=FG, font=("Arial", 10),
                  relief="flat", wrap="word", height=height, bd=0,
                  padx=10, pady=10, yscrollcommand=sb.set,
                  insertbackground=FG, highlightthickness=0)
    txt.pack(side="left", fill="x", expand=True)
    sb.config(command=txt.yview)
    return txt

def action_button(parent, text, command, bg="#3d3d6e"):
    outer = tk.Frame(parent, bg=bg)
    btn = tk.Label(outer, text=text, bg=bg, fg="white",
                   font=("Arial", 10, "bold"), cursor="hand2", pady=9)
    btn.pack(fill="x")
    hov = ACCENT_HOV if bg == ACCENT else "#4b4b7a"
    btn.bind("<Enter>", lambda e: [btn.config(bg=hov), outer.config(bg=hov)])
    btn.bind("<Leave>", lambda e: [btn.config(bg=bg),  outer.config(bg=bg)])
    btn.bind("<Button-1>", lambda e: command())
    return outer

def stat_chip(parent, text, row, col):
    tk.Label(parent, text=text, bg="#252545", fg=FG_LABEL,
             font=("Arial", 9), padx=8, pady=5, anchor="w"
             ).grid(row=row, column=col, sticky="ew", padx=3, pady=3)

def image_gallery(parent, height=220):
    panel  = tk.Frame(parent, bg="#252545")
    canvas = tk.Canvas(panel, bg="#252545", height=height,
                       highlightthickness=0, bd=0)
    sb = tk.Scrollbar(panel, orient="vertical", command=canvas.yview,
                      bg=ENTRY_BG, troughcolor="#252545",
                      activebackground=ACCENT, relief="flat", width=8)
    sb.pack(side="right", fill="y", padx=(0,4), pady=4)
    canvas.pack(side="left", fill="both", expand=True, padx=(4,0), pady=4)
    inner = tk.Frame(canvas, bg="#252545")
    cw = canvas.create_window((0,0), window=inner, anchor="nw")
    refs = []
    inner.bind("<Configure>", lambda e: canvas.configure(
        scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda e: canvas.itemconfig(cw, width=e.width))
    canvas.configure(yscrollcommand=sb.set)
    def clear():
        for c in inner.winfo_children(): c.destroy()
        refs.clear()
        canvas.yview_moveto(0)
    return panel, inner, refs, clear

# ── Screen: Login ─────────────────────────────────────────────────────────────
def show_login():
    clear_frame()
    center_window(LOGIN_GEOMETRY)
    frame = tk.Frame(root, bg=BG, padx=44, pady=10)
    frame.pack(expand=True, fill="both")
    title_block(frame, "🔐  SecureApp", "Sign in to your account")
    label(frame, "Username")
    u = entry(frame)
    label(frame, "Password")
    p = entry(frame, show="•")
    links = tk.Frame(frame, bg=BG)
    links.pack(fill="x", pady=(0, 14))
    def lnk(par, text, cmd):
        l = tk.Label(par, text=text, bg=BG, fg=ACCENT,
                     font=("Arial", 9), cursor="hand2")
        l.bind("<Button-1>", lambda e: cmd())
        return l
    lnk(links, "Change password",  show_forgot).pack(side="left")
    lnk(links, "Create account",   show_register).pack(side="right")
    def do_login():
        un, pw = u.get().strip(), p.get()
        if not un or not pw:
            messagebox.showwarning("Missing fields", "Please enter username and password.")
            return
        ok, msg = login_user(un, pw)
        if ok:
            global session_user
            session_user = un
            show_url_submit(un)
        else:
            messagebox.showerror("Login Failed", msg)
    button(frame, "Login", do_login, top_pad=2)
    divider(frame)
    tk.Label(frame, text="Don't have an account?", bg=BG,
             fg=FG_MUTED, font=("Arial", 9)).pack()
    button(frame, "Create Account", show_register, bg=BTN_NEUTRAL, top_pad=4)

# ── Screen: URL Submit ────────────────────────────────────────────────────────
def show_url_submit(username):
    clear_frame()
    center_window(LOGIN_GEOMETRY)
    frame = tk.Frame(root, bg=BG, padx=44, pady=10)
    frame.pack(expand=True, fill="both")
    title_block(frame, "🌐  Website Content Scraper", "Submit website URLs")
    tk.Label(frame, text=f"Logged in as: {username}", bg=BG,
             fg=FG_MUTED, font=("Arial", 10)).pack(anchor="w", pady=(0,14))
    label(frame, "Website URLs  (one per line)")

    # Zero-width space inserted into http so macOS doesn't detect as a link
    _ZW = "​"
    def _mangle(text):
        return text.replace("http", "ht" + _ZW + "tp")
    def _unmangle(text):
        return text.replace("ht" + _ZW + "tp", "http")

    url_border = tk.Frame(frame, bg=ENTRY_BORDER)
    url_border.pack(fill="x", pady=(0, 8))
    url_box = tk.Text(url_border, bg=ENTRY_BG, fg=FG, insertbackground=FG,
                      relief="flat", font=("Arial", 11),
                      height=8, bd=0, padx=10, pady=10)
    url_box.pack(fill="x", padx=1, pady=1)

    # Intercept paste — mangle URLs before inserting so macOS won't open them
    # Use a flag to prevent <<Paste>> and <Command-v> both firing at once
    _pasting = [False]
    def _handle_paste(event):
        if _pasting[0]:
            return "break"
        _pasting[0] = True
        try:
            text = url_box.clipboard_get()
            url_box.insert(tk.INSERT, _mangle(text))
        except Exception:
            pass
        url_box.after(50, lambda: _pasting.__setitem__(0, False))
        return "break"
    url_box.bind("<<Paste>>",   _handle_paste)
    url_box.bind("<Command-v>", _handle_paste)

    status = tk.Label(frame, text="", bg=BG, fg=FG_MUTED, font=("Arial", 9))
    status.pack(anchor="w")

    pattern = re.compile(
        r"^(https?://)?(([a-zA-Z0-9-]+\.)+[a-zA-Z]{2,})(/\S*)?$")

    def submit():
        raw  = _unmangle(url_box.get("1.0", "end-1c")).splitlines()
        urls = list(dict.fromkeys([u.strip() for u in raw if u.strip()]))
        if not urls:
            messagebox.showwarning("Missing URL", "Please enter at least one URL.")
            return
        valid = []
        for u in urls:
            if not pattern.match(u):
                status.config(text=f"❌ Invalid URL: {u}", fg="#ef4444")
                return
            if not u.startswith("http"):
                u = "https://" + u
            valid.append(u)
        status.config(text="✅ URLs verified — loading...", fg=SUCCESS_FG)
        root.after(800, lambda: show_bulk_scrape_dashboard(valid))
    button(frame, "Submit URLs", submit, top_pad=8)
    divider(frame)
    button(frame, "← Logout", show_login, bg=BTN_NEUTRAL, top_pad=2)

# ── Screen: Bulk Scrape Dashboard ─────────────────────────────────────────────
def show_bulk_scrape_dashboard(urls):
    clear_frame()
    center_window(DASHBOARD_GEOMETRY)

    outer = tk.Frame(root, bg=BG)
    outer.pack(fill="both", expand=True)

    header = tk.Frame(outer, bg=BG, padx=24, pady=14)
    header.pack(fill="x")
    tk.Label(header, text="🕷️  Bulk Scraper", bg=BG, fg=ACCENT,
             font=("Arial", 18, "bold")).pack(anchor="w")
    count_lbl = tk.Label(header,
                         text=f"{len(urls)} URL{'s' if len(urls)>1 else ''} queued",
                         bg=BG, fg=FG_MUTED, font=("Arial", 9))
    count_lbl.pack(anchor="w")

    prog_frame = tk.Frame(outer, bg=BG, padx=24)
    prog_frame.pack(fill="x")
    prog_label = tk.Label(prog_frame, text="Starting...",
                          bg=BG, fg=FG_LABEL, font=("Arial", 9))
    prog_label.pack(anchor="w", pady=(0,4))

    bar_bg = tk.Canvas(prog_frame, bg="#252545", height=6,
                       highlightthickness=0, bd=0)
    bar_bg.pack(fill="x")
    bar_rect = bar_bg.create_rectangle(0, 0, 0, 6, fill=ACCENT, width=0)

    def set_progress(done, total):
        bar_bg.update_idletasks()
        full_w = bar_bg.winfo_width()
        w = int(full_w * done / total) if total else 0
        bar_bg.coords(bar_rect, 0, 0, w, 6)
        prog_label.config(
            text=f"Progress: {done}/{total}  ({'Complete ✅' if done==total else 'Scraping...'})",
            fg=SUCCESS_FG if done == total else FG_LABEL
        )

    log_frame = tk.Frame(outer, bg=BG, padx=24, pady=10)
    log_frame.pack(fill="both", expand=True)

    log_outer = tk.Frame(log_frame, bg=ENTRY_BORDER)
    log_outer.pack(fill="both", expand=True)

    sb = tk.Scrollbar(log_outer, bg=ENTRY_BG, troughcolor=ENTRY_BG,
                      activebackground=ACCENT, relief="flat", width=8)
    sb.pack(side="right", fill="y")

    log = tk.Text(log_outer, bg="#0f0f1e", fg=FG,
                  font=("Consolas", 10), relief="flat",
                  wrap="word", bd=0, padx=12, pady=10,
                  yscrollcommand=sb.set, highlightthickness=0)
    log.pack(side="left", fill="both", expand=True, padx=1, pady=1)
    sb.config(command=log.yview)

    log.tag_config("success",  foreground=SUCCESS_FG)
    log.tag_config("error",    foreground="#ef4444")
    log.tag_config("info",     foreground=ACCENT)
    log.tag_config("muted",    foreground=FG_MUTED)
    log.tag_config("bold",     font=("Consolas", 10, "bold"), foreground=FG)
    log.tag_config("header_c", foreground=HEADER_FG)
    log.tag_config("body_c",   foreground=BODY_FG)
    log.tag_config("footer_c", foreground=FOOTER_FG)

    footer = tk.Frame(outer, bg=BG, padx=24, pady=10)
    footer.pack(fill="x", side="bottom")

    def export_csv():
        import csv, os
        from datetime import datetime as dt
        os.makedirs("downloads", exist_ok=True)
        fn = f"downloads/scrape_{dt.now().strftime('%Y%m%d_%H%M%S')}.csv"
        docs = list(scraped_collection.find(
            {}, {"_id": 0, "html": 0, "markdown": 0,
                 "header_html": 0, "body_html": 0, "footer_html": 0}
        ).sort("scraped_at", -1).limit(500))
        if not docs:
            messagebox.showinfo("Export", "No scraped data in DB yet.")
            return
        with open(fn, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=docs[0].keys())
            writer.writeheader()
            for d in docs:
                d["headings"]   = " | ".join(d.get("headings",   []))
                d["paragraphs"] = " | ".join(d.get("paragraphs", []))
                d["links"]      = " | ".join(d.get("links",      []))
                d["images"]     = " | ".join(d.get("images",     []))
                writer.writerow(d)
        messagebox.showinfo("✅ Exported", f"Saved {len(docs)} rows to:\n{fn}")

    def export_excel():
        import openpyxl, os
        from datetime import datetime as dt
        os.makedirs("downloads", exist_ok=True)
        fn = f"downloads/scrape_{dt.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        docs = list(scraped_collection.find(
            {}, {"_id": 0, "html": 0, "markdown": 0,
                 "header_html": 0, "body_html": 0, "footer_html": 0}
        ).sort("scraped_at", -1).limit(500))
        if not docs:
            messagebox.showinfo("Export", "No scraped data in DB yet.")
            return
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Scraped Data"
        headers = list(docs[0].keys())
        ws.append(headers)
        for d in docs:
            row = []
            for k in headers:
                v = d.get(k, "")
                if isinstance(v, list): v = " | ".join(str(x) for x in v)
                row.append(str(v) if v else "")
            ws.append(row)
        # Auto-width columns
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 60)
        wb.save(fn)
        messagebox.showinfo("✅ Exported", f"Saved {len(docs)} rows to:\n{fn}")

    btn_row = tk.Frame(footer, bg=BG)
    btn_row.pack(fill="x", pady=(0, 4))
    btn_row.columnconfigure(0, weight=1)
    btn_row.columnconfigure(1, weight=1)
    action_button(btn_row, "📊  Export CSV",   export_csv,   bg="#1a3a1a").grid(row=0, column=0, sticky="ew", padx=(0,3))
    action_button(btn_row, "📗  Export Excel", export_excel, bg="#1a2e1a").grid(row=0, column=1, sticky="ew", padx=(3,0))

    button(footer, "← Back to URL",
           lambda: show_url_submit(session_user), bg=BTN_NEUTRAL, top_pad=4)
    button(footer, "Logout", show_login, bg=BTN_DANGER, top_pad=4)

    def _write(text, tag=""):
        log.config(state="normal")
        if tag:
            log.insert(tk.END, text, tag)
        else:
            log.insert(tk.END, text)
        log.see(tk.END)
        log.config(state="disabled")

    import queue
    msg_queue = queue.Queue()

    def process_queue():
        try:
            while True:
                item = msg_queue.get_nowait()
                kind = item[0]
                if kind == "write":
                    _write(item[1], item[2])
                elif kind == "progress":
                    set_progress(item[1], item[2])
                elif kind == "done":
                    prog_label.config(
                        text=f"Complete — {item[1]}/{item[2]} scraped",
                        fg=SUCCESS_FG)
        except queue.Empty:
            pass
        root.after(100, process_queue)

    root.after(100, process_queue)

    def run_scrape():
        from scraper import scrape_website
        total   = len(urls)
        success = 0
        failed  = 0

        def w(text, tag=""):
            msg_queue.put(("write", text, tag))

        for i, url in enumerate(urls):
            w(f"\n[{i+1}/{total}] ", "muted")
            from urllib.parse import urlparse as _up
            host = _up(url).netloc or url
            w(f"Scraping: {host}\n", "info")
            data = scrape_website(url)

            if data["success"]:
                success += 1
                saved = ""
                try:
                    data["url"] = url
                    doc = create_scraped_document(data)
                    scraped_collection.insert_one(doc)
                    saved = " · saved to DB ✓"
                except Exception as db_err:
                    saved = f" · DB error: {db_err}"

                method = data.get("method", "?")
                w("  ✅ SUCCESS", "success")
                w(f"  [{method}]{saved}\n", "muted")
                w(f"  Title: {truncate(data['title'], 60)}\n")
                w(f"  Headings: {len(data['headings'])}  "
                  f"Paragraphs: {len(data['paragraphs'])}  "
                  f"Links: {len(data['links'])}  "
                  f"Images: {len(data['images'])}\n", "muted")

                # ── Show section sizes ─────────────────────────
                h_len = len(data.get("header_html", ""))
                b_len = len(data.get("body_html",   ""))
                f_len = len(data.get("footer_html", ""))
                w(f"  ▲ Header: ", "muted")
                w(f"{h_len:,} chars", "header_c")
                w(f"  ■ Body: ",   "muted")
                w(f"{b_len:,} chars", "body_c")
                w(f"  ▼ Footer: ", "muted")
                w(f"{f_len:,} chars\n", "footer_c")
            else:
                failed += 1
                saved = ""
                try:
                    data["url"]    = url
                    data["title"]  = data.get("title", "")
                    doc = create_scraped_document(data)
                    scraped_collection.insert_one(doc)
                    saved = " · saved to DB ✓"
                except Exception as db_err:
                    saved = f" · DB error: {db_err}"

                w("  ❌ FAILED", "error")
                w(f"{saved}\n", "muted")
                w(f"  Error  : {data.get('message', 'Unknown error')}\n", "muted")
                w(f"  Code   : {data.get('status_code', 0)}\n", "muted")

            msg_queue.put(("progress", i + 1, total))

        w("\n" + "─" * 44 + "\n", "muted")
        w(f"Done!   ✅ {success} succeeded    ❌ {failed} failed\n", "bold")
        msg_queue.put(("done", success, total))

    threading.Thread(target=run_scrape, daemon=True).start()

# ── Screen: Single Scrape Dashboard ──────────────────────────────────────────
def show_scrape_dashboard(url):
    clear_frame()
    center_window(DASHBOARD_GEOMETRY)

    from scraper import scrape_website
    data = scrape_website(url)

    outer = tk.Frame(root, bg=BG)
    outer.pack(fill="both", expand=True)
    frame = tk.Frame(outer, bg=BG, padx=24, pady=12)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(0, weight=1)

    def go_back():
        center_window(LOGIN_GEOMETRY)
        show_url_submit(session_user) if session_user else show_login()

    footer = tk.Frame(frame, bg=BG)
    footer.grid(row=5, column=0, sticky="ew", pady=(8,0))
    button(footer, "← Back to URL", go_back,     bg=BTN_NEUTRAL, top_pad=0)
    button(footer, "Logout",        show_login,   bg=BTN_DANGER,  top_pad=4)

    header = tk.Frame(frame, bg=BG)
    header.grid(row=0, column=0, sticky="ew", pady=(0,6))
    tk.Label(header, text="🕷️  Scraping Dashboard", bg=BG, fg=ACCENT,
             font=("Arial", 18, "bold"), anchor="w").pack(fill="x")
    tk.Label(header, text=truncate(urlparse(url).netloc or url, 50), bg=BG, fg=FG_MUTED,
             font=("Arial", 9), anchor="w").pack(fill="x", pady=(2,0))

    stats = tk.Frame(frame, bg=BG)
    stats.grid(row=1, column=0, sticky="ew", pady=(8,4))
    stats.columnconfigure(0, weight=1)
    stats.columnconfigure(1, weight=1)
    if data["success"]:
        for i, item in enumerate([
            f"📰  {len(data['headings'])} headings",
            f"📄  {len(data['paragraphs'])} paragraphs",
            f"🔗  {len(data['links'])} links",
            f"🖼️  {len(data['images'])} images",
        ]):
            stat_chip(stats, item, i//2, i%2)

    results_section = tk.Frame(frame, bg=BG)
    results_section.grid(row=2, column=0, sticky="ew", pady=(0,6))
    tk.Label(results_section, text="Results", bg=BG, fg=FG,
             font=("Arial", 10, "bold"), anchor="w").pack(fill="x", pady=(0,4))
    results_body = tk.Frame(results_section, bg=BG)
    results_body.pack(fill="x")
    text_panel = tk.Frame(results_body, bg=BG)
    text_panel.pack(fill="x")
    result_box = scrollable_text(text_panel, height=7)
    image_panel, image_inner, image_refs, clear_images = image_gallery(results_body, 220)

    def show_text():
        image_panel.pack_forget()
        text_panel.pack(fill="x")

    def show_data(content):
        show_text()
        result_box.config(state="normal")
        result_box.delete("1.0", tk.END)
        result_box.insert("1.0", content)
        result_box.config(state="disabled")
        result_box.see("1.0")

    if not data["success"]:
        show_data(f"❌  {data['message']}\n\nTry another URL or check your connection.")
        return

    show_data(f"✅  Scraped successfully.\n\nTitle: {data['title']}\n\n"
              f"Method: {data.get('method','?')}\n\nClick a button below to view data.")

    # ─────────────────────────────────────────────────────────
    # DATA ACTIONS
    # ─────────────────────────────────────────────────────────
    def scrape_title():
        show_data(f"🌐  TITLE\n\n{data['title']}")

    def scrape_headings():
        show_data("📰  HEADINGS\n\n" +
                  ("\n\n".join(f"• {h}" for h in data["headings"]) or "None found."))

    def scrape_paragraphs():
        show_data("📄  PARAGRAPHS\n\n" +
                  ("\n\n".join(data["paragraphs"]) or "None found."))

    def scrape_links():
        show_data("🔗  LINKS\n\n" + ("\n".join(_no_url(l) for l in data["links"]) or "None found."))

    # ── HTML Section Viewers ──────────────────────────────────
    def view_header_section():
        content = data.get("header_html", "")
        if not content:
            show_data("▲  HEADER SECTION\n\nNo header section found on this page.")
        else:
            chars = len(content)
            show_data(f"▲  HEADER SECTION  ({chars:,} chars)\n\n{content}")

    def view_body_section():
        content = data.get("body_html", "")
        if not content:
            show_data("■  MAIN BODY SECTION\n\nNo main body section found on this page.")
        else:
            chars = len(content)
            show_data(f"■  MAIN BODY SECTION  ({chars:,} chars)\n\n{content}")

    def view_footer_section():
        content = data.get("footer_html", "")
        if not content:
            show_data("▼  FOOTER SECTION\n\nNo footer section found on this page.")
        else:
            chars = len(content)
            show_data(f"▼  FOOTER SECTION  ({chars:,} chars)\n\n{content}")

    # ── Images ───────────────────────────────────────────────
    def scrape_images():
        from PIL import Image, ImageTk
        from scraper import fetch_image_bytes
        if not data["images"]:
            show_data("🖼️  IMAGES\n\nNo images found.")
            return
        show_data("🖼️  Loading images...")
        root.update_idletasks()
        text_panel.pack_forget()
        clear_images()
        image_panel.pack(fill="x")
        for col, img_url in enumerate(data["images"][:8]):
            r, c = col//2, col%2
            cell = tk.Frame(image_inner, bg="#2d2d4e", padx=6, pady=6)
            cell.grid(row=r, column=c, padx=6, pady=6, sticky="n")
            if img_url.lower().endswith(".svg"):
                tk.Label(cell, text="SVG\nnot previewable", bg="#2d2d4e",
                         fg=FG_MUTED, font=("Arial", 9), width=24, height=8).pack()
                continue
            raw = fetch_image_bytes(img_url)
            if not raw:
                tk.Label(cell, text="Could not load", bg="#2d2d4e",
                         fg=FG_MUTED, font=("Arial", 9), width=24, height=8).pack()
                continue
            try:
                img = Image.open(BytesIO(raw))
                img.thumbnail((200, 130), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(img)
                image_refs.append(photo)
                tk.Label(cell, image=photo, bg="#2d2d4e").pack()
                tk.Label(cell, text=truncate(_no_url(img_url), 36), bg="#2d2d4e",
                         fg=FG_LABEL, font=("Arial", 8), wraplength=180).pack(pady=(4,0))
            except Exception:
                tk.Label(cell, text="Unsupported format", bg="#2d2d4e",
                         fg=FG_MUTED, font=("Arial", 9), width=24, height=8).pack()
        image_inner.columnconfigure(0, weight=1)
        image_inner.columnconfigure(1, weight=1)

    # ── Full HTML download (unchanged) ───────────────────────
    def scrape_html():
        import os
        os.makedirs("downloads", exist_ok=True)
        fn = "downloads/scraped_page.html"
        with open(fn, "w", encoding="utf-8") as f:
            f.write(data.get("html", ""))
        show_data(f"✅  HTML saved!\n\nFile: {fn}")

    # ── Sectioned HTML download ───────────────────────────────
    def download_sectioned_html():
        import os
        from scraper import build_sectioned_html_file
        os.makedirs("downloads", exist_ok=True)

        data["url"] = url  # make sure url is in dict
        html_content = build_sectioned_html_file(data)

        # safe filename from domain
        domain = urlparse(url).netloc.replace(".", "_").replace(":", "_")
        fn = f"downloads/sectioned_{domain}.html"
        with open(fn, "w", encoding="utf-8") as f:
            f.write(html_content)

        show_data(
            f"✅  Sectioned HTML saved!\n\n"
            f"File: {fn}\n\n"
            f"Open it in any browser — it shows:\n"
            f"  ▲ HEADER section\n"
            f"  ■ MAIN BODY section\n"
            f"  ▼ FOOTER section\n\n"
            f"Each section is clearly labelled and colour-coded."
        )

    def scrape_markdown():
        import os
        os.makedirs("downloads", exist_ok=True)
        fn = "downloads/scraped_page.md"
        with open(fn, "w", encoding="utf-8") as f:
            f.write(data.get("markdown", ""))
        show_data(f"✅  Markdown saved!\n\nFile: {fn}")

    # ─────────────────────────────────────────────────────────
    # ACTION BUTTONS GRID
    # Row layout:
    #   Row 0: Title | Headings
    #   Row 1: Paragraphs | Links
    #   Row 2: [divider label: HTML Sections]
    #   Row 3: ▲ Header | ■ Body
    #   Row 4: ▼ Footer | 🖼 Images
    #   Row 5: [divider label: Downloads]
    #   Row 6: 🧾 Full HTML | 📥 Sectioned HTML
    #   Row 7: 📝 Markdown  | (empty)
    # ─────────────────────────────────────────────────────────
    actions_section = tk.Frame(frame, bg=BG)
    actions_section.grid(row=3, column=0, sticky="ew", pady=(0,4))

    # Top label
    tk.Label(actions_section, text="Extract data", bg=BG, fg=FG,
             font=("Arial", 10, "bold"), anchor="w").pack(fill="x", pady=(0,4))

    bf = tk.Frame(actions_section, bg=BG)
    bf.pack(fill="x")
    bf.columnconfigure(0, weight=1)
    bf.columnconfigure(1, weight=1)

    # Row 0: Title / Headings
    action_button(bf, "🌐  Title",      scrape_title     ).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
    action_button(bf, "📰  Headings",   scrape_headings  ).grid(row=0, column=1, sticky="ew", padx=3, pady=3)

    # Row 1: Paragraphs / Links
    action_button(bf, "📄  Paragraphs", scrape_paragraphs).grid(row=1, column=0, sticky="ew", padx=3, pady=3)
    action_button(bf, "🔗  Links",      scrape_links     ).grid(row=1, column=1, sticky="ew", padx=3, pady=3)

    # Section divider
    sec_div = tk.Frame(bf, bg=BG)
    sec_div.grid(row=2, column=0, columnspan=2, sticky="ew", padx=3, pady=(8,2))
    tk.Frame(sec_div, bg="#3d3d6e", height=1).pack(fill="x", side="left", expand=True)
    tk.Label(sec_div, text="  HTML Sections  ", bg=BG, fg=ACCENT,
             font=("Arial", 8, "bold")).pack(side="left")
    tk.Frame(sec_div, bg="#3d3d6e", height=1).pack(fill="x", side="left", expand=True)

    # Row 3: Header / Body  (colour-coded)
    action_button(bf, "▲  Header Section",    view_header_section, bg="#1e1b4b").grid(row=3, column=0, sticky="ew", padx=3, pady=3)
    action_button(bf, "■  Main Body Section", view_body_section,   bg="#1a2e1a").grid(row=3, column=1, sticky="ew", padx=3, pady=3)

    # Row 4: Footer / Images
    action_button(bf, "▼  Footer Section",    view_footer_section, bg="#2e1a1a").grid(row=4, column=0, sticky="ew", padx=3, pady=3)
    action_button(bf, "🖼️  Images",            scrape_images                   ).grid(row=4, column=1, sticky="ew", padx=3, pady=3)

    # Downloads divider
    dl_div = tk.Frame(bf, bg=BG)
    dl_div.grid(row=5, column=0, columnspan=2, sticky="ew", padx=3, pady=(8,2))
    tk.Frame(dl_div, bg="#3d3d6e", height=1).pack(fill="x", side="left", expand=True)
    tk.Label(dl_div, text="  Downloads  ", bg=BG, fg=ACCENT,
             font=("Arial", 8, "bold")).pack(side="left")
    tk.Frame(dl_div, bg="#3d3d6e", height=1).pack(fill="x", side="left", expand=True)

    # Row 6: Full HTML / Sectioned HTML
    action_button(bf, "🧾  Full HTML",         scrape_html             ).grid(row=6, column=0, sticky="ew", padx=3, pady=3)
    action_button(bf, "📥  Sectioned HTML",    download_sectioned_html, bg=ACCENT).grid(row=6, column=1, sticky="ew", padx=3, pady=3)

    # Row 7: Markdown
    action_button(bf, "📝  Markdown",          scrape_markdown         ).grid(row=7, column=0, sticky="ew", padx=3, pady=3)

    tk.Frame(frame, bg="#2d2d4e", height=1).grid(row=4, column=0, sticky="ew", pady=6)

# ── Screen: Register ──────────────────────────────────────────────────────────
def show_register():
    clear_frame()
    frame = tk.Frame(root, bg=BG, padx=44, pady=10)
    frame.pack(expand=True, fill="both")
    title_block(frame, "🔐  Create Account", "Fill in the details below")
    label(frame, "Choose a username"); u  = entry(frame)
    label(frame, "Password");          p  = entry(frame, show="•")
    label(frame, "Confirm password");  cp = entry(frame, show="•")
    def do():
        un, pw, cpw = u.get().strip(), p.get(), cp.get()
        if not un or not pw:
            messagebox.showwarning("Missing fields", "Please fill all fields."); return
        if pw != cpw:
            messagebox.showerror("Error", "Passwords do not match!"); return
        ok, msg = register_user(un, pw)
        messagebox.showinfo("Success", msg) if ok else messagebox.showerror("Error", msg)
        if ok: show_login()
    button(frame, "Create Account", do, top_pad=10)
    divider(frame)
    button(frame, "← Back to Login", show_login, bg=BTN_NEUTRAL, top_pad=2)

# ── Screen: Change Password ────────────────────────────────────────────────────
# Requires the current password — there's no email/SMS verification in this
# app, so an anonymous reset would let anyone take over an account just by
# knowing its username.
def show_forgot():
    clear_frame()
    frame = tk.Frame(root, bg=BG, padx=44, pady=10)
    frame.pack(expand=True, fill="both")
    title_block(frame, "🔐  Change Password", "Enter your username, current password, and new password")
    label(frame, "Username");             u   = entry(frame)
    label(frame, "Current password");     op  = entry(frame, show="•")
    label(frame, "New password");         p   = entry(frame, show="•")
    label(frame, "Confirm new password"); cp  = entry(frame, show="•")
    def do():
        un, old_pw, pw, cpw = u.get().strip(), op.get(), p.get(), cp.get()
        if not un or not old_pw or not pw:
            messagebox.showwarning("Missing fields", "Please fill all fields."); return
        if pw != cpw:
            messagebox.showerror("Error", "Passwords do not match!"); return
        ok, msg = reset_password(un, old_pw, pw)
        messagebox.showinfo("Success", msg) if ok else messagebox.showerror("Error", msg)
        if ok: show_login()
    button(frame, "Change Password", do, top_pad=10)
    divider(frame)
    button(frame, "← Back to Login", show_login, bg=BTN_NEUTRAL, top_pad=2)

# ── Start ─────────────────────────────────────────────────────────────────────
center_window(LOGIN_GEOMETRY)
show_login()
root.mainloop()