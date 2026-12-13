"""
Locust load test for NovaCart.

Each simulated user behaves like a shopper: mostly browsing, sometimes
opening a product, occasionally ordering. Weights set how often each task runs.

Run headless (what run_scenarios.sh does):
    locust -f load/locustfile.py --headless -u 150 -r 10 -t 5m \
           --host http://$(minikube ip):30080 --csv results/high_hpa_on

Or with the web UI on port 8089 (nice for screenshots):
    locust -f load/locustfile.py --host http://$(minikube ip):30080
"""
import random

from locust import HttpUser, between, task

PRODUCT_IDS = [1, 2, 3, 4, 5, 6, 7]   # 8 (webcam) left out: only 3 in stock


class Shopper(HttpUser):
    wait_time = between(1, 3)          # think time between actions, in seconds

    @task(5)
    def browse_catalog(self):
        self.client.get("/", name="/ (home)")

    @task(2)
    def search(self):
        self.client.get("/", params={"q": random.choice(["drone", "audio", "lamp", "key"])},
                        name="/?q=(search)")

    @task(3)
    def view_product(self):
        self.client.get(f"/product/{random.choice(PRODUCT_IDS)}", name="/product/[id]")

    @task(1)
    def place_order(self):
        # allow_redirects=False: we measure the order itself, not the redirect target.
        with self.client.post("/order", data={"product_id": random.choice(PRODUCT_IDS), "quantity": 1},
                              allow_redirects=False, name="/order", catch_response=True) as r:
            # 302 to /orders = success; 302 back to the product page with an error
            # usually means "sold out", which is expected after long runs.
            if r.status_code == 302:
                r.success()
            else:
                r.failure(f"unexpected status {r.status_code}")

    @task(1)
    def view_orders(self):
        self.client.get("/orders", name="/orders")
