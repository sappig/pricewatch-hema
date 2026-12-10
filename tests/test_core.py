from decimal import Decimal
from pathlib import Path

from app.utils import parse_dutch_price, format_eur
from app.scraper import HemaScraper


def test_normal_price():
    assert parse_dutch_price("€5.99") == Decimal("5.99")


def test_discounted_price():
    assert format_eur(parse_dutch_price("€4.49")) == "€4,49"


def test_fixture_scraping():
    html = (Path(__file__).parent / "fixtures" / "sample_product.html").read_text()
    data = HemaScraper().parse(html, "https://www.hema.nl/test/product.html")
    assert data["name"] == "Handdoek 50x100"
    assert data["current_price"] == Decimal("5.99")
    assert "1+1 GRATIS" in data["promotion_description"]


def test_promotion_text_variants():
    from bs4 import BeautifulSoup
    from app.scraper import extract_promotion_text
    for text in ["1+1 gratis", "2e halve prijs", "2+1 gratis", "25% korting", "3 voor €10"]:
        assert text.lower() in extract_promotion_text(BeautifulSoup(f"<div>{text}</div>", "lxml")).lower()


def test_failed_extraction():
    import pytest
    from app.scraper import ScrapeError
    with pytest.raises(ScrapeError):
        HemaScraper().parse("<html><body>No product data</body></html>", "https://www.hema.nl/test.html")
