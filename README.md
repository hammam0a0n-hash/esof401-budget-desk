# Budget Desk — ESOF401

**Hammam Alnaqib · Software Engineering**  
Final assignment: From Code to Production — Package, Deploy and Observe a Small Application.

A small Python HTTP application for a fictional monthly budget in Istanbul, Türkiye.
The sample salary is 100,000 TRY; seeded expenses are 98,500 TRY. The service
shows the balance and accepts additional expenses. It is a lab demonstration,
not a personal financial database; data is stored in RAM and resets on restart.

## Tools

| Phase | Tool |
|---|---|
| Packaging | Docker / Docker Compose |
| CI/CD | GitHub Actions |
| Monitoring | Prometheus + Grafana (one phase) |
| Logging (bonus) | Grafana Loki |

## Run the full stack

Prerequisites: Docker Engine or Docker Desktop including Compose v2, Python 3.10+
(for host verification), and approximately 8 GB RAM. From the repository root:

```sh
python3 -c 'import secrets; print("GRAFANA_ADMIN_PASSWORD="+secrets.token_hex(16))' > .env
docker compose config -q
docker compose up -d --build
python3 scripts/verify_stack.py --ready-only
```

On Windows, replace `python3` with `python` if necessary. The generated password is
local only; never commit `.env`. For this classroom lab the services bind to
loopback and Grafana allows anonymous read-only access. Change these settings,
add authentication/TLS, durable storage and remove demo faults before public deployment.

Open these addresses on your own computer:

- App: http://localhost:8080
- Health: http://localhost:8080/health
- Metrics: http://localhost:8080/metrics
- Prometheus targets: http://localhost:9090/targets
- Grafana: http://localhost:3000/d/budget-desk-esof401/budget-desk
- Loki readiness: http://localhost:3100/ready

## Generate and observe traffic

```sh
python3 scripts/traffic.py
python3 scripts/verify_stack.py
docker compose ps
docker compose logs app
```

The traffic script checks normal requests, a valid expense, invalid input, a
missing route, simulated 503 errors, and varied request durations. Demo failures
and delays are enabled only by `DEMO_ERRORS=1` (set for the isolated Compose lab).
Wait at least two Prometheus scrapes and refresh the dashboard if a rate or
latency panel initially has no data. Repeat traffic as needed.

Prometheus queries:
- `up{job="budget-desk"}`
- `sum(budget_http_requests_total{status=~"4..|5.."})`
- `sum by (status) (rate(budget_http_requests_total{route!="/health"}[1m]))`
- `histogram_quantile(0.95, sum by (le) (rate(budget_http_request_duration_seconds_bucket[1m])))`

In Grafana, open the provisioned dashboard. The two bottom panels show all
application logs and error-only logs. To use Explore, sign in as admin with the
password in your local .env and choose the Loki data source:

```logql
{app="budget-desk", student_name="Hammam Alnaqib"}
{app="budget-desk", student_name="Hammam Alnaqib", level="ERROR"}
```

The verification script retrieves actual Prometheus and Loki query results and
checks the Grafana dashboard through its API. Results are written into
`evidence/stack-verification.json`. For an optional live screenshot, install
Playwright and Chromium, then run `python3 scripts/capture_evidence.py`.

## API

| Method | Path | Result |
|---|---|---|
| GET | / | Browser interface |
| GET | /api/expenses | Budget summary and expense records |
| POST | /api/expenses | Validate and add an expense (201 or 400) |
| GET | /health | Application health |
| GET | /metrics | Prometheus text exposition |

```sh
curl -H 'Content-Type: application/json' -d '{"category":"Books","amount_try":250}' http://localhost:8080/api/expenses
curl -i 'http://localhost:8080/api/expenses?demo_error=1'
```

## Local tests without Docker

```sh
python3 -m py_compile app.py
python3 -m unittest discover -s tests -v
python3 app.py
```

Seven tests cover health, the page and initial budget, valid and invalid
expenses, unknown routes/methods, actual metrics and controlled demo errors.

## CI/CD

The workflow `.github/workflows/ci.yml` runs when the code is pushed or a pull
request is opened, and can be triggered manually. It compiles Python, tests,
builds the Docker image, starts the stack in a temporary runner, generates
traffic, checks live service results, uploads evidence, and removes the stack.
A green run demonstrates deployment to the isolated CI environment, not to a
permanent internet server. Download the artifact from the run summary.
The optional screenshot step uses a real headless Chromium browser.

## Stop

```sh
docker compose down
```

The application data and in-container monitoring/logging data are temporary.
To repeat the same demonstration from seed data, stop and start the stack.

## Evidence and scope

The local Python application and complete Docker stack have been verified.
[GitHub Actions run #1](https://github.com/hammam0a0n-hash/esof401-budget-desk/actions/runs/51389984230)
completed successfully on 23 December 2026: all seven tests, image build, stack
startup, generated traffic, live Prometheus/Loki checks, Grafana dashboard,
real browser screenshots, evidence artifact upload, and cleanup passed.
The run's `esof401-evidence` artifact contains the screenshots and raw logs.
The temporary runner is stopped at the end of the job; this is not an always-on hosted service.

AI assistance was used to draft and review the implementation, configuration,
test scripts and documentation. The student should run and understand each
configuration before submitting.
