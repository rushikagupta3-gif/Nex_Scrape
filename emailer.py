"""
NexScrape Email Alerts
Sends email notifications when scraping jobs complete.

Setup:
  1. Add to .env:
     EMAIL_FROM=your_gmail@gmail.com
     EMAIL_PASSWORD=your_app_password   ← Gmail App Password (not your real password)
     EMAIL_TO=notify@youremail.com

  How to get Gmail App Password:
     Google Account → Security → 2-Step Verification → App Passwords → Generate
"""

import smtplib
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

EMAIL_FROM     = os.getenv("EMAIL_FROM", "")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD", "")
EMAIL_TO       = os.getenv("EMAIL_TO", "")


def _send_email(subject: str, html_body: str, to: str = None):
    """Send an email via Gmail SMTP."""
    recipient = to or EMAIL_TO
    if not EMAIL_FROM or not EMAIL_PASSWORD or not recipient:
        print("⚠️  Email not configured — add EMAIL_FROM, EMAIL_PASSWORD, EMAIL_TO to .env")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = EMAIL_FROM
        msg["To"]      = recipient
        msg.attach(MIMEText(html_body, "html"))

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(EMAIL_FROM, EMAIL_PASSWORD)
            server.sendmail(EMAIL_FROM, recipient, msg.as_string())
        print(f"✅ Email sent to {recipient}")
        return True
    except Exception as e:
        print(f"❌ Email failed: {e}")
        return False


def send_scrape_complete(
    total: int,
    success: int,
    failed: int,
    duration_mins: float,
    job_name: str = "Scrape Job",
    to: str = None,
):
    """Send a job completion email."""
    success_rate = round(success / total * 100) if total > 0 else 0
    color        = "#10b981" if success_rate >= 80 else "#f59e0b" if success_rate >= 50 else "#ef4444"
    now          = datetime.now().strftime("%B %d, %Y at %I:%M %p")

    html = f"""
<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#080810;font-family:Inter,sans-serif;">
  <div style="max-width:520px;margin:40px auto;background:#0f0f1e;border-radius:16px;
    border:1px solid #2a2a45;overflow:hidden;">

    <!-- Header -->
    <div style="background:linear-gradient(135deg,#7c3aed,#6d28d9);padding:28px 32px;">
      <h1 style="color:#fff;margin:0;font-size:1.3rem;">🕷️ NexScrape</h1>
      <p style="color:rgba(255,255,255,0.8);margin:4px 0 0;font-size:0.85rem;">Scrape job completed</p>
    </div>

    <!-- Body -->
    <div style="padding:28px 32px;">
      <h2 style="color:#e2e8f0;font-size:1rem;margin:0 0 20px;">{job_name}</h2>

      <!-- Stats -->
      <div style="display:flex;gap:12px;margin-bottom:24px;">
        <div style="flex:1;background:#080810;border-radius:10px;padding:16px;text-align:center;">
          <div style="color:#a78bfa;font-size:1.6rem;font-weight:700;">{total:,}</div>
          <div style="color:#64748b;font-size:0.75rem;margin-top:4px;">TOTAL URLs</div>
        </div>
        <div style="flex:1;background:#080810;border-radius:10px;padding:16px;text-align:center;">
          <div style="color:#10b981;font-size:1.6rem;font-weight:700;">{success:,}</div>
          <div style="color:#64748b;font-size:0.75rem;margin-top:4px;">SUCCESS</div>
        </div>
        <div style="flex:1;background:#080810;border-radius:10px;padding:16px;text-align:center;">
          <div style="color:#ef4444;font-size:1.6rem;font-weight:700;">{failed:,}</div>
          <div style="color:#64748b;font-size:0.75rem;margin-top:4px;">FAILED</div>
        </div>
      </div>

      <!-- Success rate bar -->
      <div style="margin-bottom:20px;">
        <div style="display:flex;justify-content:space-between;margin-bottom:6px;">
          <span style="color:#94a3b8;font-size:0.8rem;">Success Rate</span>
          <span style="color:{color};font-weight:700;font-size:0.8rem;">{success_rate}%</span>
        </div>
        <div style="background:#0a0a15;border-radius:99px;height:8px;">
          <div style="background:linear-gradient(90deg,#7c3aed,{color});height:8px;
            border-radius:99px;width:{success_rate}%;"></div>
        </div>
      </div>

      <!-- Details -->
      <div style="background:#080810;border-radius:10px;padding:16px;margin-bottom:20px;">
        <div style="display:flex;justify-content:space-between;padding:6px 0;
          border-bottom:1px solid #1a1a2e;">
          <span style="color:#64748b;font-size:0.82rem;">Duration</span>
          <span style="color:#e2e8f0;font-size:0.82rem;">{duration_mins:.1f} minutes</span>
        </div>
        <div style="display:flex;justify-content:space-between;padding:6px 0;
          border-bottom:1px solid #1a1a2e;">
          <span style="color:#64748b;font-size:0.82rem;">Speed</span>
          <span style="color:#e2e8f0;font-size:0.82rem;">{total/duration_mins:.0f} URLs/min</span>
        </div>
        <div style="display:flex;justify-content:space-between;padding:6px 0;">
          <span style="color:#64748b;font-size:0.82rem;">Completed at</span>
          <span style="color:#e2e8f0;font-size:0.82rem;">{now}</span>
        </div>
      </div>

      <p style="color:#475569;font-size:0.78rem;text-align:center;margin:0;">
        Results saved to MongoDB · NexScrape
      </p>
    </div>
  </div>
</body>
</html>
"""
    return _send_email(f"✅ {job_name} Complete — {success_rate}% success", html, to)


