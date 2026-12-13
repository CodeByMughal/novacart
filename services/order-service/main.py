"""
NovaCart - order-service
------------------------
Places orders. This is the service that makes the app "interdependent":
it cannot work without catalog-service.

Called by:  frontend
Calls:      catalog-service (check product, reserve stock), PostgreSQL (save order)

Endpoints
  POST /orders        body: {"product_id": 1, "quantity": 2}
  GET  /orders        newest first
  GET  /healthz       liveness
  GET  /readyz        readiness (checks the DB)
  GET  /metrics       Prometheus metrics
"""
import os
import socket
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field
from sqlalchemy import select, text

import catalog_client
from db import Base, SessionLocal, engine
from models import Order

APP_VERSION = os.getenv("APP_VERSION", "1.0.0")
POD_NAME = os.getenv("POD_NAME", socket.gethostname())


@asynccontextmanager
async def lifespan(_: FastAPI):
    for attempt in range(30):
        try:
            Base.metadata.create_all(bind=engine)
            break
        except Exception as exc:  # noqa: BLE001
            print(f"[order] database not ready ({exc.__class__.__name__}), retry {attempt + 1}/30")
            time.sleep(2)
    yield


app = FastAPI(title="NovaCart order-service", version=APP_VERSION, lifespan=lifespan)
# Fine-grained latency buckets (seconds) so the p95 in Grafana is accurate.
LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1, 2.5, 5)
Instrumentator().instrument(app, latency_lowr_buckets=LATENCY_BUCKETS).expose(app, include_in_schema=False)


@app.middleware("http")
async def add_identity_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Served-By"] = POD_NAME
    response.headers["X-App-Version"] = APP_VERSION
    return response


class OrderRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=100)


def to_dict(o: Order) -> dict:
    return {"id": o.id, "product_id": o.product_id, "product_name": o.product_name,
            "emoji": o.emoji, "quantity": o.quantity, "unit_price": o.unit_price,
            "total": o.total, "status": o.status, "created_at": o.created_at.isoformat()}


@app.post("/orders", status_code=201)
def place_order(body: OrderRequest):
    try:
        product = catalog_client.get_product(body.product_id)   # 1. does it exist?
        catalog_client.reserve(body.product_id, body.quantity)   # 2. take the stock
    except catalog_client.CatalogError as exc:
        # Pass catalog's answer through: 404 unknown product, 409 not enough stock, 503 down.
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    order = Order(product_id=product["id"], product_name=product["name"],
                  emoji=product.get("emoji", ""), quantity=body.quantity,
                  unit_price=product["price"], total=round(product["price"] * body.quantity, 2),
                  status="Confirmed")
    with SessionLocal() as db:                                     # 3. save the order
        db.add(order)
        db.commit()
        db.refresh(order)
        return to_dict(order)


@app.get("/orders")
def list_orders(limit: int = 50):
    with SessionLocal() as db:
        rows = db.scalars(select(Order).order_by(Order.id.desc()).limit(limit))
        return [to_dict(o) for o in rows]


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
    return {"status": "ready", "service": "order", "pod": POD_NAME, "version": APP_VERSION}
