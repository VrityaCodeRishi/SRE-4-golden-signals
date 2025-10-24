import atexit
import os
import random
import threading
import time
from collections import deque
from contextlib import suppress
from typing import Deque

from flask import Flask, Response, jsonify, request, g
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    Info,
    generate_latest,
)


REQUEST_LATENCY = Histogram(
    "service_request_latency_seconds",
    "Request latency distribution",
    labelnames=("endpoint",),
    buckets=(
        0.025,
        0.05,
        0.1,
        0.2,
        0.3,
        0.5,
        0.75,
        1.0,
        1.5,
        2.0,
        3.0,
    ),
)

REQUEST_TOTAL = Counter(
    "service_requests_total",
    "Total requests processed",
    labelnames=("endpoint", "method"),
)

ERROR_TOTAL = Counter(
    "service_request_errors_total",
    "Total error responses",
    labelnames=("endpoint", "method", "status_code"),
)

REQUESTS_IN_FLIGHT = Gauge(
    "service_requests_in_flight",
    "Concurrent in-flight requests",
)

QUEUE_DEPTH = Gauge(
    "service_worker_queue_depth",
    "Simulated background worker queue depth",
)

CPU_UTILIZATION = Gauge(
    "service_worker_cpu_utilization",
    "Synthetic CPU utilization per worker",
    labelnames=("worker",),
)

SATURATION_RATIO = Gauge(
    "service_saturation_ratio",
    "Synthetic saturation ratio derived from queue depth",
)

SERVICE_INFO = Info(
    "service_build_info",
    "Static information about the running service",
)


class ServiceError(RuntimeError):
    """Raised when the demo service wants to simulate an internal error."""


def _queue_simulator(
    stop_event: threading.Event, history: Deque[int], state: dict[str, float]
) -> None:
    """Continuously mutate queue depth and saturation gauges."""
    depth = 10
    capacity = 50
    while not stop_event.is_set():
        depth = max(0, min(capacity, depth + random.randint(-3, 5)))
        history.append(depth)
        if len(history) > 120:
            history.popleft()

        avg_depth = sum(history) / len(history)
        saturation = round(avg_depth / capacity, 3)
        QUEUE_DEPTH.set(depth)
        SATURATION_RATIO.set(saturation)
        state["depth"] = depth
        state["saturation"] = saturation

        for idx in range(1, 5):
            utilization = max(0.05, min(0.99, random.gauss(mu=avg_depth / capacity, sigma=0.1)))
            CPU_UTILIZATION.labels(worker=f"worker-{idx}").set(utilization)

        time.sleep(2.0)


def create_app() -> Flask:
    app = Flask(__name__)

    SERVICE_INFO.info(
        {
            "service": "golden-metrics-demo",
            "version": os.environ.get("APP_VERSION", "dev"),
        }
    )

    stop_event = threading.Event()
    queue_state: dict[str, float] = {"depth": 0, "saturation": 0.0}
    history: Deque[int] = deque(maxlen=120)
    queue_thread = threading.Thread(
        target=_queue_simulator,
        name="queue-simulator",
        args=(stop_event, history, queue_state),
        daemon=True,
    )
    queue_thread.start()

    @app.before_request
    def _start_metrics() -> None:
        g.start_time = time.perf_counter()
        g.metrics_accounted = False
        REQUESTS_IN_FLIGHT.inc()

    @app.after_request
    def _record_metrics(response):
        latency = time.perf_counter() - getattr(g, "start_time", time.perf_counter())
        endpoint = request.endpoint or "unknown"

        REQUEST_LATENCY.labels(endpoint=endpoint).observe(latency)
        REQUEST_TOTAL.labels(endpoint=endpoint, method=request.method).inc()

        if response.status_code >= 500:
            ERROR_TOTAL.labels(
                endpoint=endpoint, method=request.method, status_code=response.status_code
            ).inc()

        if not g.metrics_accounted:
            REQUESTS_IN_FLIGHT.dec()
            g.metrics_accounted = True

        response.headers["X-Process-Time"] = f"{latency:.4f}s"
        return response

    @app.teardown_request
    def _ensure_inflight_released(_exc):
        if getattr(g, "metrics_accounted", True):
            return
        REQUESTS_IN_FLIGHT.dec()
        g.metrics_accounted = True

    def _cleanup() -> None:
        if stop_event.is_set():
            return
        stop_event.set()
        with suppress(RuntimeError):
            queue_thread.join(timeout=1.0)

    atexit.register(_cleanup)

    @app.errorhandler(ServiceError)
    def _handle_service_error(exc: ServiceError):
        endpoint = request.endpoint or "unknown"
        ERROR_TOTAL.labels(endpoint=endpoint, method=request.method, status_code=500).inc()
        return jsonify({"error": str(exc), "hint": "Simulated failure"}), 500

    @app.errorhandler(Exception)
    def _handle_generic_error(exc: Exception):
        endpoint = request.endpoint or "unknown"
        ERROR_TOTAL.labels(endpoint=endpoint, method=request.method, status_code=500).inc()
        return jsonify({"error": "unexpected error", "detail": str(exc)}), 500

    @app.route("/")
    def index():
        workload_class = request.args.get("workload", "balanced")
        latency_budget = {"fast": 0.09, "balanced": 0.18, "slow": 0.35}.get(workload_class, 0.18)
        base_latency = random.expovariate(1 / latency_budget)

        jitter = random.uniform(0, 0.12)
        processing_time = min(1.5, base_latency + jitter)
        time.sleep(processing_time)

        if random.random() < 0.03:
            raise ServiceError("Downstream dependency timeout")

        payload = {
            "message": "Golden signals demo response",
            "processing_time_seconds": round(processing_time, 4),
            "queue_depth": int(queue_state["depth"]),
            "saturation_ratio": queue_state["saturation"],
        }
        return jsonify(payload)

    @app.route("/healthz")
    def health():
        return jsonify({"status": "ok"}), 200

    @app.route("/metrics")
    def metrics():
        return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

    return app


app = create_app()
