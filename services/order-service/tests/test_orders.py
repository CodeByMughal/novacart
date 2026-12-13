"""Unit tests for order-service.

catalog-service is NOT running here. We replace catalog_client's functions with
fakes (monkeypatch) so we test only order-service's own logic. That is the
difference between a unit test and the Selenium functional tests.
"""
import catalog_client

FAKE_PRODUCT = {"id": 1, "name": "Aurora Headphones", "emoji": "🎧", "price": 129.0, "stock": 40}


def fake_catalog(monkeypatch, reserve_error=None, product_error=None):
    calls = {"reserve": []}

    def get_product(pid):
        if product_error:
            raise product_error
        return FAKE_PRODUCT

    def reserve(pid, qty):
        if reserve_error:
            raise reserve_error
        calls["reserve"].append((pid, qty))
        return FAKE_PRODUCT

    monkeypatch.setattr(catalog_client, "get_product", get_product)
    monkeypatch.setattr(catalog_client, "reserve", reserve)
    return calls


def test_place_order_saves_it_and_reserves_stock(client, monkeypatch):
    calls = fake_catalog(monkeypatch)
    r = client.post("/orders", json={"product_id": 1, "quantity": 2})
    assert r.status_code == 201
    body = r.json()
    assert body["total"] == 258.0
    assert body["status"] == "Confirmed"
    assert calls["reserve"] == [(1, 2)]


def test_orders_are_listed_newest_first(client, monkeypatch):
    fake_catalog(monkeypatch)
    client.post("/orders", json={"product_id": 1, "quantity": 1})
    newest = client.post("/orders", json={"product_id": 1, "quantity": 3}).json()
    listed = client.get("/orders").json()
    assert listed[0]["id"] == newest["id"]


def test_not_enough_stock_returns_409(client, monkeypatch):
    fake_catalog(monkeypatch, reserve_error=catalog_client.CatalogError(409, "Only 3 left in stock"))
    r = client.post("/orders", json={"product_id": 8, "quantity": 50})
    assert r.status_code == 409
    assert "Only 3 left" in r.json()["detail"]


def test_unknown_product_returns_404(client, monkeypatch):
    fake_catalog(monkeypatch, product_error=catalog_client.CatalogError(404, "Product not found"))
    assert client.post("/orders", json={"product_id": 999, "quantity": 1}).status_code == 404


def test_catalog_down_returns_503(client, monkeypatch):
    fake_catalog(monkeypatch, product_error=catalog_client.CatalogError(503, "catalog-service unreachable"))
    assert client.post("/orders", json={"product_id": 1, "quantity": 1}).status_code == 503


def test_invalid_quantity_is_rejected(client):
    assert client.post("/orders", json={"product_id": 1, "quantity": 0}).status_code == 422


def test_health_ready_and_metrics(client):
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 200
    assert "http_requests_total" in client.get("/metrics").text
