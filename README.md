# IT Co-Pilot Agent

Autonomous IT operations co-pilot built with **LangGraph**, **FastMCP**, **ChromaDB**, **Gemini**, and **FastAPI**. It inspects application logs, deduplicates incidents, retrieves matching remediation runbooks via RAG, and produces Boss-reviewed Executive Incident Reports.

## Architecture: Boss + 4-Worker LangGraph

Defined in `agents/graph.py` (`build_graph` / `run_copilot`):

```
START
  └─► Worker 1: Log Scout (worker_log_scout)
        └─► Worker 2: Triage & Noise Filter (worker_triage)
              └─► Worker 3: Runbook Researcher (worker_runbook_researcher)
                    └─► Worker 4: Report Compiler (worker_report_compiler)
                          └─► Boss Agent: Supervisor (boss_supervisor)
                                ├─► revise (up to 2 retries) ──► Worker 4
                                └─► done ──► END (saves data/latest_report.md)
```

1. **Worker 1 — Log Scout (`worker_log_scout`)**: Connects to the local FastMCP log server (`mcp_servers/log_server.py`) over stdio to collect log statistics and `ERROR`/`CRITICAL` entries.
2. **Worker 2 — Triage (`worker_triage`)**: Deduplicates repeated log messages and ranks incidents by severity (`CRITICAL`, `ERROR`, `WARN`) and occurrence count.
3. **Worker 3 — Runbook Researcher (`worker_runbook_researcher`)**: Queries ChromaDB (`agents/runbook_rag.py`) for the closest operational runbook for each triaged incident.
4. **Worker 4 — Report Compiler (`worker_report_compiler`)**: Uses `ChatGoogleGenerativeAI` (default `gemini-3.5-flash-lite`) to draft a concise Markdown Executive Incident Report citing exact Runbook IDs and fix commands.
5. **Boss Agent — Supervisor (`boss_supervisor`)**: Verifies all expected services are covered, every incident cites a Runbook ID, and concrete fix commands are present. Rejects drafts with `REVISE: ...` (up to 2 revision loops) or approves and persists `data/latest_report.md`.

## MCP Server Tools

`mcp_servers/log_server.py` runs `FastMCP("IT-Log-Monitor")` over `data/logs/app.log` and exposes:

- `read_recent_logs(limit: int = 30)` — Returns the most recent log lines.
- `filter_errors_by_service(service: str = "", level: str = "ERROR")` — Filters logs by minimum severity (`INFO`, `WARN`, `ERROR`, `CRITICAL`) and optional service substring.
- `get_log_summary()` — Returns `total_lines`, `by_level` counts, and `errors_by_service` counts.

## ChromaDB RAG Runbooks

`agents/runbook_rag.py` manages a persistent ChromaDB collection (`it_runbooks`) stored in `data/chroma_db/`. On first query (or via `python -m agents.runbook_rag`), all Markdown runbooks in `data/runbooks/` are automatically indexed:

- `RB-001` (`db_connection_pool.md`) — Database connection pool exhaustion (`db-proxy`)
- `RB-002` (`ssl_cert_expiry.md`) — TLS/SSL certificate expiring (`web-gateway`)
- `RB-003` (`disk_space_critical.md`) — `/var/log` disk usage critical (`order-worker`)
- `RB-004` (`redis_connection_error.md`) — Redis cache connection refused (`auth-service`)
- `RB-005` (`payment_gateway_500.md`) — Upstream payment gateway 500 timeout (`payment-api`)

## Local Run Steps

1. **Create and activate a virtual environment, then install dependencies:**
   ```bash
   python -m venv .venv
   # Windows PowerShell: .venv\Scripts\Activate.ps1
   # Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables in `.env`:**
   ```env
   GEMINI_API_KEY=your_gemini_api_key
   # Optional:
   # GEMINI_MODEL=gemini-3.5-flash-lite
   # SCAN_INTERVAL_MINUTES=60
   # TELEGRAM_BOT_TOKEN=
   # TELEGRAM_CHAT_ID=
   ```

3. **Generate sample logs (optional):**
   ```bash
   python scripts/generate_logs.py
   ```

4. **Start the FastAPI dashboard:**
   ```bash
   uvicorn app:app --host 0.0.0.0 --port 8000 --reload
   ```
   Open `http://localhost:8000` to view reports, upload custom `.log` files (`POST /api/upload-logs`), simulate sample logs (`POST /api/simulate-logs`), or trigger a Boss Scan (`POST /api/scan`).

## AWS App Runner Deployment

1. **Build and push the Docker image to Amazon ECR:**
   ```bash
   aws ecr create-repository --repository-name it-copilot-agent --region us-east-1
   aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com

   docker build -t it-copilot-agent .
   docker tag it-copilot-agent:latest <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/it-copilot-agent:latest
   docker push <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/it-copilot-agent:latest
   ```

2. **Create the AWS App Runner service:**
   - **Source**: Container registry (Amazon ECR) — select the pushed image.
   - **Port**: `8000` (matches `EXPOSE 8000` and `uvicorn app:app --host 0.0.0.0 --port 8000` in `Dockerfile`).
   - **Health check**:
     - Protocol: `HTTP`
     - Path: `/health` (returns `{"status": "ok"}` with `200 OK`)
   - **Environment variables**: Add `GEMINI_API_KEY` (and optional `GEMINI_MODEL`, `SCAN_INTERVAL_MINUTES`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`).
   - *(Alternative)* Connect your GitHub repository directly in App Runner using a Python 3.12 runtime or the included `Dockerfile`.
