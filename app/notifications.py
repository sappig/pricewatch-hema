import json
import smtplib
from email.message import EmailMessage

import requests

from .config import settings
from .utils import format_eur


class NotificationService:
    def __init__(self, db):
        self.db = db

    def send_test_ntfy(self):
        if not settings.ntfy_enabled:
            raise RuntimeError("ntfy is disabled")
        if not settings.ntfy_topic:
            raise RuntimeError("NTFY_TOPIC is not configured")
        return self._send_ntfy("HEMA Price Watcher test", "Test notification — your HEMA watcher is configured.", "https://www.hema.nl")

    def _send_ntfy(self, title: str, message: str, click_url: str, tags="bell"):
        server = settings.ntfy_server.rstrip("/")
        if server.lower().startswith("https://ntfy.sh"):
            pass
        elif server.lower().startswith("https://"):
            pass
        elif not server.lower().startswith("http://"):
            raise RuntimeError("NTFY_SERVER must be an HTTP or HTTPS URL")
        url = server + "/" + settings.ntfy_topic
        headers = {
            "Title": title,
            "Priority": settings.ntfy_priority,
            "Tags": tags,
            "Click": click_url,
            "Content-Type": "text/plain; charset=utf-8",
        }
        if settings.ntfy_token:
            headers["Authorization"] = "Bearer " + settings.ntfy_token
        response = requests.post(url, data=message.encode("utf-8"), headers=headers, timeout=15)
        response.raise_for_status()
        return True

    def send_change(self, product: dict, event_type: str, title: str, message: str, dedupe_key: str):
        payload = json.dumps({"title": title, "message": message, "click": product["url"]}, ensure_ascii=False)
        if settings.ntfy_enabled and settings.ntfy_topic:
            self._enqueue(dedupe_key, "ntfy", title, message, payload)
        if settings.email_enabled:
            self._enqueue(dedupe_key, "email", title, message, payload)

    def _enqueue(self, dedupe_key, channel, title, message, payload):
        from .utils import utc_now_iso
        with self.db.connection() as conn:
            conn.execute("""INSERT OR IGNORE INTO notification_queue
                (dedupe_key, channel, title, message, payload, status, next_attempt_at, created_at)
                VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)""",
                (dedupe_key, channel, title, message, payload, utc_now_iso(), utc_now_iso()))

    def process_queue(self):
        from .utils import utc_now_iso
        now = utc_now_iso()
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM notification_queue WHERE status='pending' AND (next_attempt_at IS NULL OR next_attempt_at <= ?)", (now,)).fetchall()
        for row in rows:
            payload = json.loads(row["payload"])
            try:
                if row["channel"] == "ntfy":
                    self._send_ntfy(payload["title"], payload["message"], payload["click"])
                else:
                    self._send_email(payload["title"], payload["message"], payload["click"])
                with self.db.connection() as conn:
                    conn.execute("UPDATE notification_queue SET status='delivered', delivered_at=? WHERE id=?", (utc_now_iso(), row["id"]))
            except Exception as exc:
                attempts = row["attempts"] + 1
                delay = min(3600, 60 * (2 ** min(attempts - 1, 6)))
                from datetime import datetime, timedelta, timezone
                next_attempt = (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat()
                with self.db.connection() as conn:
                    conn.execute("UPDATE notification_queue SET attempts=?, next_attempt_at=?, last_error=? WHERE id=?",
                                 (attempts, next_attempt, str(exc)[:500], row["id"]))

    def _send_email(self, title, message, click_url):
        if not all([settings.smtp_host, settings.smtp_from, settings.smtp_to]):
            raise RuntimeError("SMTP configuration is incomplete")
        email = EmailMessage()
        email["Subject"] = title
        email["From"] = settings.smtp_from
        email["To"] = settings.smtp_to
        email.set_content(message + "\n\nView product: " + click_url)
        email.add_alternative("<p>" + message.replace("\n", "<br>") + '</p><p><a href="' + click_url + '">View product</a></p>', subtype="html")
        if settings.smtp_use_tls and settings.smtp_port == 465:
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
            if settings.smtp_use_tls:
                server.starttls()
        try:
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(email)
        finally:
            server.quit()
