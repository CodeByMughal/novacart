"""Unit tests for catalog-service.

They run against a throw-away SQLite file, so no PostgreSQL is needed.
The DATABASE_URL is set in conftest.py BEFORE the app is imported.
"""


def test_list_returns_seeded_products(client):
    r = client.get("/products")
    assert r.status_code == 200
    assert len(r.json()) == 8


def test_search_filters_by_name(client):
    r = client.get("/products", params={"q": "drone"})
    names = [p["name"] for p in r.json()]
    assert names == ["Quasar Drone"]


def test_get_one_product(client):
    r = client.get("/products/1")
    assert r.status_code == 200
    assert r.json()["name"] == "Aurora Headphones"


def test_unknown_product_returns_404(client):
    assert client.get("/products/9999").status_code == 404


def test_reserve_reduces_stock(client):
    before = client.get("/products/2").json()["stock"]
    r = client.post("/products/2/reserve", json={"quantity": 3})
    assert r.status_code == 200
    assert r.json()["stock"] == before - 3


def test_reserve_more_than_stock_returns_409(client):
    r = client.post("/products/8/reserve", json={"quantity": 50})  # Pulsar Webcam has 3
    assert r.status_code == 409


def test_reserve_rejects_zero_quantity(client):
    assert client.post("/products/1/reserve", json={"quantity": 0}).status_code == 422


def test_health_and_ready(client):
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/readyz").status_code == 200


def test_responses_carry_identity_headers(client):
    r = client.get("/healthz")
    assert "X-Served-By" in r.headers
    assert "X-App-Version" in r.headers


def test_metrics_endpoint_is_exposed(client):
    client.get("/products")
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "http_requests_total" in r.text
