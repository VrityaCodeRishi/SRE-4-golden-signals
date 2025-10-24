# Golden Metrics Observability

A simple project for Site Reliability Engineering practices. The repo demonstrates a Python microservice instrumented with the four Google SRE Golden Signals—latency, traffic, errors, saturation—and derives service-level indicators (SLIs) for a 99% availability SLO. Prometheus scrapes and records the metrics, Grafana renders dashboards, and Alertmanager hosts multi-window burn-rate alert.

---

## Contents at a Glance

| Area | Purpose |
| --- | --- |
| `service/` | Flask + Gunicorn app exporting Prometheus metrics for every request plus synthetic saturation gauges |
| `prometheus/` | Scrape config, recording rules for golden signals & SLO math, alert rules for incidents |
| `grafana/` | Provisioned Prometheus data source and prebuilt dashboards |
| `scripts/` | Synthetic load generator to exercise latency, error, and saturation scenarios |
| `docker-compose.yml` | One-command runtime that wires together the service, Prometheus, Alertmanager, and Grafana |

---

## Golden Signals & SLOs

The simulator exposes metrics mapping directly to the four golden signals:

- **Latency** – `service_request_latency_seconds` histogram feeds p95/p99 quantiles.
- **Traffic** – `service_requests_total` counter converted to `rate()` per endpoint.
- **Errors** – `service_request_errors_total` counter computes error ratios.
- **Saturation** – `service_worker_queue_depth`, `service_saturation_ratio`, and per-worker CPU gauges track back-pressure.

Recording rules under `prometheus/recording_rules.yml` derive short/long window SLIs and error-budget burn rates. Alerts in `prometheus/alert_rules.yml` implement:

- High latency (p95 > 500ms).
- Elevated error ratio (>5%).
- Saturation above 80%.
- 99% availability SLO fast- and slow-burn, plus direct objective breach.

---

## Prerequisites

- Docker Engine 24+ and the Compose plugin (`docker compose` CLI).
- Python 3.11+ (only required if you run the load generator outside Docker).
- Ports `8000`, `9090`, `9093`, and `3000` available on localhost.

Optional: `python3 -m venv .venv && source .venv/bin/activate` to install dependencies for local development.

---

## Quick Start

1. **Fetch the latest container images and build the app image**
   ```bash
   docker compose pull
   docker compose up --build
   ```
2. **Open the UIs**
   - Sample service: <http://localhost:8000/>
   - Prometheus: <http://localhost:9090/>
   - Grafana: <http://localhost:3000/> (user `admin`, password `admin`)
   - Alertmanager: <http://localhost:9093/>
3. **Verify metrics are flowing**
   - Prometheus query suggestions:
     - `rate(service_requests_total[1m])`
     - `histogram_quantile(0.95, sum(rate(service_request_latency_seconds_bucket[5m])) by (le))`
     - `service_saturation_ratio`
   - Grafana auto-provisions the **Golden Metrics & SLO Overview** dashboard under the “Golden Metrics” folder.

Stop the stack with `docker compose down` (add `-v` to clear Prometheus data between runs).

---

## Exercising the System

### Load Generator

Run the synthetic traffic script in a separate terminal:
```bash
python3 scripts/load_generator.py --concurrency 5 --duration 300
```

Flags:
- `--url` – target base URL (defaults to the local app).
- `--concurrency` – number of worker threads generating traffic.
- `--duration` – runtime in seconds (CTRL+C exits early).
- `--timeout` – per-request timeout.

The generator randomly mixes `fast`, `balanced`, and `slow` workloads. Slow modes induce latency spikes; random failures trigger the `ServiceError` exception to populate error counters.

### Grafana Dashboards

- **Request Rate** panel: validates traffic levels, groupable by endpoint.
- **Error Ratio**: highlights sustained failure windows.
- **Latency (p95/p99)**: overlays both quantiles for quick regression checks.
- **Saturation & Queue Depth**: shows saturation ratio alongside raw queue depth.
- **Error Budget Burn Rates**: visualizes 5m/30m/1h/6h windows for the 99% availability SLO.


## Configuration Files

- `prometheus/prometheus.yml` – scrape interval, rule file registration, and job definitions.
- `prometheus/recording_rules.yml` – golden signal quantiles, rates, and SLO math.
- `prometheus/alert_rules.yml` – alert definitions with severity labels and rich annotations.
- `prometheus/alertmanager.yml` – stub receiver; replace with Slack, PagerDuty, email, or webhook targets for real notifications.
- `grafana/provisioning/` – declares the Prometheus data source and the dashboards folder so Grafana loads everything automatically at startup.

When rules change, trigger a hot reload with:
```bash
curl -X POST http://localhost:9090/-/reload
```
or restart Prometheus via `docker compose restart prometheus`.

---

## Repository Layout

```
.
├── docker-compose.yml
├── grafana/
│   ├── dashboards/
│   │   └── golden-signals.json
│   └── provisioning/
│       ├── dashboards/
│       │   └── dashboard.yaml
│       └── datasources/
│           └── datasource.yaml
├── prometheus/
│   ├── alert_rules.yml
│   ├── alertmanager.yml
│   ├── prometheus.yml
│   └── recording_rules.yml
├── scripts/
│   └── load_generator.py
└── service/
    ├── Dockerfile
    ├── requirements.txt
    └── app/
        ├── __init__.py
        └── main.py
```
---

## Author

Anubhav Mandarwal ([Anubhav Mandarwal](https://github.com/VrityaCodeRishi))


## References

- [Google SRE Workbook – The Four Golden Signals](https://sre.google/sre-book/monitoring-distributed-systems/)
- [Prometheus Histogram Primer](https://prometheus.io/docs/practices/histograms/)
- [Grafana Provisioning Docs](https://grafana.com/docs/grafana/latest/administration/provisioning/)
- [Multi-Window, Multi-Burn Alerts](https://sre.google/workbook/alerting-on-slos/)
