import json
import threading
import unittest
import urllib.request
import urllib.error
from app import make_server

class AppTests(unittest.TestCase):
    def setUp(self):
        self.server = make_server(port=0, demo_errors=True)
        self.url = "http://127.0.0.1:" + str(self.server.server_port)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, path, method="GET", body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path, data=data,
              headers={"Content-Type":"application/json"}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=3) as result:
                return result.status, result.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def test_health(self):
        status, body = self.request("/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "ok")
        self.assertEqual(json.loads(body)["student_name"], "Hammam Alnaqib")

    def test_page_and_budget(self):
        status, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("Hammam Alnaqib", body)
        status, body = self.request("/api/expenses")
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["count"], 11)
        self.assertEqual(result["total_try"], 98500)
        self.assertEqual(result["remaining_try"], 1500)

    def test_add_and_total(self):
        status, body = self.request("/api/expenses", "POST",
                                    {"category":"Maintenance","amount_try":"400.50"})
        self.assertEqual(status, 201)
        self.assertEqual(json.loads(body)["amount_try"], 400.50)
        result = json.loads(self.request("/api/expenses")[1])
        self.assertEqual(result["count"], 12)
        self.assertEqual(result["remaining_try"], 1099.50)

    def test_invalid_input_does_not_change_total(self):
        for invalid in [{"category":"", "amount_try":1},
                        {"category":"Test","amount_try":-1},
                        {"category":"Test","amount_try":"NaN"},
                        {"category":"Test","amount_try":"1.001"},
                        [], {"category":"Test","amount_try":"x"}]:
            self.assertEqual(self.request("/api/expenses","POST",invalid)[0], 400)
        self.assertEqual(json.loads(self.request("/api/expenses")[1])["count"], 11)

    def test_unknown_path_and_method(self):
        self.assertEqual(self.request("/does-not-exist")[0], 404)
        self.assertEqual(self.request("/health","POST",{})[0], 405)

    def test_metrics_include_actual_requests(self):
        self.request("/api/expenses")
        self.request("/api/expenses","POST",{"category":"bad","amount_try":-5})
        self.request("/api/expenses?demo_error=1")
        status, text = self.request("/metrics")
        self.assertEqual(status, 200)
        self.assertIn('budget_http_requests_total{method="GET",route="/api/expenses",status="200"} 1', text)
        self.assertIn('status="400"} 1', text)
        self.assertIn('status="503"} 1', text)
        self.assertIn('budget_http_request_duration_seconds_count 3', text)

    def test_demo_error_and_delay(self):
        self.assertEqual(self.request("/api/expenses?demo_error=1")[0], 503)
        self.assertEqual(self.request("/api/expenses?delay_ms=30")[0], 200)

if __name__ == "__main__":
    unittest.main()
