"""
Generates monitoring/dashboards/novacart-dashboard.yaml: a ConfigMap holding the
NovaCart Grafana dashboard. Grafana's sidecar loads any ConfigMap labelled
grafana_dashboard=1, so the dashboard survives cleanup and re-installs.

Edit the PANELS list (titles, PromQL queries) and re-run:
    python3 monitoring/build_dashboard.py
Every query is plain PromQL: paste it into Prometheus' Graph tab to see what it does.
"""
import json
from pathlib import Path

NS = 'namespace="novacart"'

# (title, unit, [(promql, legend)], width, height, kind)
STATS = [
    ("Pods ready", "none", [(f'sum(kube_pod_status_ready{{{NS}, condition="true"}})', "ready")]),
    ("Catalog replicas", "none", [(f'kube_deployment_status_replicas_available{{{NS}, deployment="catalog"}}', "catalog")]),
    ("Requests / s (all services)", "reqps", [
        (f'sum(rate(http_requests_total{{{NS}, handler!="/metrics"}}[1m])) + sum(rate(flask_http_request_total{{{NS}}}[1m]))', "req/s")]),
    ("Catalog p95 response time", "s", [
        (f'histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{{NS}, job="catalog", handler!="/metrics"}}[1m])))', "p95")]),
]

PANELS = [
    ("CPU usage per pod (cores)", "short", [
        (f'sum by (pod) (rate(container_cpu_usage_seconds_total{{{NS}, container!="", container!="POD"}}[1m]))', "{{pod}}")]),
    ("Memory usage per pod", "bytes", [
        (f'sum by (pod) (container_memory_working_set_bytes{{{NS}, container!="", container!="POD"}})', "{{pod}}")]),
    ("Available replicas per deployment", "none", [
        (f'kube_deployment_status_replicas_available{{{NS}}}', "{{deployment}}"),
        (f'kube_horizontalpodautoscaler_status_desired_replicas{{{NS}}}', "HPA desired ({{horizontalpodautoscaler}})")]),
    ("Catalog CPU as % of request (HPA target = 50%)", "percent", [
        (f'100 * sum(rate(container_cpu_usage_seconds_total{{{NS}, container="catalog"}}[1m])) '
         f'/ sum(kube_pod_container_resource_requests{{{NS}, container="catalog", resource="cpu"}})', "avg CPU % of request")]),
    ("Container restarts", "none", [
        (f'sum by (pod) (kube_pod_container_status_restarts_total{{{NS}}})', "{{pod}}")]),
    ("Pods not ready", "none", [
        (f'sum by (pod) (kube_pod_status_ready{{{NS}, condition="false"}}) > 0', "{{pod}}")]),
    ("Request throughput per service (req/s)", "reqps", [
        (f'sum by (job) (rate(http_requests_total{{{NS}, handler!="/metrics"}}[1m]))', "{{job}}"),
        (f'sum(rate(flask_http_request_total{{{NS}}}[1m]))', "frontend")]),
    ("p95 response time per service", "s", [
        (f'histogram_quantile(0.95, sum by (le, job) (rate(http_request_duration_seconds_bucket{{{NS}, handler!="/metrics"}}[1m])))', "{{job}}"),
        (f'histogram_quantile(0.95, sum by (le) (rate(flask_http_request_duration_seconds_bucket{{{NS}}}[1m])))', "frontend")]),
    ("Error rate (5xx responses / s)", "reqps", [
        (f'sum by (job) (rate(http_requests_total{{{NS}, status=~"5.."}}[1m]))', "{{job}}"),
        (f'sum(rate(flask_http_request_total{{{NS}, status=~"5.."}}[1m]))', "frontend")]),
    ("Node CPU usage (%)", "percent", [
        ('100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle"}[1m])))', "node CPU %")]),
]

DS = {"type": "prometheus", "uid": "${datasource}"}


def targets(queries):
    return [{"datasource": DS, "expr": q, "legendFormat": legend, "refId": chr(65 + i)}
            for i, (q, legend) in enumerate(queries)]


def build() -> dict:
    panels, pid = [], 1
    for i, (title, unit, qs) in enumerate(STATS):
        panels.append({
            "id": pid, "type": "stat", "title": title, "datasource": DS,
            "gridPos": {"x": i * 6, "y": 0, "w": 6, "h": 4},
            "targets": targets(qs),
            "fieldConfig": {"defaults": {"unit": unit, "decimals": 2 if unit == "s" else None,
                                         "color": {"mode": "thresholds"},
                                         "thresholds": {"mode": "absolute",
                                                        "steps": [{"color": "#7C5CFF", "value": None}]}},
                            "overrides": []},
            "options": {"reduceOptions": {"calcs": ["lastNotNull"]}, "colorMode": "background",
                        "graphMode": "area", "textMode": "value"},
        })
        pid += 1
    for i, (title, unit, qs) in enumerate(PANELS):
        defaults = {"unit": unit, "custom": {"lineWidth": 2, "fillOpacity": 12, "showPoints": "never"}}
        if "HPA target" in title:
            defaults["custom"]["thresholdsStyle"] = {"mode": "line+area"}
            defaults["thresholds"] = {"mode": "absolute", "steps": [
                {"color": "transparent", "value": None}, {"color": "red", "value": 50}]}
        panels.append({
            "id": pid, "type": "timeseries", "title": title, "datasource": DS,
            "gridPos": {"x": (i % 2) * 12, "y": 4 + (i // 2) * 8, "w": 12, "h": 8},
            "targets": targets(qs),
            "fieldConfig": {"defaults": defaults, "overrides": []},
            "options": {"legend": {"displayMode": "list", "placement": "bottom"},
                        "tooltip": {"mode": "multi", "sort": "desc"}},
        })
        pid += 1
    return {
        "uid": "novacart-overview", "title": "NovaCart - Kubernetes & application overview",
        "tags": ["novacart"], "timezone": "browser", "schemaVersion": 39, "version": 1,
        "refresh": "10s", "time": {"from": "now-30m", "to": "now"},
        "templating": {"list": [{"name": "datasource", "type": "datasource", "query": "prometheus",
                                 "label": "Data source", "current": {}, "hide": 0}]},
        "panels": panels,
    }


def to_configmap(dashboard: dict) -> str:
    body = json.dumps(dashboard, indent=2, ensure_ascii=False)
    indented = "\n".join("    " + line for line in body.splitlines())
    return (
        "# GENERATED by monitoring/build_dashboard.py - edit that file, not this one.\n"
        "# Grafana's sidecar loads ConfigMaps labelled grafana_dashboard=1 automatically.\n"
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: novacart-dashboard\n"
        "  namespace: monitoring\n  labels:\n    grafana_dashboard: \"1\"\n"
        "data:\n  novacart-dashboard.json: |\n" + indented + "\n"
    )


if __name__ == "__main__":
    out = Path(__file__).parent / "dashboards" / "novacart-dashboard.yaml"
    out.parent.mkdir(exist_ok=True)
    out.write_text(to_configmap(build()), encoding="utf-8")
    print(f"wrote {out}")
