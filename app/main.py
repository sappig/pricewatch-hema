import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Form
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from .config import settings
from .db import Database
from .scraper import HemaScraper, validate_hema_url
from .notifications import NotificationService
from .monitor import Monitor
from .scheduler import ProductScheduler
from .utils import utc_now_iso

logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO), format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("hema-watcher")

DB = Database(settings.database_path)
scraper = HemaScraper()
notifications = NotificationService(DB)
monitor = Monitor(DB, scraper, notifications)
scheduler = ProductScheduler(DB, monitor, settings.check_interval_minutes)

app = FastAPI(title="HEMA Price Watcher", version="1.0.0")
base = Path(__file__).parent
app.mount("/static", StaticFiles(directory=base / "static"), name="static")
templates = Jinja2Templates(directory=base / "templates")


class ProductUpdate(BaseModel):
    enabled: bool | None = None
    interval_minutes: int | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.start()
    try:
        yield
    finally:
        scheduler.stop()


app = FastAPI(title="HEMA Price Watcher", version="1.0.0", lifespan=lifespan)
base = Path(__file__).parent
app.mount("/static", StaticFiles(directory=base / "static"), name="static")
templates = Jinja2Templates(directory=base / "templates")


class ProductUpdate(BaseModel):
    enabled: bool | None = None
    interval_minutes: int | None = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    with DB.connection() as conn:
        products = conn.execute("SELECT * FROM products ORDER BY created_at DESC").fetchall()
    return templates.TemplateResponse("dashboard.html", {"request": request, "products": products, "settings": settings})


@app.get("/api/products")
def list_products():
    with DB.connection() as conn:
        rows = conn.execute("SELECT * FROM products ORDER BY created_at DESC").fetchall()
    return {"products": [dict(row) for row in rows]}


@app.post("/api/products")
def add_product(url: str = Form(...), interval_minutes: int = Form(60)):
    try:
        clean_url = validate_hema_url(url)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    now = utc_now_iso()
    with DB.connection() as conn:
        existing = conn.execute("SELECT id FROM products WHERE url=?", (clean_url,)).fetchone()
        if existing:
            return {"id": existing["id"]}
        cur = conn.execute("""INSERT INTO products(url, enabled, interval_minutes, created_at, updated_at)
            VALUES (?, 1, ?, ?, ?)""", (clean_url, max(5, interval_minutes), now, now))
        product_id = cur.lastrowid
    try:
        monitor.check_product(product_id)
    except Exception as exc:
        log.warning("Initial product check failed for product %s", product_id)
        raise HTTPException(502, f"Could not retrieve product information: {exc}")
    return {"id": product_id}


@app.delete("/api/products/{product_id}")
def remove_product(product_id: int):
    with DB.connection() as conn:
        cur = conn.execute("DELETE FROM products WHERE id=?", (product_id,))
    if not cur.rowcount:
        raise HTTPException(404, "Product not found")
    return {"deleted": True}


@app.patch("/api/products/{product_id}")
def update_product(product_id: int, update: ProductUpdate):
    fields = []
    values = []
    if update.enabled is not None:
        fields.append("enabled=?")
        values.append(int(update.enabled))
    if update.interval_minutes is not None:
        fields.append("interval_minutes=?")
        values.append(max(5, update.interval_minutes))
    if not fields:
        raise HTTPException(422, "No changes supplied")
    with DB.connection() as conn:
        cur = conn.execute(f"UPDATE products SET {', '.join(fields)}, updated_at=? WHERE id=?", values + [utc_now_iso(), product_id])
    if not cur.rowcount:
        raise HTTPException(404, "Product not found")
    return {"updated": True}


@app.post("/api/products/{product_id}/check")
def check_product(product_id: int):
    try:
        data = monitor.check_product(product_id)
        return data
    except Exception as exc:
        raise HTTPException(502, str(exc))


@app.get("/api/products/{product_id}/history")
def product_history(product_id: int):
    with DB.connection() as conn:
        history = conn.execute("SELECT * FROM price_history WHERE product_id=? ORDER BY checked_at DESC LIMIT 500", (product_id,)).fetchall()
        promotions = conn.execute("SELECT * FROM promotion_history WHERE product_id=? ORDER BY changed_at DESC LIMIT 200", (product_id,)).fetchall()
    return {"history": [dict(r) for r in history], "promotions": [dict(r) for r in promotions]}


@app.get("/api/notifications")
def notification_history():
    with DB.connection() as conn:
        rows = conn.execute("SELECT * FROM notification_history ORDER BY created_at DESC LIMIT 500").fetchall()
        queue = conn.execute("SELECT id,dedupe_key,channel,status,attempts,next_attempt_at,last_error,delivered_at,created_at FROM notification_queue ORDER BY created_at DESC LIMIT 500").fetchall()
    return {"notifications": [dict(r) for r in rows], "queue": [dict(r) for r in queue]}


@app.post("/api/ntfy/test")
def test_ntfy():
    try:
        notifications.send_test_ntfy()
        notifications.process_queue()
        return {"sent": True}
    except Exception as exc:
        raise HTTPException(502, str(exc))