def send_scrape_failed(job_name: str, error: str, to: str = None):
    """Send a failure alert email."""
    now = datetime.now().strftime("%B %d, %Y at %I:%M %p")
    html = f"""
<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#080810;font-family:Inter,sans-serif;">
  <div style="max-width:520px;margin:40px auto;background:#0f0f1e;border-radius:16px;
    border:1px solid #2a2a45;overflow:hidden;">
    <div style="background:linear-gradient(135deg,#ef4444,#b91c1c);padding:28px 32px;">
      <h1 style="color:#fff;margin:0;font-size:1.3rem;">🕷️ NexScrape</h1>
      <p style="color:rgba(255,255,255,0.8);margin:4px 0 0;font-size:0.85rem;">Scrape job failed</p>
    </div>
    <div style="padding:28px 32px;">
      <h2 style="color:#e2e8f0;font-size:1rem;margin:0 0 16px;">{job_name}</h2>
      <div style="background:#2d0d0d;border:1px solid #ef4444;border-radius:10px;padding:16px;margin-bottom:20px;">
        <p style="color:#f87171;font-size:0.85rem;margin:0;">{error}</p>
      </div>
      <p style="color:#64748b;font-size:0.78rem;">Failed at {now}</p>
    </div>
  </div>
</body>
</html>
"""
    return _send_email(f"❌ {job_name} Failed", html, to)


def send_test_email(to: str = None):
    """Send a test email to verify configuration."""
    html = """
<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#080810;font-family:Inter,sans-serif;">
  <div style="max-width:520px;margin:40px auto;background:#0f0f1e;border-radius:16px;
    border:1px solid #2a2a45;padding:32px;text-align:center;">
    <h1 style="color:#a78bfa;font-size:2rem;margin:0 0 8px;">🕷️</h1>
    <h2 style="color:#e2e8f0;margin:0 0 12px;">Email alerts working!</h2>
    <p style="color:#64748b;font-size:0.85rem;">
      Your NexScrape email notifications are configured correctly.
      You'll receive alerts when scraping jobs complete.
    </p>
  </div>
</body>
</html>
"""
    return _send_email("🕷️ NexScrape — Email alerts configured!", html, to)


if __name__ == "__main__":
    # Test the email
    print("Sending test email...")
    send_test_email()
