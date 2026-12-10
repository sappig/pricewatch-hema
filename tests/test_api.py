from fastapi.testclient import TestClient


def test_health_and_dashboard():
    import app.main as main
    client = TestClient(main.app)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/").status_code == 200


def test_invalid_hema_url():
    from app.scraper import validate_hema_url
    try:
        validate_hema_url("https://example.com/product")
    except ValueError:
        return
    raise AssertionError("non-HEMA URL accepted")
