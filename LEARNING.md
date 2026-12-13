# Learning guide: how to study this project for the exam

Study in this order. Each lesson builds on the previous one, and each ends with things to break on purpose: watching something fail is the fastest way to understand why it is written the way it is.

For every file: read the comments, then cover the file and try to write it from memory. When you can rewrite a Dockerfile, a Deployment and the Jenkinsfile stages from memory, you are exam-ready.

---

## Lesson 1: Dockerfile

**Read:** `services/catalog-service/Dockerfile` (fully commented), then the other two.

**Core ideas**
- An image is a stack of layers; each instruction adds one.
- Layer caching: dependencies are copied and installed before the code, so a code change does not reinstall packages.
- `slim` base image, `--no-cache-dir`, `.dockerignore`: three ways to keep images small.
- Non-root `USER`: limits damage if the app is compromised.
- `EXPOSE` documents; it does not publish. `-p` (Compose `ports:`) or a Kubernetes Service publishes.
- Exec-form `CMD [...]` makes the app PID 1 so it receives SIGTERM and shuts down cleanly.
- `--host 0.0.0.0`: listening on 127.0.0.1 inside a container means nobody outside can reach it.

**Break it on purpose**
1. Move `COPY . .` above `RUN pip install`, build twice after editing `main.py`. Notice pip runs every time.
2. Change `--host 0.0.0.0` to `127.0.0.1`. The container runs but `curl localhost:8001` fails.
3. Delete `.dockerignore` and compare image sizes with `docker images`.

**Self-test**
- Why is `requirements.txt` copied separately?
- What is the difference between `CMD` and `RUN`?
- What would happen without `USER appuser`?

---

## Lesson 2: Docker Compose

**Read:** `docker-compose.yml`, then `docker-compose.test.yml`.

**Core ideas**
- Each service gets a DNS name on a private network: `http://catalog:8000`.
- `depends_on` with `condition: service_healthy` waits for a healthcheck, not just a start.
- Configuration comes from `environment:`; the same image runs anywhere.
- The test file uses the images Jenkins just built (`image:` with `${IMAGE_TAG}`), not `build:`.

**Break it on purpose:** stop the catalog container (`docker compose stop catalog`), then load the shop and the status page. The frontend shows a friendly error instead of crashing.

**Self-test:** Why does the test environment use `tmpfs` for Postgres? Why does the network have a fixed name?

---

## Lesson 3: Tests (pytest and Selenium)

**Read:** `services/order-service/tests/test_orders.py`, then `tests/functional/conftest.py` and `test_user_flows.py`.

**Core ideas**
- Unit tests check one service alone; other services are replaced with fakes (`monkeypatch`).
- Functional tests run a real browser against the real, running system.
- `--junitxml` produces the XML Jenkins turns into the Test Result page.
- The `pytest_runtest_makereport` hook saves a screenshot only when a test fails.
- Stable element ids keep Selenium tests working after a redesign.

**Break it on purpose:** change an expected value in one unit test and run `pytest`; then change `id="place-order"` in `product.html` and see which functional test fails and what screenshot it saves.

**Self-test:** Why can the order-service unit tests run without catalog-service? What is the difference between implicit and explicit waits?

---

## Lesson 4: Jenkinsfile

**Read:** `Jenkinsfile`, one stage at a time.

**Core ideas**
- Declarative structure: `pipeline > agent > options > triggers > parameters > environment > stages > post`.
- `githubPush()` + webhook = build on every push; no polling.
- `agent { docker { image ... reuseNode true } }` = run a stage inside a clean container but in the same workspace.
- A failed step fails its stage and skips everything after it: that is the quality gate.
- `post { always { ... } }` publishes results even when tests fail.
- `docker.withRegistry(..., 'dockerhub-creds')` logs in without the password ever appearing in the log.
- `IMAGE_TAG = BUILD_NUMBER-SHORT_SHA` ties every running pod to one build and one commit.
- Parameters change behaviour per run (`KEEP_DEPLOYMENT`, `CLEANUP_DELAY_MIN`).

**Break it on purpose:** push a commit with a syntax error in `main.py` (Stage 2 fails); push a failing test (Stage 3 fails, no image is built). Screenshot both for the report.

