from decimal import Decimal

from .utils import utc_now_iso, format_eur


class Monitor:
    def __init__(self, db, scraper, notifications):
        self.db = db
        self.scraper = scraper
        self.notifications = notifications

    def check_product(self, product_id: int):
        with self.db.connection() as conn:
            product = conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
        if not product:
            raise ValueError("Product not found")
        checked_at = utc_now_iso()
        try:
            data = self.scraper.fetch(product["url"])
        except Exception as exc:
            with self.db.connection() as conn:
                conn.execute("UPDATE products SET last_checked_at=?, last_error=? WHERE id=?", (checked_at, str(exc)[:500], product_id))
                conn.execute("INSERT INTO check_history(product_id, checked_at, status, error) VALUES (?, ?, 'failed', ?)", (product_id, checked_at, str(exc)[:500]))
            raise

        old_price = Decimal(product["current_price"]) if product["current_price"] else None
        old_original = Decimal(product["original_price"]) if product["original_price"] else None
        old_promo = product["promotion_description"] or ""
        old_available = bool(product["availability"])
        new_price = data["current_price"]
        new_original = data["original_price"]
        new_promo = data["promotion_description"] or ""
        new_available = bool(data["availability"])
        baseline = product["last_success_at"] is None

        with self.db.connection() as conn:
            conn.execute("""UPDATE products SET name=?, image_url=?, current_price=?, original_price=?, promotional_price=?,
                promotion_description=?, availability=?, last_checked_at=?, last_success_at=?, last_error=?, updated_at=? WHERE id=?""",
                (data["name"], data["image_url"], str(new_price), str(new_original) if new_original else None,
                 str(data["promotional_price"]) if data["promotional_price"] else None, new_promo,
                 int(new_available), checked_at, checked_at, None, checked_at, product_id))
            latest = conn.execute("""SELECT current_price, original_price, promotion_description, availability
                FROM price_history WHERE product_id=? ORDER BY checked_at DESC LIMIT 1""", (product_id,)).fetchone()
            state_changed = latest is None or (
                latest["current_price"] != str(new_price)
                or (latest["original_price"] or None) != (str(new_original) if new_original else None)
                or (latest["promotion_description"] or "") != new_promo
                or bool(latest["availability"]) != new_available
            )
            if state_changed:
                conn.execute("""INSERT INTO price_history(product_id, checked_at, current_price, original_price,
                    promotion_description, availability, check_status) VALUES (?, ?, ?, ?, ?, ?, 'success')""",
                    (product_id, checked_at, str(new_price), str(new_original) if new_original else None,
                     new_promo, int(new_available)))
            conn.execute("INSERT INTO check_history(product_id, checked_at, status, error) VALUES (?, ?, 'success', NULL)", (product_id, checked_at))

        if not baseline:
            events = []
            if old_price is not None and new_price < old_price:
                reduction = old_price - new_price
                percent = int((reduction / old_price * 100).quantize(Decimal("1")))
                events.append(("price_drop", "HEMA Price Drop!",
                    f"Product: {data['name']}\n\nPrevious price: {format_eur(old_price)}\nNew price: {format_eur(new_price)}\n\nPrice reduction: {format_eur(reduction)} ({percent}%)", "tag"))
            elif old_price is not None and new_price > old_price:
                events.append(("price_increase", "HEMA Price Increase",
                    f"Product: {data['name']}\n\nPrevious price: {format_eur(old_price)}\nNew price: {format_eur(new_price)}", "chart_with_upwards_trend"))
            if not old_promo and new_promo:
                events.append(("promotion_new", "HEMA Promotion Detected!",
                    f"Product: {data['name']}\n\nRegular price: {format_eur(old_original or old_price)}\nCurrent price: {format_eur(new_price)}\n\nPromotion: {new_promo}", "shopping_cart"))
            elif old_promo and new_promo and old_promo != new_promo:
                events.append(("promotion_modified", "HEMA Promotion Updated",
                    f"Product: {data['name']}\n\nPrevious promotion: {old_promo}\nNew promotion: {new_promo}", "arrows_counterclockwise"))
            elif old_promo and not new_promo:
                events.append(("promotion_expired", "HEMA Promotion Expired",
                    f"Product: {data['name']}\n\nExpired promotion: {old_promo}\nCurrent price: {format_eur(new_price)}", "calendar"))
            if old_available and not new_available:
                events.append(("unavailable", "HEMA Product Unavailable",
                    f"Product: {data['name']}\n\nThe product is currently unavailable.", "warning"))
            elif not old_available and new_available:
                events.append(("available_again", "HEMA Product Available Again",
                    f"Product: {data['name']}\n\nThe product is available again at {format_eur(new_price)}.", "package"))

            for event_type, title, message, tag in events:
                dedupe = f"{product_id}:{event_type}:{checked_at[:10]}:{new_price}:{new_promo}"
                with self.db.connection() as conn:
                    existing = conn.execute("SELECT id FROM notification_history WHERE dedupe_key=?", (dedupe,)).fetchone()
                    if existing:
                        continue
                    conn.execute("""INSERT INTO notification_history(product_id, event_type, title, message, created_at, dedupe_key,
                        ntfy_status, email_status) VALUES (?, ?, ?, ?, ?, ?, 'queued', 'queued')""",
                        (product_id, event_type, title, message, checked_at, dedupe))
                self.notifications.send_change(data, event_type, title, message, dedupe)

            if old_promo != new_promo:
                status = "expired" if old_promo and not new_promo else ("modified" if old_promo else "new")
                with self.db.connection() as conn:
                    conn.execute("INSERT INTO promotion_history(product_id,promotion_description,status,changed_at) VALUES (?, ?, ?, ?)",
                                 (product_id, new_promo or old_promo, status, checked_at))
        else:
            if new_promo:
                with self.db.connection() as conn:
                    conn.execute("INSERT INTO promotion_history(product_id,promotion_description,status,changed_at) VALUES (?, ?, 'new', ?)",
                                 (product_id, new_promo, checked_at))
        return data
