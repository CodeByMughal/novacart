"""
NovaCart - catalog-service
--------------------------
Owns the product list and stock levels.

Called by:  frontend (to show products), order-service (to check and reserve stock)
Calls:      PostgreSQL only

Endpoints
  GET  /products?q=<text>          list products (optional search)
  GET  /products/{id}              one product
  POST /products/{id}/reserve      reduce stock  body: {"quantity": 2}
  GET  /burn?ms=50                 burns CPU on purpose (for the HPA demo)
  GET  /healthz                    liveness  - "is the process alive?"
  GET  /readyz                     readiness - "can I serve traffic?" (checks the DB)
  GET  /metrics                    Prometheus metrics (added by the instrumentator)
"""
import os
import socket
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from db import Base, SessionLocal, engine
from models import Product

APP_VERSION = os.getenv("APP_VERSION", "1.0.0")
POD_NAME = os.getenv("POD_NAME", socket.gethostname())  # Kubernetes injects POD_NAME

SEED_PRODUCTS = [
    {"name": "Aurora Headphones", "category": "Audio", "emoji": "🎧", "price": 129.0, "stock": 40,
     "description": "Wireless over-ear headphones with active noise cancelling and 30-hour battery."},
    {"name": "Nebula Smartwatch", "category": "Wearables", "emoji": "⌚", "price": 199.0, "stock": 25,
     "description": "AMOLED display, heart-rate and sleep tracking, five-day battery."},
    {"name": "Photon Keyboard", "category": "Accessories", "emoji": "⌨️", "price": 89.0, "stock": 60,
     "description": "Low-profile mechanical keyboard with hot-swappable switches."},
    {"name": "Quasar Drone", "category": "Cameras", "emoji": "🛸", "price": 449.0, "stock": 8,
     "description": "Foldable 4K camera drone with three-axis gimbal."},
    {"name": "Orbit Speaker", "category": "Audio", "emoji": "🔊", "price": 69.0, "stock": 50,
     "description": "Portable waterproof speaker with deep bass."},
    {"name": "Comet Power Bank", "category": "Accessories", "emoji": "🔋", "price": 39.0, "stock": 100,
     "description": "20,000 mAh fast-charging power bank, USB-C in and out."},
    {"name": "Lumen Desk Lamp", "category": "Home", "emoji": "💡", "price": 49.0, "stock": 35,
     "description": "Dimmable LED lamp with adjustable colour temperature."},
    {"name": "Pulsar Webcam", "category": "Cameras", "emoji": "📷", "price": 79.0, "stock": 3,
     "description": "1080p webcam with auto-focus and dual microphones."},
]


def seed_if_empty() -> None:
    """Create the table and add demo products the first time the service starts."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if db.scalar(select(Product.id).limit(1)) is None:
            db.add_all(Product(**p) for p in SEED_PRODUCTS)
            db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # The DB may start a few seconds after us (Compose or Kubernetes), so retry.
    for attempt in range(30):
        try:
            seed_if_empty()
            break
        except Exception as exc:  # noqa: BLE001 - we really do want to retry on anything
            print(f"[catalog] database not ready ({exc.__class__.__name__}), retry {attempt + 1}/30")
            time.sleep(2)
    yield


app = FastAPI(title="NovaCart catalog-service", version=APP_VERSION, lifespan=lifespan)

# One line gives us http_requests_total and http_request_duration_seconds at /metrics.
# Fine-grained latency buckets (seconds) so the p95 in Grafana is accurate.
LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1, 2.5, 5)
Instrumentator().instrument(app, latency_lowr_buckets=LATENCY_BUCKETS).expose(app, include_in_schema=False)


@app.middleware("http")
async def add_identity_headers(request: Request, call_next):
    """Every response says which pod and version answered: handy for scaling and rollout demos."""
    response = await call_next(request)
    response.headers["X-Served-By"] = POD_NAME
    response.headers["X-App-Version"] = APP_VERSION
    return response


class ReserveRequest(BaseModel):
    quantity: int = Field(gt=0, le=100)


def to_dict(p: Product) -> dict:
    return {"id": p.id, "name": p.name, "category": p.category, "emoji": p.emoji,
            "price": p.price, "stock": p.stock, "description": p.description}


@app.get("/products")
def list_products(q: str | None = None):
    with SessionLocal() as db:
        stmt = select(Product).order_by(Product.id)
        if q:
            stmt = stmt.where(Product.name.ilike(f"%{q}%"))
        return [to_dict(p) for p in db.scalars(stmt)]


@app.get("/products/{product_id}")
def get_product(product_id: int):
    with SessionLocal() as db:
        product = db.get(Product, product_id)
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")
        return to_dict(product)


@app.post("/products/{product_id}/reserve")
def reserve(product_id: int, body: ReserveRequest):
    with SessionLocal() as db:
        # with_for_update locks the row so two orders cannot oversell the same stock.
        product = db.get(Product, product_id, with_for_update=True)
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")
        if product.stock < body.quantity:
            raise HTTPException(status_code=409, detail=f"Only {product.stock} left in stock")
        product.stock -= body.quantity
        db.commit()
        return to_dict(product)


@app.get("/burn")
def burn(ms: int = 50):
    """Spin the CPU for `ms` milliseconds. Used only to push the HPA past its CPU target."""
    ms = max(1, min(ms, 500))
    end = time.perf_counter() + ms / 1000
    x = 0
    while time.perf_counter() < end:
        x += 1
    return {"burned_ms": ms, "pod": POD_NAME}


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"database unavailable: {exc.__class__.__name__}")
    return {"status": "ready", "service": "catalog", "pod": POD_NAME, "version": APP_VERSION}
