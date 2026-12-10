import re
from decimal import Decimal, InvalidOperation


def parse_dutch_price(value) -> Decimal | None:
    if value is None:
        return None
    text = str(value)
    text = text.replace("€", "").replace("EUR", "").replace("\xa0", " ").strip()
    text = re.sub(r"[^0-9,.]", "", text)
    if not text:
        return None
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        amount = Decimal(text)
        return amount.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def format_eur(amount: Decimal | float | int | None) -> str:
    if amount is None:
        return "n/a"
    value = Decimal(str(amount)).quantize(Decimal("0.01"))
    return "€" + f"{value:.2f}".replace(".", ",")


def utc_now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
