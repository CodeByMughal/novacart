"""
NovaCart - frontend
-------------------
The web UI. It has no database of its own: every page is built by calling
catalog-service and order-service over HTTP.

Pages
  /                 shop (product grid, search)
  /product/<id>     product detail + order form
  /order (POST)     places an order through order-service
  /orders           order history
  /status           live health of every service (your demo screen)
  /healthz /readyz  probes for Kubernetes
  /metrics          Prometheus metrics (added by prometheus-flask-exporter)
"""
import os
import socket

from flask import Flask, abort, redirect, render_template, request, url_for
from prometheus_flask_exporter import PrometheusMetrics

import api
from version import ACCENT, VERSION

POD_NAME = os.getenv("POD_NAME", socket.gethostname())

app = Flask(__name__)
metrics = PrometheusMetrics(app)            # exposes /metrics
metrics.info("novacart_frontend_info", "Frontend version", version=VERSION)


@app.context_processor
def inject_globals():
    """Values every template can use (footer, theme colour)."""
    return {"version": VERSION, "accent": ACCENT, "pod": POD_NAME}


@app.after_request
def identity_headers(response):
    response.headers["X-Served-By"] = POD_NAME
    response.headers["X-App-Version"] = VERSION
    return response


@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    try:
        products = api.list_products(q or None)
        error = None
    except api.ServiceError as exc:
        products, error = [], f"Catalog is unavailable right now. {exc.message}"
    return render_template("index.html", products=products, q=q, error=error)


@app.route("/product/<int:product_id>")
def product(product_id: int):
    try:
        item = api.get_product(product_id)
    except api.ServiceError as exc:
        if exc.status_code == 404:
            abort(404)
        return render_template("index.html", products=[], q="", error=exc.message), 503
    return render_template("product.html", p=item, error=request.args.get("error"))


@app.route("/order", methods=["POST"])
def order():
    product_id = request.form.get("product_id", type=int)
    quantity = request.form.get("quantity", type=int, default=1)
    if not product_id or not quantity or quantity < 1:
        abort(400)
    try:
        placed = api.place_order(product_id, quantity)
    except api.ServiceError as exc:
        return redirect(url_for("product", product_id=product_id, error=exc.message))
    return redirect(url_for("orders", placed=placed["id"]))


@app.route("/orders")
def orders():
    try:
        rows, error = api.list_orders(), None
    except api.ServiceError as exc:
        rows, error = [], f"Order service is unavailable right now. {exc.message}"
    return render_template("orders.html", orders=rows, placed=request.args.get("placed", type=int),
                           error=error)


@app.route("/status")
def status():
    services = [
        {"key": "frontend", "name": "frontend", "ok": True, "pod": POD_NAME, "version": VERSION,
         "detail": "Serving this page"},
        {"key": "catalog", "name": "catalog-service", **api.check("catalog")},
        {"key": "order", "name": "order-service", **api.check("order")},
    ]
    # Each back-end's /readyz runs "SELECT 1", so a ready catalog means the DB answers too.
    db_ok = services[1]["ok"] or services[2]["ok"]
    services.append({"key": "database", "name": "PostgreSQL", "ok": db_ok, "pod": "postgres",
                     "version": "16", "detail": "Reachable" if db_ok else "No service can reach it"})
    return render_template("status.html", services=services,
                           all_ok=all(s["ok"] for s in services))


@app.route("/healthz")
@metrics.do_not_track()
def healthz():
    return {"status": "ok"}


@app.route("/readyz")
@metrics.do_not_track()
def readyz():
    return {"status": "ready", "service": "frontend", "pod": POD_NAME, "version": VERSION}


@app.errorhandler(404)
def not_found(_):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
