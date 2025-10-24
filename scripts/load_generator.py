#!/usr/bin/env python3
from __future__ import annotations

import argparse
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait


def issue_request(base_url: str, workload: str, timeout: float) -> tuple[float, int]:
    params = urllib.parse.urlencode({"workload": workload})
    url = f"{base_url}?{params}"
    start = time.perf_counter()
    status_code = 0
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            status_code = response.getcode()
            response.read()
    except urllib.error.HTTPError as exc:
        status_code = exc.code
    except Exception:
        status_code = -1
    latency = time.perf_counter() - start
    return latency, status_code


def worker(
    base_url: str,
    stop_event: threading.Event,
    timeout: float,
    workloads: tuple[str, ...],
) -> None:
    rng = random.Random()
    while not stop_event.is_set():
        workload = rng.choices(
            workloads,
            weights=(0.6, 0.3, 0.1),
        )[0]
        issue_request(base_url, workload, timeout)
        time.sleep(rng.uniform(0.05, 0.2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default="http://localhost:8000/",
        help="Target base URL (default: %(default)s)",
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=120,
        help="Duration to run in seconds (default: %(default)s)",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=4,
        help="Number of worker threads (default: %(default)s)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=3.0,
        help="Per-request timeout in seconds (default: %(default)s)",
    )
    args = parser.parse_args()

    stop_event = threading.Event()
    workloads = ("fast", "balanced", "slow")

    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        futures = [
            executor.submit(worker, args.url.rstrip("/"), stop_event, args.timeout, workloads)
            for _ in range(args.concurrency)
        ]
        try:
            time.sleep(args.duration)
        except KeyboardInterrupt:
            print("Interrupted, stopping load...")
        finally:
            stop_event.set()
            wait(futures)


if __name__ == "__main__":
    main()