**Self-test:** What is the difference between `steps`, `stage` and `post`? Why `disableConcurrentBuilds()`? Why is `:latest` pushed but never deployed?

---

## Lesson 5: Kubernetes YAML

**Read in this order:** `k8s/namespace.yaml` → `postgres/secret.yaml` → `pv.yaml` → `pvc.yaml` → `postgres/deployment.yaml` → `postgres/service.yaml` → `catalog/deployment.yaml` (fully commented) → `catalog/service.yaml` → `catalog/hpa.yaml` → `frontend/service.yaml`.

**Core ideas**
- Every object has `apiVersion`, `kind`, `metadata`, `spec`.
- Labels connect everything: Deployment `selector` → pod labels ← Service `selector`.
- Deployment → ReplicaSet → Pods. The ReplicaSet replaces dead pods.
- Service types: ClusterIP (internal), NodePort (node IP + port), LoadBalancer (cloud).
- PV = the storage (admin, cluster-wide); PVC = the request (app, namespaced); they bind on size, access mode and `storageClassName`.
- Requests vs limits; HPA percentages are relative to the CPU request.
- Readiness removes a pod from the Service; liveness restarts the container.
- `maxUnavailable: 0` + readiness probe = zero-downtime rolling updates.
- `Recreate` for the database, because two Postgres pods must never share one data folder.

**Commands to know by heart**

```bash
kubectl get pods,svc,deploy,hpa,pvc -n novacart -o wide
kubectl describe pod <name> -n novacart      # events: why is it Pending / crashing?
kubectl logs <pod> -n novacart [-f] [--previous]
kubectl rollout status|history|undo deploy/frontend -n novacart
kubectl scale deploy/catalog --replicas=3 -n novacart
kubectl top pods -n novacart                  # needs metrics-server
kubectl exec -it <pod> -n novacart -- sh
```

**Break it on purpose**
1. Remove `storageClassName: manual` from the PVC: it binds to a dynamic volume instead of your PV.
2. Remove `resources.requests.cpu` from catalog: the HPA shows `<unknown>`.
3. Change the frontend Service selector to `app: front`: the site stops answering although all pods are Running.
4. Set `maxUnavailable: 1` and `replicas: 1`, then roll out: the probe log shows failed requests.

**Self-test:** Trace a request from your browser to the database, naming every Service and port. What is the difference between `port`, `targetPort` and `nodePort`?

---

## Lesson 6: Prometheus and Grafana

**Read:** `monitoring/values.yaml`, `monitoring/servicemonitor.yaml`, the queries in `monitoring/build_dashboard.py`.

**Core ideas**
- Prometheus pulls `/metrics` from every target every 15 s.
- Three sources: cAdvisor (container CPU, memory), kube-state-metrics (replicas, restarts, HPA, pod ready), your app (requests, latency).
- A ServiceMonitor tells the operator which Services to scrape.
- `rate(counter[1m])` turns an ever-growing counter into per-second speed.
- `histogram_quantile(0.95, ...)` turns latency buckets into a p95.
- Grafana stores nothing; it only queries Prometheus.

**Practice:** paste each dashboard query into Prometheus' *Graph* tab and change it (for example, `[1m]` to `[5m]`) to see what each part does.

**Self-test:** Why p95 instead of average? Why does a new HPA pod appear in Prometheus without any config change?

---

## Lesson 7: Experiments and analysis

**Read:** `load/locustfile.py`, `load/run_scenarios.sh`, `scripts/hpa-ramp.sh`.

**Core ideas**
- Weighted tasks model realistic users; `-u` users, `-r` spawn rate, `-t` duration.
- Compare runs on throughput, median, p95 and failures, not on averages alone.
- HPA reaction time = metrics-server scrape + HPA sync period + pod start + readiness.
- Every number in your report should come from a saved CSV or log.

---

## The 10 questions examiners ask most

1. Walk me from `git push` to a running pod.
2. Why tag images with the build number and commit?
3. What happens if the unit tests fail?
4. Deployment vs ReplicaSet vs Pod?
5. ClusterIP vs NodePort?
6. PV vs PVC; why is the PV not in a namespace?
7. How does HPA calculate the replica count?
8. Readiness vs liveness?
9. How did you prove zero downtime during the rolling update?
10. What did you find under load, and what did you change?
