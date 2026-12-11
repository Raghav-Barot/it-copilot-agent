from datetime import datetime, timedelta
from pathlib import Path
import random

LOG_FILE = Path("data/logs/app.log")
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

NORMAL_EVENTS = [
    ("INFO", "web-gateway", "GET /api/health 200 OK latency=12ms"),
    ("INFO", "auth-service", "User session refreshed successfully user_id=4821"),
    ("INFO", "order-worker", "Processed batch_id=9921 items=14 status=OK"),
    ("WARN", "web-gateway", "Slow client response detected latency=890ms path=/catalog"),
    ("WARN", "auth-service", "Deprecated header X-Legacy-Token received from client"),
]

CRITICAL_INCIDENTS = [
    ("ERROR", "db-proxy", "ConnectionPoolExhausted: max_connections=100 reached; timing out new queries after 30000ms"),
    ("ERROR", "payment-api", "HTTP 500 InternalServerError: Upstream gateway timeout on /v1/charge retries=3"),
    ("CRITICAL", "web-gateway", "TLS_CERT_EXPIRING: SSL certificate for api.myapp.com expires in 48 hours"),
    ("ERROR", "order-worker", "DiskSpaceCritical: /var/log partition at 96% capacity; write failures imminent"),
    ("ERROR", "auth-service", "RedisConnectionError: Failed to reach cache node redis-01:6379 (ECONNREFUSED)"),
]

def generate_sample_logs(total_lines: int = 80):
    now = datetime.now() - timedelta(hours=2)
    lines = []

    for i in range(total_lines):
        timestamp = (now + timedelta(seconds=i * 75)).strftime("%Y-%m-%d %H:%M:%S")
        if random.random() < 0.20:
            level, service, msg = random.choice(CRITICAL_INCIDENTS)
        else:
            level, service, msg = random.choice(NORMAL_EVENTS)

        lines.append(f"{timestamp} | {level:<8} | {service:<13} | {msg}")

    LOG_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Generated {len(lines)} log lines at {LOG_FILE}")

if __name__ == "__main__":
    generate_sample_logs()
