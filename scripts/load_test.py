"""Measure how many telemetry requests per second one backend accepts.

Create a machine for this, because the test writes data to it, then run:

    SENTINEL_MACHINE_CODE=... python scripts/load_test.py --url http://127.0.0.1:8000

Raise SENTINEL_RATE_LIMIT_PER_MINUTE on that backend first, or most requests get HTTP 429.
"""

import argparse
import collections
import os
import statistics
import threading
import time

import requests


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--clients", type=int, default=20, help="requests in flight at the same time")
    parser.add_argument("--seconds", type=int, default=20)
    args = parser.parse_args()
    code = os.environ.get("SENTINEL_MACHINE_CODE")
    if not code:
        raise SystemExit("Set SENTINEL_MACHINE_CODE first")

    times, results, lock = [], collections.Counter(), threading.Lock()
    stop_at = time.monotonic() + args.seconds

    def client(number):
        session = requests.Session()
        session.headers["Authorization"] = f"Bearer {code}"
        name = f"load-{number}"
        # An agent sends one metric plus one health report per watched service in each cycle.
        payloads = [
            ("/metrics", {"service_name": name, "cpu": 20, "memory": 30, "disk": 40}),
            ("/services/health", {"service_name": name, "running": True, "process_cpu": 5, "process_memory": 5}),
        ]
        while time.monotonic() < stop_at:
            for path, body in payloads:
                started = time.monotonic()
                try:
                    status = session.post(args.url.rstrip("/") + path, json=body, timeout=30).status_code
                except requests.RequestException as error:
                    status = type(error).__name__
                with lock:
                    times.append(time.monotonic() - started)
                    results[status] += 1

    threads = [threading.Thread(target=client, args=(number,)) for number in range(args.clients)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    rate = results[200] / args.seconds
    print(f"Results: {dict(results)}")
    print(f"Accepted: {rate:.0f} requests per second")
    if len(times) > 1:
        print(f"Time: median {statistics.median(times) * 1000:.0f} ms, 95% under {statistics.quantiles(times, n=20)[-1] * 1000:.0f} ms")
    print(f"About {int(rate * 10 / 2)} agents that each watch one service every 10 seconds")


if __name__ == "__main__":
    main()
