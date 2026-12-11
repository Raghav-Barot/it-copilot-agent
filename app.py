import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response

from agents.graph import REPORT_FILE, run_copilot
from mcp_servers.log_server import LOG_FILE
from scripts.generate_logs import generate_sample_logs

load_dotenv()

SCAN_INTERVAL_MINUTES = int(os.getenv("SCAN_INTERVAL_MINUTES", "60"))
scan_lock = asyncio.Lock()
last_scan_meta = {"timestamp": None, "status": "idle", "summary": {}}


async def send_telegram_alert(report_text: str) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": report_text[:4000]}
    async with httpx.AsyncClient(timeout=15) as client:
        await client.post(url, json=payload)


async def execute_boss_scan() -> dict:
    if scan_lock.locked():
        return {"status": "already_running"}

    async with scan_lock:
        last_scan_meta["status"] = "running"
        try:
            result = await run_copilot()
            last_scan_meta["timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            last_scan_meta["status"] = "approved"
            last_scan_meta["summary"] = result.get("log_summary", {})
            await send_telegram_alert(result["final_report"])
            return {
                "status": "ok",
                "timestamp": last_scan_meta["timestamp"],
                "summary": last_scan_meta["summary"],
                "report": result["final_report"],
            }
        except Exception as exc:
            last_scan_meta["status"] = f"error: {exc}"
            return {"status": "error", "detail": str(exc)}


async def scheduled_boss_loop():
    while True:
        await asyncio.sleep(SCAN_INTERVAL_MINUTES * 60)
        await execute_boss_scan()


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(scheduled_boss_loop())
    yield
    task.cancel()


app = FastAPI(title="IT Co-Pilot Command Center", lifespan=lifespan)

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>IT Co-Pilot | Boss Agent Command Center</title>
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%230f172a'/%3E%3Cpath d='M32 10L52 20v14c0 12.5-8.5 21.5-20 24-11.5-2.5-20-11.5-20-24V20l20-10z' fill='%2338bdf8'/%3E%3Cpath d='M24 33l6 6 11-12' stroke='%230f172a' stroke-width='5' stroke-linecap='round' stroke-linejoin='round' fill='none'/%3E%3C/svg%3E" />
  <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 2rem; }
    .container { max-width: 920px; margin: 0 auto; }
    header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 1rem; border-bottom: 1px solid #334155; padding-bottom: 1rem; margin-bottom: 1.5rem; }
    h1 { margin: 0; font-size: 1.5rem; color: #38bdf8; }
    .meta { font-size: 0.875rem; color: #94a3b8; margin-top: 0.25rem; }
    .actions { display: flex; gap: 0.75rem; }
    button { background: #2563eb; color: #fff; border: none; padding: 0.65rem 1.1rem; border-radius: 8px; font-weight: 600; cursor: pointer; }
    button.secondary { background: #334155; }
    button:disabled { opacity: 0.55; cursor: not-allowed; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 1.5rem 2rem; line-height: 1.65; }
    pre { background: #020617; padding: 1rem; border-radius: 8px; overflow-x: auto; border: 1px solid #1e293b; white-space: pre-wrap; word-break: break-word; }
    code { font-family: ui-monospace, SFMono-Regular, monospace; font-size: 0.9rem; color: #7dd3fc; }
    h2, h3 { color: #f8fafc; margin-top: 1.5rem; }
    hr { border: none; border-top: 1px solid #334155; margin: 1.25rem 0; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>IT Co-Pilot — Boss Agent Command Center</h1>
        <div class="meta" id="statusText">Loading latest report...</div>
      </div>
      <div class="actions">
        <input type="file" id="logFileInput" accept=".log,.txt,text/plain" style="display: none;" onchange="uploadLogs(event)" />
        <button class="secondary" id="uploadBtn" onclick="document.getElementById('logFileInput').click()">Upload .log File</button>
        <button class="secondary" id="logsBtn" onclick="regenerateLogs()">Simulate New Logs</button>
        <button id="scanBtn" onclick="runScan()">Run Boss Scan Now</button>
      </div>
    </header>
    <div class="card" id="reportBox">Loading...</div>
  </div>

  <script>
    async function loadLatest() {
      const res = await fetch('/api/report');
      const data = await res.json();
      document.getElementById('statusText').textContent =
        data.timestamp ? `Last Boss Review: ${data.timestamp}` : 'Loaded saved report from disk';
      document.getElementById('reportBox').innerHTML = marked.parse(data.report || '_No report yet. Click "Run Boss Scan Now"._');
    }

    async function runScan() {
      const btn = document.getElementById('scanBtn');
      const status = document.getElementById('statusText');
      btn.disabled = true;
      btn.textContent = 'Agents Working...';
      status.textContent = 'Worker 1 (MCP) -> Worker 2 -> Worker 3 (RAG) -> Worker 4 -> Boss Agent...';
      try {
        const res = await fetch('/api/scan', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') {
          status.textContent = `Boss Approved at ${data.timestamp}`;
          document.getElementById('reportBox').innerHTML = marked.parse(data.report);
        } else {
          status.textContent = `Scan error: ${data.detail || data.status}`;
        }
      } finally {
        btn.disabled = false;
        btn.textContent = 'Run Boss Scan Now';
      }
    }

    async function regenerateLogs() {
      const btn = document.getElementById('logsBtn');
      btn.disabled = true;
      await fetch('/api/simulate-logs', { method: 'POST' });
      document.getElementById('statusText').textContent = 'Generated 80 fresh sample log lines. Click "Run Boss Scan Now".';
      btn.disabled = false;
    }

    async function uploadLogs(event) {
      const file = event.target.files[0];
      if (!file) return;
      const uploadBtn = document.getElementById('uploadBtn');
      const status = document.getElementById('statusText');
      uploadBtn.disabled = true;
      status.textContent = `Uploading ${file.name}...`;
      try {
        const formData = new FormData();
        formData.append('file', file);
        const res = await fetch('/api/upload-logs', { method: 'POST', body: formData });
        const data = await res.json();
        if (!res.ok || data.status !== 'uploaded') {
          status.textContent = `Upload error: ${data.detail || 'Failed to upload log file'}`;
          return;
        }
        status.textContent = `Uploaded ${data.filename} (${data.lines} lines). Starting Boss Scan...`;
        await runScan();
      } catch (err) {
        status.textContent = `Upload error: ${err.message}`;
      } finally {
        event.target.value = '';
        uploadBtn.disabled = false;
      }
    }

    loadLatest();
  </script>
</body>
</html>
"""


FAVICON_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
    "<rect width='64' height='64' rx='14' fill='#0f172a'/>"
    "<path d='M32 10L52 20v14c0 12.5-8.5 21.5-20 24-11.5-2.5-20-11.5-20-24V20l20-10z' fill='#38bdf8'/>"
    "<path d='M24 33l6 6 11-12' stroke='#0f172a' stroke-width='5' stroke-linecap='round' stroke-linejoin='round' fill='none'/>"
    "</svg>"
)


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    return HTML_PAGE


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(content=FAVICON_SVG, media_type="image/svg+xml")


@app.get("/health")
async def health():
    return JSONResponse({"status": "ok"})


@app.get("/api/report")
async def get_latest_report():
    report = REPORT_FILE.read_text(encoding="utf-8") if REPORT_FILE.exists() else ""
    return JSONResponse({"timestamp": last_scan_meta["timestamp"], "report": report})


@app.post("/api/scan")
async def trigger_scan():
    return JSONResponse(await execute_boss_scan())


@app.post("/api/simulate-logs")
async def simulate_logs():
    generate_sample_logs()
    return JSONResponse({"status": "generated"})


@app.post("/api/upload-logs")
async def upload_logs(file: UploadFile = File(...)):
    raw_bytes = await file.read()
    text = raw_bytes.decode("utf-8", errors="replace")
    if not text.strip():
        return JSONResponse({"status": "error", "detail": "Uploaded log file is empty."}, status_code=400)

    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    normalized = text if text.endswith("\n") else f"{text}\n"
    LOG_FILE.write_text(normalized, encoding="utf-8")
    line_count = len([line for line in normalized.splitlines() if line.strip()])
    return JSONResponse({"status": "uploaded", "filename": file.filename, "lines": line_count})
