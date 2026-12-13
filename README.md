# NovaCart: CI/CD, Kubernetes and monitoring for a microservices app

A small online store built from three Python microservices and PostgreSQL, delivered by a Jenkins pipeline to a Minikube cluster and monitored with Prometheus and Grafana.

| Service | Tech | Port | Talks to |
| --- | --- | --- | --- |
| `frontend` | Flask + gunicorn, server-rendered UI | 5000 | catalog, order |
| `catalog-service` | FastAPI | 8000 | PostgreSQL |
| `order-service` | FastAPI | 8000 | catalog, PostgreSQL |
| `postgres` | PostgreSQL 16 | 5432 | |

## Repository map

```
Jenkinsfile                 the 8-stage pipeline (start here for the exam)
docker-compose.yml          run everything locally
docker-compose.test.yml     temporary test environment used by Stage 5
services/<name>/            code, Dockerfile, requirements.txt, unit tests
tests/functional/           Selenium end-to-end tests
k8s/                        Kubernetes manifests (namespace, postgres, catalog, order, frontend)
monitoring/                 Helm values, ServiceMonitor, Grafana dashboard
load/                       Locust script, experiment runner, HPA load generator
scripts/                    EC2 setup, availability probe, fault and HPA demos
LEARNING.md                 study guide: what to read, in which order, and how to test yourself
```

## Run it on your laptop

```bash
docker compose up --build
# open http://localhost:5000
```

Unit tests for one service:

```bash
cd services/catalog-service
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
pytest tests -v
```

Functional tests against the running Compose stack (needs Chrome locally):

```bash
pip install -r tests/functional/requirements.txt
BASE_URL=http://localhost:5000 pytest tests/functional -v
```

## Before the first pipeline run

1. Set `DOCKERHUB_USER` in `Jenkinsfile` to your DockerHub username.
2. Create three public DockerHub repositories: `novacart-catalog`, `novacart-order`, `novacart-frontend` (or let the first push create them).
3. In Jenkins, add a credential of type *Username with password*, ID `dockerhub-creds`, password = a DockerHub access token.
4. Change the passwords in `k8s/postgres/secret.yaml` and `monitoring/values.yaml`.
5. Create the job as *Pipeline script from SCM* and tick *GitHub hook trigger for GITScm polling*.
6. In GitHub, add the webhook `http://<elastic-ip>:8080/github-webhook/`.

## Demos

| Demo | Command |
| --- | --- |
| HPA scaling | `bash scripts/hpa-ramp.sh` and, in another terminal, `kubectl get hpa -n novacart -w` |
| Fault tolerance | `bash scripts/probe.sh` in one terminal, `bash scripts/fault-demo.sh` in another |
| Rolling update | Run the pipeline with `KEEP_DEPLOYMENT` ticked, start `scripts/probe.sh`, then edit `services/frontend/version.py` (VERSION 2.0.0, ACCENT `#22D3EE`), commit and push |
| Load experiments | `bash load/run_scenarios.sh` |

Reach the app and Grafana from your laptop with an SSH tunnel:

```bash
ssh -i key.pem -L 8081:$(minikube ip):30080 -L 3000:$(minikube ip):30300 -L 9090:$(minikube ip):30090 ubuntu@<elastic-ip>
```

Run `minikube ip` on the server first and put the IP into the command; it is usually `192.168.49.2`.
