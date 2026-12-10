import tempfile

from app.db import Database
from app.utils import utc_now_iso


def test_database_persistence():
    with tempfile.TemporaryDirectory() as d:
        path = d + "/hema.db"
        db = Database(path)
        now = utc_now_iso()
        with db.connection() as conn:
            conn.execute("INSERT INTO products(url,name,current_price,created_at,updated_at) VALUES (?,?,?,?,?)", ("https://www.hema.nl/a.html", "A", "5.99", now, now))
            pid = conn.execute("SELECT id FROM products").fetchone()["id"]
            conn.execute("INSERT INTO price_history(product_id,checked_at,current_price,check_status) VALUES (?,?,?,?)", (pid, now, "5.99", "success"))
        db2 = Database(path)
        with db2.connection() as conn:
            assert conn.execute("SELECT name FROM products").fetchone()["name"] == "A"
            assert conn.execute("SELECT count(*) FROM price_history").fetchone()[0] == 1


def test_duplicate_notification_queue_entry():
    with tempfile.TemporaryDirectory() as d:
        db = Database(d + "/hema.db")
        now = utc_now_iso()
        with db.connection() as conn:
            conn.execute("INSERT INTO notification_queue(dedupe_key,channel,payload,status,next_attempt_at,created_at) VALUES (?,?,?,?,?,?)", ("same", "ntfy", "{}", "pending", now, now))
            conn.execute("INSERT OR IGNORE INTO notification_queue(dedupe_key,channel,payload,status,next_attempt_at,created_at) VALUES (?,?,?,?,?,?)", ("same", "ntfy", "{}", "pending", now, now))
            assert conn.execute("SELECT count(*) FROM notification_queue").fetchone()[0] == 1
