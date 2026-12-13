import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import api  # noqa: E402
from app import app as flask_app  # noqa: E402

PRODUCTS = [
    {"id": 1, "name": "Aurora Headphones", "category": "Audio", "emoji": "🎧", "price": 129.0,
     "stock": 40, "description": "Wireless headphones."},
    {"id": 2, "name": "Pulsar Webcam", "category": "Cameras", "emoji": "📷", "price": 79.0,
     "stock": 3, "description": "1080p webcam."},
]


@pytest.fixture
def client():
    flask_app.config["TESTING"] = True
    return flask_app.test_client()


@pytest.fixture
def fake_backends(monkeypatch):
    """Replace every HTTP call in api.py with an in-memory fake."""
    state = {"orders": []}

    def list_products(q=None):
        return [p for p in PRODUCTS if not q or q.lower() in p["name"].lower()]

    def get_product(pid):
        for p in PRODUCTS:
            if p["id"] == pid:
                return p
        raise api.ServiceError("Product not found", 404)

    def place_order(pid, qty):
        p = get_product(pid)
        if qty > p["stock"]:
            raise api.ServiceError(f"Only {p['stock']} left in stock", 409)
        order = {"id": len(state["orders"]) + 1, "product_id": pid, "product_name": p["name"],
                 "emoji": p["emoji"], "quantity": qty, "unit_price": p["price"],
                 "total": p["price"] * qty, "status": "Confirmed", "created_at": "2026-12-12T10:00:00"}
        state["orders"].insert(0, order)
        return order

    monkeypatch.setattr(api, "list_products", list_products)
    monkeypatch.setattr(api, "get_product", get_product)
    monkeypatch.setattr(api, "place_order", place_order)
    monkeypatch.setattr(api, "list_orders", lambda: state["orders"])
    monkeypatch.setattr(api, "check", lambda s: {"ok": True, "pod": f"{s}-pod", "version": "1.0.0",
                                                  "detail": "Ready"})
    return state
