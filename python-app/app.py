import logging
import math
import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)

VERSION = "2.0"
MESSAGE = "Hello from Python 2.0!"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")


@app.get("/api/message")
def message():
    return jsonify(message=MESSAGE, application="Kubernetes homework")


@app.get("/api/info")
def info():
    return jsonify(hostname=socket.gethostname(), version=VERSION)


def is_prime(number):
    if number < 2:
        return False

    for divisor in range(2, math.isqrt(number) + 1):
        if number % divisor == 0:
            return False

    return True


@app.get("/api/compute")
def compute():
    try:
        seconds = float(request.args.get("seconds", "1"))

        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError

    except ValueError:
        return jsonify(error="Invalid seconds parameter"), 400

    seconds = min(seconds, 15)
    start = time.monotonic()
    deadline = start + seconds

    number = 2
    count = 0

    while time.monotonic() < deadline:
        if is_prime(number):
            count += 1
        number += 1

    return jsonify(
        hostname=socket.gethostname(),
        execution_time=round(time.monotonic() - start, 3),
        calculation="prime numbers",
        result=count,
    )


@app.get("/health")
def health():
    return jsonify(status="ok"), 200


def send_request(backend_url, duration):
    try:
        response = requests.get(
            f"{backend_url}/api/compute",
            params={"seconds": duration},
            timeout=30,
        )
        response.raise_for_status()
        logging.info("Response: %s", response.json())
    except (requests.RequestException, ValueError) as error:
        logging.warning("Request failed: %s", error)


def load_generator():
    backend_url = os.environ["BACKEND_URL"].rstrip("/")
    interval = float(os.environ["REQUEST_INTERVAL"])
    duration = float(os.environ["COMPUTE_DURATION"])
    concurrency = int(os.environ["CONCURRENT_REQUESTS"])

    logging.info(
        "Load generator started: URL=%s interval=%s duration=%s concurrency=%s",
        backend_url, interval, duration, concurrency,
    )

    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        while True:
            futures = [
                executor.submit(send_request, backend_url, duration)
                for _ in range(concurrency)
            ]

            for future in futures:
                future.result()

            time.sleep(interval)


if __name__ == "__main__":
    mode = os.getenv("APP_MODE", "server")

    if mode == "server":
        app.run(host="0.0.0.0", port=5000, threaded=True)
    elif mode == "load-generator":
        load_generator()
    else:
        raise ValueError(f"Unknown APP_MODE: {mode}")
