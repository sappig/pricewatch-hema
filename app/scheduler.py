import random
from apscheduler.schedulers.background import BackgroundScheduler
from .config import settings


class ProductScheduler:
    def __init__(self, db, monitor, interval_minutes=60):
        self.scheduler = BackgroundScheduler(timezone=settings.tz)
        self.db = db
        self.monitor = monitor
        self.interval_minutes = interval_minutes

    def start(self):
        self.scheduler.add_job(self.run_due, "interval", minutes=self.interval_minutes, jitter=random.randint(30, 300), id="due_checks", replace_existing=True)
        self.scheduler.add_job(self.retry_notifications, "interval", seconds=60, id="notification_queue", replace_existing=True)
        self.scheduler.start()

    def stop(self):
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)

    def run_due(self):
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        with self.db.connection() as conn:
            products = conn.execute("SELECT id, interval_minutes, last_success_at FROM products WHERE enabled=1").fetchall()
        for product in products:
            interval = product["interval_minutes"] or self.interval_minutes
            due = True
            if product["last_success_at"]:
                last = datetime.fromisoformat(product["last_success_at"])
                due = now >= last + timedelta(minutes=interval)
            if due:
                try:
                    self.monitor.check_product(product["id"])
                except Exception:
                    pass

    def retry_notifications(self):
        self.monitor.notifications.process_queue()
