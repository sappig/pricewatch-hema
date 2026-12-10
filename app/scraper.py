import ipaddress
import json
import random
import re
import socket
import time
from decimal import Decimal
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .utils import parse_dutch_price


class ScrapeError(RuntimeError):
    pass


def validate_hema_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("URL must start with http:// or https://")
    host = (parsed.hostname or "").lower()
    if host != "hema.nl" and not host.endswith(".hema.nl"):
        raise ValueError("Only HEMA product URLs are allowed")
    if not parsed.path:
        raise ValueError("A full HEMA product URL is required")
    return f"https://{host}{parsed.path}" + (("?" + parsed.query) if parsed.query else "")


def assert_public_url(url: str):
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise ScrapeError("Only HTTPS HEMA URLs are allowed")
    host = parsed.hostname
    if not host:
        raise ScrapeError("Invalid URL")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except socket.gaierror as exc:
        raise ScrapeError("Could not resolve HEMA hostname") from exc
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified:
            raise ScrapeError("Refusing URL with private or local DNS resolution")


class HemaScraper:
    def __init__(self, timeout=20):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "HEMA-Price-Watcher/1.0 (+local monitoring; respectful rate limiting)",
            "Accept-Language": "nl-NL,nl;q=0.9,en;q=0.8",
        })

    def fetch(self, url: str) -> dict:
        url = validate_hema_url(url)
        assert_public_url(url)
        last_error = None
        for attempt in range(4):
            try:
                current_url = url
                for _ in range(5):
                    assert_public_url(current_url)
                    response = self.session.get(current_url, timeout=self.timeout, allow_redirects=False)
                    if response.is_redirect or response.is_permanent_redirect:
                        location = response.headers.get("Location")
                        if not location:
                            break
                        current_url = urljoin(current_url, location)
                        next_host = (urlparse(current_url).hostname or "").lower()
                        if next_host != "hema.nl" and not next_host.endswith(".hema.nl"):
                            raise ScrapeError("Redirect left the HEMA domain")
                        continue
                    response.raise_for_status()
                    final_host = (urlparse(current_url).hostname or "").lower()
                    if final_host != "hema.nl" and not final_host.endswith(".hema.nl"):
                        raise ScrapeError("Redirect left the HEMA domain")
                    return self.parse(response.text, current_url)
                raise ScrapeError("Too many redirects")
            except requests.RequestException as exc:
                last_error = exc
                time.sleep((2 ** attempt) + random.uniform(0.1, 0.8))
        raise ScrapeError(f"HEMA request failed: {last_error}")

    def parse(self, html: str, canonical_url: str) -> dict:
        soup = BeautifulSoup(html, "lxml")
        name = None
        image_url = None
        current_price = None
        original_price = None
        promotional_price = None
        availability = True

        for script in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(script.string or script.get_text())
            except Exception:
                continue
            items = data if isinstance(data, list) else [data]
            for item in items:
                if isinstance(item, dict) and (item.get("@type") == "Product" or "Product" in str(item.get("@type", ""))):
                    name = name or item.get("name")
                    image = item.get("image")
                    if isinstance(image, list): image = image[0] if image else None
                    if isinstance(image, dict): image = image.get("url")
                    image_url = image_url or image
                    offers = item.get("offers")
                    if isinstance(offers, list): offers = offers[0] if offers else None
                    if isinstance(offers, dict):
                        current_price = parse_dutch_price(offers.get("price"))
                        original_price = parse_dutch_price(offers.get("priceSpecification", {}).get("price") if isinstance(offers.get("priceSpecification"), dict) else offers.get("price"))
                        availability = str(offers.get("availability", "")).lower().endswith("instock") or offers.get("availability") is None

        if not name:
            og_title = soup.select_one('meta[property="og:title"]')
            title = soup.select_one("title")
            tag = og_title or title or soup.select_one('[itemprop="name"]') or soup.select_one("h1")
            if tag:
                name = tag.get("content") or tag.get_text(" ", strip=True)
                if name:
                    name = re.sub(r"\s+-\s+HEMA$", "", name).strip()
        if not image_url:
            tag = soup.select_one('[itemprop="image"]') or soup.select_one('meta[property="og:image"]')
            image_url = tag.get("content") or tag.get("src") if tag else None
        if not current_price:
            match = re.search(r'(?:fromIncludingVat|toIncludingVat)\\?"?\s*[:=]\s*(\d+(?:\.\d+)?)', html)
            if match:
                current_price = Decimal(match.group(1)).quantize(Decimal("0.01"))

        if not name or current_price is None:
            raise ScrapeError("Could not extract a valid product name and current price")

        return {
            "name": name,
            "url": canonical_url,
            "current_price": current_price,
            "original_price": original_price,
            "promotional_price": promotional_price,
            "promotion_description": extract_promotion_text(soup),
            "image_url": urljoin(canonical_url, image_url) if image_url else None,
            "availability": availability,
        }

def extract_promotion_text(soup: BeautifulSoup) -> str:
    patterns = re.compile(r"(?i)(1\s*\+\s*1\s*gratis|2e\s+halve\s+prijs|2\s*\+\s*1\s*gratis|\d+\s+voor\s*(?:€|eur)?\s*\d|\d+%\s*(?:korting|off)|korting|gratis)")
    candidates = []
    for element in soup.select("[class*='promotion'], [class*='offer'], [class*='discount'], [data-testid*='promo']"):
        text = " ".join(element.get_text(" ", strip=True).split())
        if text and patterns.search(text):
            candidates.append(text)
    for element in soup.find_all(["span", "div", "p"]):
        text = " ".join(element.get_text(" ", strip=True).split())
        if text and patterns.search(text) and not any(noise in text.lower() for noise in ("thuisbezorgd", "bezorging", "verzending", "nieuwsbrief", "schrijf je", "gratis afhalen", "altijd op de hoogte")):
            candidates.append(text)
    unique = []
    for text in candidates:
        if text not in unique:
            unique.append(text)
    return " | ".join(unique[:5]) or ""
