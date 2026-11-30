"""
Stage 10c: send decision letters by email through Gmail SMTP, safely.

Settings come from a private .env file in the project folder (never committed):

    GMAIL_ADDRESS=you@gmail.com
    GMAIL_APP_PASSWORD=abcd efgh ijkl mnop     # Google account -> Security -> 2-Step Verification -> App passwords
    EMAIL_ALLOWLIST=you@gmail.com,friend@example.com,@yourdomain.com
    DRY_RUN=true                                # true = write .eml files to outbox/ instead of sending
    MAX_EMAILS_PER_HOUR=20
    ANTHROPIC_API_KEY=...                       # optional: AI-written letters

Safety rules
  * DRY_RUN is ON unless .env explicitly says DRY_RUN=false
  * only addresses on the allowlist can receive mail (exact address or @domain)
  * at most MAX_EMAILS_PER_HOUR real sends
  * every attempt is logged to outbox/send_log.csv (no passwords, ever)
"""
from __future__ import annotations

import csv
import os
import smtplib
import ssl
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTBOX = ROOT / "outbox"
LOG = OUTBOX / "send_log.csv"


def load_env(path: Path = ROOT / ".env") -> None:
    """Minimal .env reader: KEY=VALUE lines, # comments. Existing environment variables win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.split(" #")[0].strip().strip('"').strip("'"))


def settings() -> dict:
    load_env()
    allow = [a.strip().lower() for a in os.environ.get("EMAIL_ALLOWLIST", "").split(",") if a.strip()]
    return {"address": os.environ.get("GMAIL_ADDRESS", ""),
            "password": os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", ""),
            "allowlist": allow,
            "dry_run": os.environ.get("DRY_RUN", "true").strip().lower() != "false",
            "max_per_hour": int(os.environ.get("MAX_EMAILS_PER_HOUR", "20"))}


def allowed(to: str, allowlist: list[str]) -> bool:
    to = to.strip().lower()
    return any(to == a or (a.startswith("@") and to.endswith(a)) for a in allowlist)


def sent_last_hour() -> int:
    if not LOG.exists():
        return 0
    cutoff = datetime.now() - timedelta(hours=1)
    with open(LOG) as f:
        return sum(1 for r in csv.DictReader(f)
                   if r["status"] == "sent" and datetime.fromisoformat(r["time"]) > cutoff)


def log(to: str, subject: str, status: str, detail: str = "") -> None:
    OUTBOX.mkdir(exist_ok=True)
    new = not LOG.exists()
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "to", "subject", "status", "detail"])
        w.writerow([datetime.now().isoformat(timespec="seconds"), to, subject, status, detail])


def build(to: str, subject: str, body: str, sender: str) -> EmailMessage:
    m = EmailMessage()
    m["From"] = sender or "lend-smart-demo@localhost"
    m["To"] = to
    m["Subject"] = subject
    m.set_content(body + "\n\n--\nThis is a demonstration email from a data analytics portfolio project. "
                         "No real credit decision has been made.")
    return m


def send(to: str, subject: str, body: str) -> tuple[str, str]:
    """Returns (status, detail): status is one of sent / dry_run / blocked / error."""
    s = settings()
    if not allowed(to, s["allowlist"]):
        log(to, subject, "blocked", "recipient not on EMAIL_ALLOWLIST")
        return "blocked", f"{to} is not on EMAIL_ALLOWLIST in .env"
    msg = build(to, subject, body, s["address"])
    if s["dry_run"]:
        OUTBOX.mkdir(exist_ok=True)
        path = OUTBOX / f"{datetime.now():%Y%m%d_%H%M%S}_{to.replace('@', '_at_')}.eml"
        path.write_bytes(bytes(msg))
        log(to, subject, "dry_run", path.name)
        shown = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        return "dry_run", f"DRY_RUN is on: saved {shown} instead of sending"
    if not (s["address"] and s["password"]):
        log(to, subject, "error", "missing Gmail settings")
        return "error", "GMAIL_ADDRESS and GMAIL_APP_PASSWORD must be set in .env"
    if sent_last_hour() >= s["max_per_hour"]:
        log(to, subject, "blocked", "hourly limit reached")
        return "blocked", f"hourly limit of {s['max_per_hour']} emails reached"
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as smtp:
            smtp.login(s["address"], s["password"])
            smtp.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        log(to, subject, "error", "Gmail rejected the login")
        return "error", "Gmail rejected the login: check GMAIL_ADDRESS and the 16-character app password"
    except (smtplib.SMTPException, OSError) as e:
        log(to, subject, "error", type(e).__name__)
        return "error", f"could not send: {type(e).__name__}"
    log(to, subject, "sent")
    return "sent", f"sent to {to}"
