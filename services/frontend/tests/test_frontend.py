"""Unit tests for the frontend. Back-end calls are faked in conftest.py."""
import api


def test_home_lists_products(client, fake_backends):
    r = client.get("/")
    assert r.status_code == 200
    assert b"Aurora Headphones" in r.data
    assert b"Pulsar Webcam" in r.data


def test_search_passes_query(client, fake_backends):
    r = client.get("/?q=webcam")
    assert b"Pulsar Webcam" in r.data
    assert b"Aurora Headphones" not in r.data


def test_low_stock_badge(client, fake_backends):
    assert b"Only 3 left" in client.get("/").data


def test_product_page(client, fake_backends):
    r = client.get("/product/1")
    assert r.status_code == 200
    assert b'id="place-order"' in r.data


def test_unknown_product_is_404(client, fake_backends):
    assert client.get("/product/999").status_code == 404


def test_order_redirects_to_orders_with_success(client, fake_backends):
    r = client.post("/order", data={"product_id": 1, "quantity": 2}, follow_redirects=True)
    assert r.status_code == 200
    assert b'id="order-success"' in r.data
    assert b"Aurora Headphones" in r.data


def test_order_over_stock_shows_error(client, fake_backends):
    r = client.post("/order", data={"product_id": 2, "quantity": 10}, follow_redirects=True)
    assert b'id="order-error"' in r.data
    assert b"Only 3 left" in r.data


def test_catalog_down_shows_friendly_error(client, monkeypatch):
    def boom(q=None):
        raise api.ServiceError("Service unavailable (ConnectionError)")
    monkeypatch.setattr(api, "list_products", boom)
    r = client.get("/")
    assert r.status_code == 200
    assert b'id="catalog-error"' in r.data


def test_status_page(client, fake_backends):
    r = client.get("/status")
    assert b'data-status="ok"' in r.data


def test_probes_and_headers(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert "X-Served-By" in r.headers
    assert client.get("/readyz").status_code == 200


def test_metrics(client, fake_backends):
    client.get("/")
    assert b"flask_http_request" in client.get("/metrics").data
