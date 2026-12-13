"""Talks to catalog-service over HTTP.

Kept in its own module so unit tests can replace these two functions
(monkeypatch) and never need a running catalog.

CATALOG_URL is an environment variable:
  Docker Compose -> http://catalog:8000   (Compose service name)
  Kubernetes     -> http://catalog:8000   (Kubernetes Service name, resolved by cluster DNS)
"""
import os

import httpx

CATALOG_URL = os.getenv("CATALOG_URL", "http://localhost:8001")
TIMEOUT = httpx.Timeout(3.0)


class CatalogError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _call(method: str, path: str, **kwargs) -> dict:
    try:
        r = httpx.request(method, f"{CATALOG_URL}{path}", timeout=TIMEOUT, **kwargs)
    except httpx.HTTPError as exc:
        raise CatalogError(503, f"catalog-service unreachable ({exc.__class__.__name__})") from exc
    if r.status_code >= 400:
        detail = r.json().get("detail", r.text) if r.headers.get("content-type", "").startswith(
            "application/json") else r.text
        raise CatalogError(r.status_code, detail)
    return r.json()


def get_product(product_id: int) -> dict:
    return _call("GET", f"/products/{product_id}")


def reserve(product_id: int, quantity: int) -> dict:
    return _call("POST", f"/products/{product_id}/reserve", json={"quantity": quantity})
