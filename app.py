"""Budget Desk API | ESOF401 | Hammam Alnaqib.
A small, dependency-free HTTP service with metrics and structured logging.
"""
import json
import logging
import os
import queue
import sys
import threading
import time
import urllib.request
from collections import Counter
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from uuid import uuid4

STUDENT_NAME = "Hammam Alnaqib"
SALARY_CENTS = 10_000_000
APP_NAME = "budget-desk"
BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5)
ROUTES = {"/", "/api/expenses", "/health", "/metrics"}
SEED = [("Rent - Basaksehir", 40000), ("Site dues", 4500),
        ("Household bills", 3500), ("University installment", 16000),
        ("Phone installment", 4000), ("Car installment", 12000),
        ("Food and drinks", 10000), ("Clothing", 2000),
        ("Healthcare", 1500), ("Leisure", 2000), ("Transport", 3000)]
HTML = (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")


class LogSink:
    """Always write JSON to stdout; optionally send a bounded queue to Loki."""
    def __init__(self, url=""):
        self.url = url.rstrip("/")
        self.queue = queue.Queue(maxsize=500)
        if self.url:
            threading.Thread(target=self._worker, daemon=True).start()

    def emit(self, level, event, **fields):
        stamp = time.time_ns()
        record = {"timestamp_ns": str(stamp), "level": level, "event": event,
                  "app": APP_NAME, "student_name": STUDENT_NAME, **fields}
        line = json.dumps(record, separators=(",", ":"), ensure_ascii=True)
        print(line, flush=True)
        if self.url:
            try:
                self.queue.put_nowait((str(stamp), level, line))
            except queue.Full:
                # Logging failure must not block the request path.
                print(json.dumps({"level": "WARNING", "event": "log_queue_full",
                                  "student_name": STUDENT_NAME}), flush=True)

    def _worker(self):
        while True:
            item = self.queue.get()
            batch = [item]
            while len(batch) < 50:
                try:
                    batch.append(self.queue.get_nowait())
                except queue.Empty:
                    break
            streams = {}
            for stamp, level, line in batch:
                streams.setdefault(level, []).append([stamp, line])
            payload = json.dumps({"streams": [
                {"stream": {"app": APP_NAME, "level": level,
                            "student_name": STUDENT_NAME},
                 "values": sorted(values, key=lambda v: int(v[0]))}
                for level, values in streams.items()]}).encode()
            for attempt in range(3):
                try:
                    req = urllib.request.Request(self.url + "/loki/api/v1/push",
                        data=payload, headers={"Content-Type": "application/json"},
                        method="POST")
                    with urllib.request.urlopen(req, timeout=2) as response:
                        if response.status == 204:
                            break
                except (OSError, urllib.error.URLError):
                    if attempt == 2:
                        print(json.dumps({"level": "WARNING", "event": "loki_unavailable",
                                          "student_name": STUDENT_NAME}), flush=True)
                    else:
                        time.sleep(0.5 * (attempt + 1))
            for _ in batch:
                self.queue.task_done()


class Budget:
    def __init__(self, seed=True, loki_url="", demo_errors=False):
        self.lock = threading.Lock()
        self.expenses = [{"id": i + 1, "category": category, "cents": amount * 100}
                         for i, (category, amount) in enumerate(SEED)] if seed else []
        self.requests = Counter()
        self.hist = [0] * len(BUCKETS)
        self.durations_sum = 0.0
        self.durations_count = 0
        self.logs = LogSink(loki_url)
        self.demo_errors = demo_errors

    def snapshot(self):
        with self.lock:
            records = [dict(x) for x in self.expenses]
        total = sum(x["cents"] for x in records)
        return {"student_name": STUDENT_NAME, "salary_try": SALARY_CENTS / 100,
                "total_try": total / 100, "remaining_try": (SALARY_CENTS-total) / 100,
                "count": len(records), "expenses": [
                    {"id": x["id"], "category": x["category"],
                     "amount_try": x["cents"] / 100} for x in records]}

    def add(self, data):
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        category = data.get("category")
        if not isinstance(category, str) or not 1 <= len(category.strip()) <= 60:
            raise ValueError("Category must contain 1-60 characters")
        try:
            amount = Decimal(str(data.get("amount_try")))
            if not amount.is_finite() or not Decimal("0.01") <= amount <= Decimal("1000000"):
                raise ValueError("Amount must be between 0.01 and 1,000,000 TRY")
            cents = amount * 100
            if cents != cents.to_integral_value():
                raise ValueError("Use at most two decimal places")
        except (InvalidOperation, TypeError):
            raise ValueError("Amount must be a valid decimal") from None
        with self.lock:
            if len(self.expenses) >= 1000:
                raise ValueError("Expense list is full")
            row = {"id": len(self.expenses) + 1, "category": category.strip(),
                   "cents": int(cents)}
            self.expenses.append(row)
        return {"id": row["id"], "category": row["category"],
                "amount_try": row["cents"] / 100}

    def observe(self, method, route, status, elapsed):
        with self.lock:
            self.requests[(method, route, status)] += 1
            self.durations_sum += elapsed
            self.durations_count += 1
            for index, upper in enumerate(BUCKETS):
                if elapsed <= upper:
                    self.hist[index] += 1

    def metrics(self):
        # Prometheus text exposition, with fixed route/status labels.
        with self.lock:
            rows = ["# HELP budget_http_requests_total HTTP requests handled.",
                    "# TYPE budget_http_requests_total counter"]
            for (method, route, status), count in sorted(self.requests.items()):
                rows.append(f'budget_http_requests_total{{method="{method}",route="{route}",status="{status}"}} {count}')
            rows += ["# HELP budget_http_request_duration_seconds Request handling time.",
                     "# TYPE budget_http_request_duration_seconds histogram"]
            for upper, count in zip(BUCKETS, self.hist):
                rows.append(f'budget_http_request_duration_seconds_bucket{{le="{upper}"}} {count}')
            rows += [f'budget_http_request_duration_seconds_bucket{{le="+Inf"}} {self.durations_count}',
                     f'budget_http_request_duration_seconds_sum {self.durations_sum:.9f}',
                     f'budget_http_request_duration_seconds_count {self.durations_count}',
                     "# HELP budget_expense_records Current expense records.",
                     "# TYPE budget_expense_records gauge",
                     f"budget_expense_records {len(self.expenses)}",
                     "# HELP budget_expense_total_try Current total expenses in TRY.",
                     "# TYPE budget_expense_total_try gauge",
                     f'budget_expense_total_try {sum(x["cents"] for x in self.expenses)/100:.2f}']
        return "\n".join(rows) + "\n"


class Handler(BaseHTTPRequestHandler):
    server_version = "BudgetDesk/1.0"
    def log_message(self, fmt, *args):
        pass  # Structured request log below is the single source of truth.

    def respond(self, status, body, content_type="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=True).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")

    def handle_request(self, method):
        start = time.perf_counter()
        path = urlsplit(self.path).path
        route = path if path in ROUTES else "/unknown"
        query = parse_qs(urlsplit(self.path).query)
        request_id = uuid4().hex[:12]
        status, message = 200, "request_completed"
        state = self.server.budget
        try:
            if method == "GET" and path == "/":
                self.respond(200, HTML.encode(), "text/html; charset=utf-8")
            elif method == "GET" and path == "/health":
                self.respond(200, {"status": "ok", "app": APP_NAME, "student_name": STUDENT_NAME})
            elif method == "GET" and path == "/metrics":
                self.respond(200, state.metrics().encode(), "text/plain; version=0.0.4; charset=utf-8")
            elif method == "GET" and path == "/api/expenses":
                if state.demo_errors and query.get("demo_error") == ["1"]:
                    status, message = 503, "demo_service_unavailable"
                    self.respond(status, {"error": "Controlled demonstration error"})
                else:
                    if state.demo_errors:
                        try:
                            delay = min(500, max(0, int(query.get("delay_ms", ["0"])[0])))
                        except ValueError:
                            delay = 0
                        time.sleep(delay / 1000)
                    self.respond(200, state.snapshot())
            elif method == "POST" and path == "/api/expenses":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= 8192:
                        raise ValueError("Invalid request body size")
                    data = json.loads(self.rfile.read(length).decode("utf-8"))
                    row = state.add(data)
                    status, message = 201, "expense_added"
                    self.respond(status, row)
                except (ValueError, UnicodeError, json.JSONDecodeError) as exc:
                    status, message = 400, "invalid_expense"
                    self.respond(status, {"error": str(exc)})
            elif path in ROUTES:
                status, message = 405, "method_not_allowed"
                self.respond(status, {"error": "Method not allowed"})
            else:
                status, message = 404, "route_not_found"
                self.respond(status, {"error": "Not found"})
        except (BrokenPipeError, ConnectionResetError):
            status, message = 499, "client_disconnected"
        except Exception:
            status, message = 500, "unexpected_error"
            try:
                self.respond(status, {"error": "Internal server error"})
            except OSError:
                pass
        finally:
            elapsed = time.perf_counter() - start
            if route != "/metrics":  # Scrapes do not inflate user-traffic metrics.
                state.observe(method, route, status, elapsed)
            if route not in ("/metrics", "/health") or status >= 400:
                level = "ERROR" if status >= 500 else "WARNING" if status >= 400 else "INFO"
                state.logs.emit(level, message, request_id=request_id, method=method,
                                route=route, status=status, duration_ms=round(elapsed * 1000, 3))


def make_server(host="127.0.0.1", port=8080, seed=True, loki_url="", demo_errors=False):
    server = ThreadingHTTPServer((host, port), Handler)
    server.budget = Budget(seed=seed, loki_url=loki_url, demo_errors=demo_errors)
    return server


if __name__ == "__main__":
    httpd = make_server(os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8080")),
                        loki_url=os.getenv("LOKI_URL", ""),
                        demo_errors=os.getenv("DEMO_ERRORS", "0") == "1")
    httpd.budget.logs.emit("INFO", "server_started", address=str(httpd.server_address))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
