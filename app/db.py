import sqlite3
from contextlib import contextmanager
from pathlib import Path


class Database:
    def __init__(self, path: str):
        parent = Path(path).parent
        parent.mkdir(parents=True, exist_ok=True)
        if not parent.exists():
            raise RuntimeError(f"Database directory does not exist: {parent}")
        self.path = path
        self.init()

    def connect(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    @contextmanager
    def connection(self):
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init(self):
        with self.connection() as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY,
                url TEXT UNIQUE NOT NULL,
                name TEXT,
                image_url TEXT,
                current_price TEXT,
                original_price TEXT,
                promotional_price TEXT,
                promotion_description TEXT,
                availability INTEGER DEFAULT 1,
                enabled INTEGER DEFAULT 1,
                interval_minutes INTEGER,
                last_checked_at TEXT,
                last_success_at TEXT,
                last_error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY,
                product_id INTEGER NOT NULL,
                checked_at TEXT NOT NULL,
                current_price TEXT,
                original_price TEXT,
                promotion_description TEXT,
                availability INTEGER,
                check_status TEXT NOT NULL,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS promotion_history (
                id INTEGER PRIMARY KEY,
                product_id INTEGER NOT NULL,
                promotion_description TEXT,
                status TEXT NOT NULL,
                changed_at TEXT NOT NULL,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS notification_history (
                id INTEGER PRIMARY KEY,
                product_id INTEGER,
                event_type TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                ntfy_status TEXT,
                email_status TEXT,
                dedupe_key TEXT
            );
            CREATE TABLE IF NOT EXISTS notification_queue (
                id INTEGER PRIMARY KEY,
                dedupe_key TEXT NOT NULL,
                channel TEXT NOT NULL,
                title TEXT,
                message TEXT,
                payload TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0,
                next_attempt_at TEXT,
                last_error TEXT,
                delivered_at TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(dedupe_key, channel)
            );
            CREATE TABLE IF NOT EXISTS check_history (
                id INTEGER PRIMARY KEY,
                product_id INTEGER NOT NULL,
                checked_at TEXT NOT NULL,
                status TEXT NOT NULL,
                error TEXT,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_history_product ON price_history(product_id, checked_at);
            CREATE INDEX IF NOT EXISTS idx_queue_pending ON notification_queue(status, next_attempt_at);
            CREATE INDEX IF NOT EXISTS idx_notification_dedupe ON notification_history(dedupe_key);
            """)
