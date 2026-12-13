"""HTTP calls from the frontend to the two back-end services.

Addresses come from environment variables so the same image works in
Docker Compose and Kubernetes (both use the names "catalog" and "order").
"""
import os

import requests

CATALOG_URL = os.getenv("CATALOG_URL", "http://localhost:8001")
ORDER_URL = os.getenv("ORDER_URL", "http://localhost:8002")
TIMEOUT = 3


class ServiceError(Exception):
    def __init__(self, message: str, status_code: int = 503):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _get(url: str, **params):
    try:
        r = requests.get(url, params=params or None, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise ServiceError(f"Service unavailable ({exc.__class__.__name__})") from exc
    if r.status_code >= 400:
        raise ServiceError(_detail(r), r.status_code)
    return r.json()


def _detail(r) -> str:
    try:
        return r.json().get("detail", r.text)
    except ValueError:
        return r.text


def list_products(q: str | None = None) -> list[dict]:
    return _get(f"{CATALOG_URL}/products", **({"q": q} if q else {}))


def get_product(product_id: int) -> dict:
    return _get(f"{CATALOG_URL}/products/{product_id}")


def list_orders() -> list[dict]:
    return _get(f"{ORDER_URL}/orders")


def place_order(product_id: int, quantity: int) -> dict:
    try:
        r = requests.post(f"{ORDER_URL}/orders",
                          json={"product_id": product_id, "quantity": quantity}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise ServiceError(f"Order service unavailable ({exc.__class__.__name__})") from exc
    if r.status_code >= 400:
        raise ServiceError(_detail(r), r.status_code)
    return r.json()


def check(service: str) -> dict:
    """Ask a service's /readyz. Returns {"ok": bool, ...} and never raises."""
    base = {"catalog": CATALOG_URL, "order": ORDER_URL}[service]
    try:
        r = requests.get(f"{base}/readyz", timeout=2)
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        return {"ok": r.status_code == 200, "pod": data.get("pod", r.headers.get("X-Served-By", "?")),
                "version": data.get("version", r.headers.get("X-App-Version", "?")),
                "detail": "Ready" if r.status_code == 200 else str(data.get("detail", r.status_code))}
    except requests.RequestException as exc:
        return {"ok": False, "pod": "-", "version": "-", "detail": exc.__class__.__name__}
